"""Tests for mirror thread_id support across the chain.

Covers:
- MirrorManager.enqueue → outbox thread_id
- MirrorManager._drain_once → channel.send thread_id
- TelegramMirrorChannel.send → message_thread_id in payload
- CanonicalHistoryStore mirror_outbox thread_id column
"""

from __future__ import annotations

import sqlite3
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from backend.canonical_store import CanonicalHistoryStore


class TestCanonicalStoreThreadId:
    """Verify the mirror_outbox schema migration and thread_id persistence."""

    def test_enqueue_with_thread_id(self, tmp_path):
        store = CanonicalHistoryStore(str(tmp_path / "test.db"))
        ok = store.enqueue_mirror_outbox(
            event_key="e1", channel="telegram", bot_id="bot1",
            account_id="acc1", target="-100", message_text="hello",
            thread_id="340",
        )
        assert ok is True
        rows = store.list_pending_mirror_outbox(10)
        assert len(rows) == 1
        assert rows[0]["thread_id"] == "340"

    def test_enqueue_without_thread_id(self, tmp_path):
        store = CanonicalHistoryStore(str(tmp_path / "test.db"))
        ok = store.enqueue_mirror_outbox(
            event_key="e2", channel="telegram", bot_id="bot1",
            account_id="acc1", target="-100", message_text="hello",
        )
        assert ok is True
        rows = store.list_pending_mirror_outbox(10)
        assert len(rows) == 1
        assert rows[0]["thread_id"] == ""

    def test_migration_adds_column(self, tmp_path):
        """Simulate an existing DB without thread_id and verify migration adds it."""
        db_path = tmp_path / "legacy.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS mirror_outbox (
                outbox_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_key TEXT NOT NULL,
                channel TEXT NOT NULL,
                bot_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                target TEXT NOT NULL,
                message_text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                retry_count INTEGER NOT NULL DEFAULT 0,
                next_attempt_at TEXT NOT NULL DEFAULT '',
                last_error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT '',
                sent_at TEXT NOT NULL DEFAULT '',
                UNIQUE(event_key, channel, target)
            )
        """)
        conn.commit()
        conn.close()

        # Creating store triggers migration
        store = CanonicalHistoryStore(str(db_path))
        # Verify thread_id column exists by inserting with it
        ok = store.enqueue_mirror_outbox(
            event_key="mig1", channel="telegram", bot_id="b",
            account_id="a", target="t", message_text="msg",
            thread_id="999",
        )
        assert ok is True
        rows = store.list_pending_mirror_outbox(10)
        assert rows[0]["thread_id"] == "999"


class TestMirrorManagerEnqueue:
    """Verify MirrorManager.enqueue passes thread_id to the store."""

    def test_enqueue_forwards_thread_id(self, tmp_path, mock_slot_registry):
        store = CanonicalHistoryStore(str(tmp_path / "mgr.db"))

        from backend.mirror.manager import MirrorManager

        mgr = MirrorManager(store)

        # Register a fake channel that is globally enabled
        fake_channel = MagicMock()
        fake_channel.channel_id = "telegram"
        fake_channel.env_defaults.return_value = {"enabled": True, "target": "-100"}
        mgr.register_channel(fake_channel)

        # Create a slot so resolve_bot_channels finds it
        mock_slot_registry["bot1"] = {
            "slotId": "bot1", "accountId": "bot1",
            "mirror": {"telegram": {"enabled": True, "target": "-100"}},
        }

        count = mgr.enqueue(
            bot_id="bot1", account_id="bot1",
            event_key="ek1", message_text="hi",
            thread_id="340",
        )
        assert count == 1

        rows = store.list_pending_mirror_outbox(10)
        assert len(rows) == 1
        assert rows[0]["thread_id"] == "340"

    def test_enqueue_empty_thread_id(self, tmp_path, mock_slot_registry):
        store = CanonicalHistoryStore(str(tmp_path / "mgr2.db"))

        from backend.mirror.manager import MirrorManager

        mgr = MirrorManager(store)

        fake_channel = MagicMock()
        fake_channel.channel_id = "telegram"
        fake_channel.env_defaults.return_value = {"enabled": True, "target": "-200"}
        mgr.register_channel(fake_channel)

        mock_slot_registry["bot2"] = {
            "slotId": "bot2", "accountId": "bot2",
            "mirror": {"telegram": {"enabled": True, "target": "-200"}},
        }

        count = mgr.enqueue(
            bot_id="bot2", account_id="bot2",
            event_key="ek2", message_text="hi",
        )
        assert count == 1
        rows = store.list_pending_mirror_outbox(10)
        assert rows[0]["thread_id"] == ""


class TestMirrorManagerDrain:
    """Verify _drain_once passes thread_id to channel.send."""

    async def test_drain_passes_thread_id_to_channel(self, tmp_path, mock_slot_registry):
        store = CanonicalHistoryStore(str(tmp_path / "drain.db"))

        from backend.mirror.manager import MirrorManager

        mgr = MirrorManager(store)

        fake_channel = MagicMock()
        fake_channel.channel_id = "telegram"
        fake_channel.env_defaults.return_value = {"enabled": True, "target": "-100"}
        fake_channel.send = AsyncMock(return_value=(True, ""))
        mgr.register_channel(fake_channel)

        # Directly insert into outbox
        store.enqueue_mirror_outbox(
            event_key="drain1", channel="telegram", bot_id="b",
            account_id="a", target="-100", message_text="test msg",
            thread_id="42",
        )

        http = MagicMock(spec=aiohttp.ClientSession)
        sent = await mgr._drain_once(http)
        assert sent == 1

        fake_channel.send.assert_called_once()
        call_kwargs = fake_channel.send.call_args.kwargs
        assert call_kwargs["thread_id"] == "42"
        assert call_kwargs["text"] == "test msg"
        assert call_kwargs["target"] == "-100"


class TestTelegramChannelSend:
    """Verify TelegramMirrorChannel.send includes message_thread_id when provided."""

    async def test_send_with_thread_id(self):
        from backend.mirror.channels.telegram import TelegramMirrorChannel

        channel = TelegramMirrorChannel()

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_resp.json = AsyncMock(return_value={"ok": True})

        mock_session = MagicMock(spec=aiohttp.ClientSession)
        mock_post_ctx = AsyncMock()
        mock_post_ctx.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_post_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_session.post.return_value = mock_post_ctx

        with patch.object(channel, "_resolve_token", return_value="tok:123"):
            ok, err = await channel.send(
                text="hello topic",
                target="-100",
                bot_id="bot1",
                account_id="acc1",
                session=mock_session,
                thread_id="340",
            )

        assert ok is True
        assert err == ""
        call_args = mock_session.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["message_thread_id"] == 340
        assert payload["chat_id"] == "-100"
        assert payload["text"] == "hello topic"

    async def test_send_without_thread_id(self):
        from backend.mirror.channels.telegram import TelegramMirrorChannel

        channel = TelegramMirrorChannel()

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_resp.json = AsyncMock(return_value={"ok": True})

        mock_session = MagicMock(spec=aiohttp.ClientSession)
        mock_post_ctx = AsyncMock()
        mock_post_ctx.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_post_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_session.post.return_value = mock_post_ctx

        with patch.object(channel, "_resolve_token", return_value="tok:123"):
            ok, err = await channel.send(
                text="hello dm",
                target="-100",
                bot_id="bot1",
                account_id="acc1",
                session=mock_session,
                thread_id="",
            )

        assert ok is True
        call_args = mock_session.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert "message_thread_id" not in payload
