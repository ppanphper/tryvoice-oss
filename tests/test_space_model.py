"""Tests for backend.space.model — VoiceSpace data model serialization."""

from __future__ import annotations

import pytest

from backend.space.model import SpaceMirrorTelegram, SpaceParticipant, VoiceSpace


class TestSpaceParticipant:
    def test_roundtrip(self):
        p = SpaceParticipant(bot_id="wade", session_key="sk:123", address_words=["hey", "wade"])
        d = p.to_dict()
        assert d == {"bot_id": "wade", "session_key": "sk:123", "address_words": ["hey", "wade"]}
        p2 = SpaceParticipant.from_dict(d)
        assert p2.bot_id == "wade"
        assert p2.session_key == "sk:123"
        assert p2.address_words == ["hey", "wade"]

    def test_empty_address_words_omitted(self):
        p = SpaceParticipant(bot_id="b", session_key="s")
        d = p.to_dict()
        assert "address_words" not in d

    def test_from_dict_missing_fields(self):
        p = SpaceParticipant.from_dict({})
        assert p.bot_id == ""
        assert p.session_key == ""
        assert p.address_words == []

    def test_from_dict_strips_whitespace(self):
        p = SpaceParticipant.from_dict({"bot_id": "  wade  ", "session_key": " sk "})
        assert p.bot_id == "wade"
        assert p.session_key == "sk"


class TestSpaceMirrorTelegram:
    def test_roundtrip_full(self):
        m = SpaceMirrorTelegram(chat_id="-100123", thread_id="340", token="tok:abc")
        d = m.to_dict()
        assert d == {"chat_id": "-100123", "thread_id": "340", "token": "tok:abc"}
        m2 = SpaceMirrorTelegram.from_dict(d)
        assert m2.chat_id == "-100123"
        assert m2.thread_id == "340"
        assert m2.token == "tok:abc"

    def test_empty_fields_omitted(self):
        m = SpaceMirrorTelegram(chat_id="-100123")
        d = m.to_dict()
        assert d == {"chat_id": "-100123"}
        assert "thread_id" not in d
        assert "token" not in d

    def test_from_dict_empty(self):
        m = SpaceMirrorTelegram.from_dict({})
        assert m.chat_id == ""
        assert m.thread_id == ""
        assert m.token == ""


class TestVoiceSpace:
    def test_roundtrip(self, sample_space_dict):
        space = VoiceSpace.from_dict(sample_space_dict)
        assert space.id == "wade-g-1003719337767-t340"
        assert space.display_name == "Evolution > 前进"
        assert space.wake_word == "前进"
        assert space.mode == "direct"
        assert len(space.participants) == 1
        assert space.participants[0].bot_id == "wade"
        assert space.mirror_telegram is not None
        assert space.mirror_telegram.chat_id == "-1003719337767"
        assert space.mirror_telegram.thread_id == "340"
        assert space.roundtable_config is None

        d = space.to_dict()
        space2 = VoiceSpace.from_dict(d)
        assert space2.to_dict() == d

    def test_primary_participant(self):
        space = VoiceSpace(id="s1", display_name="S1", wake_word="s",
                           participants=[SpaceParticipant(bot_id="a", session_key="k1")])
        assert space.primary_participant is not None
        assert space.primary_participant.bot_id == "a"

    def test_primary_participant_empty(self):
        space = VoiceSpace(id="s2", display_name="S2", wake_word="s")
        assert space.primary_participant is None

    def test_default_mode(self):
        space = VoiceSpace.from_dict({"id": "x", "display_name": "X", "wake_word": "x"})
        assert space.mode == "direct"

    def test_no_mirror(self):
        space = VoiceSpace.from_dict({"id": "x", "display_name": "X", "wake_word": "x"})
        assert space.mirror_telegram is None
        d = space.to_dict()
        assert "mirror_telegram" not in d

    def test_roundtable_config_preserved(self):
        data = {"id": "rt", "display_name": "RT", "wake_word": "rt",
                "roundtable_config": {"max_rounds": 3, "strategy": "consensus"}}
        space = VoiceSpace.from_dict(data)
        assert space.roundtable_config == {"max_rounds": 3, "strategy": "consensus"}
        d = space.to_dict()
        assert d["roundtable_config"] == {"max_rounds": 3, "strategy": "consensus"}
