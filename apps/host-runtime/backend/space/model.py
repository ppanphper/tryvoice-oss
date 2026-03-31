"""VoiceSpace data model.

A VoiceSpace is an isolated task-context container that wraps one or more
Agent sessions (slots).  The same bot can appear in multiple Spaces, each
with its own session key, wake word, and mirror target.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SpaceParticipant:
    bot_id: str
    session_key: str
    address_words: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"bot_id": self.bot_id, "session_key": self.session_key}
        if self.address_words:
            d["address_words"] = list(self.address_words)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> SpaceParticipant:
        return cls(
            bot_id=str(d.get("bot_id", "")).strip(),
            session_key=str(d.get("session_key", "")).strip(),
            address_words=list(d.get("address_words") or []),
        )


@dataclass
class SpaceMirrorTelegram:
    chat_id: str = ""
    thread_id: str = ""
    token: str = ""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.chat_id:
            d["chat_id"] = self.chat_id
        if self.thread_id:
            d["thread_id"] = self.thread_id
        if self.token:
            d["token"] = self.token
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> SpaceMirrorTelegram:
        return cls(
            chat_id=str(d.get("chat_id", "")).strip(),
            thread_id=str(d.get("thread_id", "")).strip(),
            token=str(d.get("token", "")).strip(),
        )


@dataclass
class VoiceSpace:
    id: str
    display_name: str
    wake_word: str
    mode: str = "direct"  # "direct" | "addressed" | "roundtable" (Phase 2)
    participants: list[SpaceParticipant] = field(default_factory=list)
    mirror_telegram: SpaceMirrorTelegram | None = None
    roundtable_config: dict[str, Any] | None = None  # Phase 2

    @property
    def primary_participant(self) -> SpaceParticipant | None:
        return self.participants[0] if self.participants else None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "display_name": self.display_name,
            "wake_word": self.wake_word,
            "mode": self.mode,
            "participants": [p.to_dict() for p in self.participants],
        }
        if self.mirror_telegram:
            d["mirror_telegram"] = self.mirror_telegram.to_dict()
        if self.roundtable_config:
            d["roundtable_config"] = dict(self.roundtable_config)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> VoiceSpace:
        mt = d.get("mirror_telegram")
        return cls(
            id=str(d.get("id", "")).strip(),
            display_name=str(d.get("display_name", "")).strip(),
            wake_word=str(d.get("wake_word", "")).strip(),
            mode=str(d.get("mode", "direct")).strip() or "direct",
            participants=[SpaceParticipant.from_dict(p) for p in (d.get("participants") or [])],
            mirror_telegram=SpaceMirrorTelegram.from_dict(mt) if isinstance(mt, dict) else None,
            roundtable_config=dict(d["roundtable_config"]) if isinstance(d.get("roundtable_config"), dict) else None,
        )
