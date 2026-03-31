"""Shared test fixtures for VoiceSpace tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Ensure backend is importable
sys.path.insert(0, str(Path(__file__).parent.parent / "apps" / "host-runtime"))


@pytest.fixture()
def tmp_spaces_path(tmp_path, monkeypatch):
    """Redirect SPACES_PATH to a temp dir so tests don't touch real data."""
    spaces_file = tmp_path / "spaces.json"
    import backend.space.registry as reg

    monkeypatch.setattr(reg, "SPACES_PATH", spaces_file)
    # Reset in-memory state
    reg._SPACES.clear()
    yield spaces_file
    reg._SPACES.clear()


@pytest.fixture()
def mock_slot_registry(monkeypatch):
    """Stub out slot_registry to avoid file/global-state side-effects."""
    slots: dict[str, dict] = {}

    def _get_slot(slot_id):
        return slots.get((slot_id or "").strip().lower())

    def _list_slots():
        return list(slots.values())

    def _set_slots(new_slots):
        slots.clear()
        for s in new_slots:
            sid = s.get("slotId", "").strip().lower()
            slots[sid] = dict(s)
        return {"slotCount": len(slots)}

    def _update_slot(slot_id, partial):
        sid = slot_id.strip().lower()
        if sid not in slots:
            return None
        slots[sid].update(partial)
        return dict(slots[sid])

    def _find_slot_by_account_id(account_id):
        for s in slots.values():
            if s.get("accountId") == account_id:
                return s
        return None

    import backend.runtime.slot_registry as sr

    monkeypatch.setattr(sr, "get_slot", _get_slot)
    monkeypatch.setattr(sr, "list_slots", _list_slots)
    monkeypatch.setattr(sr, "set_slots", _set_slots)
    monkeypatch.setattr(sr, "update_slot", _update_slot)
    monkeypatch.setattr(sr, "find_slot_by_account_id", _find_slot_by_account_id)

    return slots


@pytest.fixture()
def sample_space_dict():
    return {
        "id": "wade-g-1003719337767-t340",
        "display_name": "Evolution > 前进",
        "wake_word": "前进",
        "mode": "direct",
        "participants": [
            {
                "bot_id": "wade",
                "session_key": "agent:wade:telegram:group:-1003719337767:topic:340",
            }
        ],
        "mirror_telegram": {
            "chat_id": "-1003719337767",
            "thread_id": "340",
        },
    }


@pytest.fixture()
def sample_gateway_sessions():
    """Minimal Gateway sessions_list response with Telegram sessions."""
    return [
        {
            "key": "agent:wade:telegram:group:-1003719337767:topic:340",
            "subject": "Evolution",
            "displayName": "telegram:g-evolution",
            "deliveryContext": {
                "channel": "telegram",
                "accountId": "wade_bot",
                "to": "-1003719337767",
            },
            "origin": {"threadId": "340"},
        },
        {
            "key": "agent:jarvis:telegram:jarvis_bot:direct:999888",
            "subject": "",
            "displayName": "telegram:jarvis-dm",
            "deliveryContext": {
                "channel": "telegram",
                "accountId": "jarvis_bot",
            },
        },
        {
            "key": "agent:wade:telegram:group:-1003719337767:topic:340:subagent:tool1",
            "subject": "subagent",
            "deliveryContext": {"channel": "telegram", "accountId": "wade_bot"},
        },
        {
            "key": "agent:wade:web:direct",
            "subject": "web session",
            "deliveryContext": {"channel": "web"},
        },
    ]
