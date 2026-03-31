"""Tests for backend.space.registry — CRUD, persistence, slot bridging."""

from __future__ import annotations

import json

import pytest

from backend.space.model import SpaceMirrorTelegram, SpaceParticipant, VoiceSpace
from backend.space.registry import (
    delete_space,
    get_mirror_config_for_bot,
    get_space,
    list_spaces,
    resolve_space_for_slot,
    upsert_space,
)


def _make_space(id_="s1", bot_id="wade", thread_id="340") -> VoiceSpace:
    return VoiceSpace(
        id=id_,
        display_name=f"Space {id_}",
        wake_word=id_,
        participants=[SpaceParticipant(bot_id=bot_id, session_key=f"sk:{id_}")],
        mirror_telegram=SpaceMirrorTelegram(chat_id="-100", thread_id=thread_id),
    )


class TestCRUD:
    def test_upsert_and_get(self, tmp_spaces_path, mock_slot_registry):
        space = _make_space()
        result = upsert_space(space)
        assert result.id == "s1"

        fetched = get_space("s1")
        assert fetched is not None
        assert fetched.display_name == "Space s1"

    def test_list_spaces(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("a"))
        upsert_space(_make_space("b"))
        items = list_spaces()
        assert len(items) == 2
        assert items[0]["id"] == "a"
        assert items[1]["id"] == "b"

    def test_update_existing(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("s1"))
        updated = VoiceSpace(
            id="s1", display_name="Updated", wake_word="new",
            participants=[SpaceParticipant(bot_id="wade", session_key="sk:v2")],
        )
        upsert_space(updated)
        fetched = get_space("s1")
        assert fetched is not None
        assert fetched.display_name == "Updated"
        assert fetched.participants[0].session_key == "sk:v2"
        assert len(list_spaces()) == 1

    def test_delete_existing(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("d1"))
        assert delete_space("d1") is True
        assert get_space("d1") is None
        assert len(list_spaces()) == 0

    def test_delete_nonexistent(self, tmp_spaces_path, mock_slot_registry):
        assert delete_space("nope") is False


class TestPersistence:
    def test_save_and_reload(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("p1"))
        upsert_space(_make_space("p2"))

        # Verify file written
        assert tmp_spaces_path.exists()
        raw = json.loads(tmp_spaces_path.read_text("utf-8"))
        assert len(raw) == 2
        assert raw[0]["id"] == "p1"

        # Clear in-memory and reload
        import backend.space.registry as reg

        reg._SPACES.clear()
        assert len(list_spaces()) == 0
        reg.init()
        assert len(list_spaces()) == 2
        assert get_space("p1") is not None

    def test_load_empty_file(self, tmp_spaces_path, mock_slot_registry):
        tmp_spaces_path.write_text("[]", encoding="utf-8")
        import backend.space.registry as reg

        reg.init()
        assert len(list_spaces()) == 0

    def test_load_corrupt_file(self, tmp_spaces_path, mock_slot_registry):
        tmp_spaces_path.write_text("{invalid json", encoding="utf-8")
        import backend.space.registry as reg

        reg.init()
        assert len(list_spaces()) == 0

    def test_load_non_list(self, tmp_spaces_path, mock_slot_registry):
        tmp_spaces_path.write_text('{"foo": "bar"}', encoding="utf-8")
        import backend.space.registry as reg

        reg.init()
        assert len(list_spaces()) == 0


class TestMirrorConfigResolution:
    def test_get_mirror_for_bot(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("s1", bot_id="wade", thread_id="340"))
        cfg = get_mirror_config_for_bot("wade")
        assert cfg is not None
        assert cfg.thread_id == "340"
        assert cfg.chat_id == "-100"

    def test_no_mirror_for_unknown_bot(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("s1", bot_id="wade"))
        assert get_mirror_config_for_bot("unknown") is None

    def test_no_mirror_when_space_has_none(self, tmp_spaces_path, mock_slot_registry):
        space = VoiceSpace(
            id="no_mirror", display_name="NM", wake_word="nm",
            participants=[SpaceParticipant(bot_id="bot1", session_key="sk")],
        )
        upsert_space(space)
        cfg = get_mirror_config_for_bot("bot1")
        assert cfg is None

    def test_first_space_wins(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("first", bot_id="wade", thread_id="111"))
        upsert_space(_make_space("second", bot_id="wade", thread_id="222"))
        cfg = get_mirror_config_for_bot("wade")
        assert cfg is not None
        assert cfg.thread_id == "111"


class TestResolveSpaceForSlot:
    def test_find_by_bot_id(self, tmp_spaces_path, mock_slot_registry):
        upsert_space(_make_space("s1", bot_id="wade"))
        space = resolve_space_for_slot("wade")
        assert space is not None
        assert space.id == "s1"

    def test_not_found(self, tmp_spaces_path, mock_slot_registry):
        assert resolve_space_for_slot("nope") is None


class TestSlotBridging:
    def test_new_slot_created(self, tmp_spaces_path, mock_slot_registry):
        space = _make_space("sb1", bot_id="newbot")
        upsert_space(space)
        assert "newbot" in mock_slot_registry
        slot = mock_slot_registry["newbot"]
        assert slot["sessionKey"] == "sk:sb1"
        assert slot["name"] == "Space sb1"

    def test_existing_slot_session_key_updated(self, tmp_spaces_path, mock_slot_registry):
        mock_slot_registry["existbot"] = {
            "slotId": "existbot", "accountId": "existbot",
            "name": "Old Name", "sessionKey": "old_key",
        }
        space = VoiceSpace(
            id="sb2", display_name="SB2", wake_word="sb2",
            participants=[SpaceParticipant(bot_id="existbot", session_key="new_key")],
        )
        upsert_space(space)
        assert mock_slot_registry["existbot"]["sessionKey"] == "new_key"

    def test_existing_slot_same_key_no_update(self, tmp_spaces_path, mock_slot_registry):
        mock_slot_registry["samebot"] = {
            "slotId": "samebot", "accountId": "samebot",
            "name": "Same", "sessionKey": "same_key",
        }
        space = VoiceSpace(
            id="sb3", display_name="SB3", wake_word="sb3",
            participants=[SpaceParticipant(bot_id="samebot", session_key="same_key")],
        )
        upsert_space(space)
        assert mock_slot_registry["samebot"]["name"] == "Same"
