"""Tests for _resolve_mirror_thread_id in turn_executor."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.space.model import SpaceMirrorTelegram, SpaceParticipant, VoiceSpace


class TestResolveMirrorThreadId:
    def test_returns_thread_id_when_space_configured(self, tmp_spaces_path, mock_slot_registry):
        from backend.space.registry import upsert_space

        space = VoiceSpace(
            id="s1", display_name="S1", wake_word="s1",
            participants=[SpaceParticipant(bot_id="wade", session_key="sk")],
            mirror_telegram=SpaceMirrorTelegram(chat_id="-100", thread_id="340"),
        )
        upsert_space(space)

        from backend.session.turn_executor import _resolve_mirror_thread_id

        assert _resolve_mirror_thread_id("wade") == "340"

    def test_returns_empty_when_no_space(self, tmp_spaces_path, mock_slot_registry):
        from backend.session.turn_executor import _resolve_mirror_thread_id

        assert _resolve_mirror_thread_id("unknown") == ""

    def test_returns_empty_when_no_mirror(self, tmp_spaces_path, mock_slot_registry):
        from backend.space.registry import upsert_space

        space = VoiceSpace(
            id="s2", display_name="S2", wake_word="s2",
            participants=[SpaceParticipant(bot_id="bot_no_mirror", session_key="sk")],
        )
        upsert_space(space)

        from backend.session.turn_executor import _resolve_mirror_thread_id

        assert _resolve_mirror_thread_id("bot_no_mirror") == ""

    def test_returns_empty_on_exception(self):
        from backend.session.turn_executor import _resolve_mirror_thread_id

        with patch(
            "backend.space.registry.get_mirror_config_for_bot",
            side_effect=RuntimeError("boom"),
        ):
            assert _resolve_mirror_thread_id("any") == ""
