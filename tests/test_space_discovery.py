"""Tests for backend.space.discovery — session key parsing and auto-discovery."""

from __future__ import annotations

import pytest

from backend.space.discovery import (
    _is_user_session,
    _iter_telegram_sessions,
    _make_space_id,
    _sanitize_wake_word,
    discover_spaces,
    parse_session_key,
)
from backend.space.model import VoiceSpace


class TestParseSessionKey:
    def test_group_topic(self):
        result = parse_session_key("agent:wade:telegram:group:-1003719337767:topic:340")
        assert result is not None
        assert result["type"] == "group_topic"
        assert result["agent_id"] == "wade"
        assert result["group_chat_id"] == "-1003719337767"
        assert result["thread_id"] == "340"

    def test_direct(self):
        result = parse_session_key("agent:jarvis:telegram:jarvis_bot:direct:999888")
        assert result is not None
        assert result["type"] == "direct"
        assert result["agent_id"] == "jarvis"
        assert result["account_id"] == "jarvis_bot"
        assert result["chat_id"] == "999888"

    def test_non_telegram_returns_none(self):
        assert parse_session_key("agent:wade:web:direct") is None

    def test_empty_string(self):
        assert parse_session_key("") is None

    def test_partial_match(self):
        assert parse_session_key("agent:wade:telegram:group:-100") is None

    def test_subagent_key_parses(self):
        """Subagent keys parse structurally, filtering is done by _is_user_session."""
        result = parse_session_key("agent:wade:telegram:group:-100:topic:1")
        assert result is not None
        assert result["type"] == "group_topic"


class TestIsUserSession:
    def test_normal_session(self):
        assert _is_user_session("agent:wade:telegram:group:-100:topic:340") is True

    def test_subagent_filtered(self):
        assert _is_user_session("agent:wade:telegram:group:-100:topic:340:subagent:tool1") is False

    def test_cron_filtered(self):
        assert _is_user_session("agent:wade:cron:daily") is False


class TestMakeSpaceId:
    def test_group_topic(self):
        parsed = {"type": "group_topic", "group_chat_id": "-100", "thread_id": "42"}
        assert _make_space_id(parsed, "wade_bot") == "wade_bot-g-100-t42"

    def test_direct(self):
        parsed = {"type": "direct", "chat_id": "999"}
        assert _make_space_id(parsed, "jarvis") == "jarvis-dm-999"


class TestSanitizeWakeWord:
    def test_chinese(self):
        assert _sanitize_wake_word("前进") == "前进"

    def test_english(self):
        assert _sanitize_wake_word("Jarvis Bot") == "jarvisbot"

    def test_special_chars_removed(self):
        assert _sanitize_wake_word("Topic #340") == "topic340"

    def test_empty(self):
        assert _sanitize_wake_word("") == ""

    def test_truncate_long(self):
        assert len(_sanitize_wake_word("a" * 50)) == 20


class TestIterTelegramSessions:
    def test_gateway_format(self, sample_gateway_sessions):
        results = _iter_telegram_sessions(sample_gateway_sessions)
        keys = [k for k, _ in results]
        assert "agent:wade:telegram:group:-1003719337767:topic:340" in keys
        assert "agent:jarvis:telegram:jarvis_bot:direct:999888" in keys
        # subagent filtered
        assert not any(":subagent:" in k for k, _ in results)
        # web filtered
        assert not any("web:" in k for k, _ in results)

    def test_empty_input(self):
        assert _iter_telegram_sessions([]) == []


class TestDiscoverSpaces:
    async def test_discovers_group_topic_and_direct(self, sample_gateway_sessions):
        result = await discover_spaces(sample_gateway_sessions, existing_spaces={})
        assert len(result) == 2

        ids = {r["id"] for r in result}
        # Group topic
        topic_spaces = [r for r in result if "topic" in r.get("id", "").lower() or r.get("mirror_telegram", {}).get("thread_id")]
        assert len(topic_spaces) == 1
        ts = topic_spaces[0]
        assert ts["is_new"] is True
        assert ts["mirror_telegram"]["thread_id"] == "340"
        assert ts["mirror_telegram"]["chat_id"] == "-1003719337767"
        assert len(ts["participants"]) == 1

        # Direct
        dm_spaces = [r for r in result if "dm" in r.get("id", "")]
        assert len(dm_spaces) == 1
        ds = dm_spaces[0]
        assert ds["is_new"] is True
        assert "thread_id" not in ds.get("mirror_telegram", {}) or ds["mirror_telegram"].get("thread_id") == ""

    async def test_existing_space_marked_not_new(self, sample_gateway_sessions):
        existing = VoiceSpace(
            id="wade_bot-g-1003719337767-t340",
            display_name="Already There",
            wake_word="已有",
            participants=[],
        )
        result = await discover_spaces(
            sample_gateway_sessions,
            existing_spaces={existing.id: existing},
        )
        matched = [r for r in result if r["id"] == existing.id]
        assert len(matched) == 1
        assert matched[0]["is_new"] is False
        assert matched[0]["display_name"] == "Already There"

    async def test_deduplicates_by_space_id(self):
        sessions = [
            {
                "key": "agent:wade:telegram:group:-100:topic:1",
                "deliveryContext": {"channel": "telegram", "accountId": "wade"},
            },
            {
                "key": "agent:wade:telegram:group:-100:topic:1",
                "deliveryContext": {"channel": "telegram", "accountId": "wade"},
            },
        ]
        result = await discover_spaces(sessions, existing_spaces={})
        assert len(result) == 1

    async def test_no_token_skips_topic_name_fetch(self, sample_gateway_sessions):
        result = await discover_spaces(sample_gateway_sessions, existing_spaces={}, bot_token="")
        topic_spaces = [r for r in result if r.get("mirror_telegram", {}).get("thread_id")]
        assert len(topic_spaces) == 1
        # Without token, display_name uses fallback "Topic #N"
        assert "Topic #340" in topic_spaces[0]["display_name"]
