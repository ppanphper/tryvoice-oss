"""VoiceSpace registry — CRUD, persistence, and slot bridging."""

from __future__ import annotations

import json
import threading
from collections import OrderedDict
from typing import Any

from loguru import logger

from backend.paths import USER_DATA_DIR
from backend.space.model import SpaceMirrorTelegram, VoiceSpace

SPACES_PATH = USER_DATA_DIR / "spaces.json"

_REGISTRY_LOCK = threading.RLock()
_SPACES: OrderedDict[str, VoiceSpace] = OrderedDict()


def _load() -> None:
    global _SPACES
    if not SPACES_PATH.exists():
        return
    try:
        raw = json.loads(SPACES_PATH.read_text("utf-8"))
        if not isinstance(raw, list):
            return
        loaded: OrderedDict[str, VoiceSpace] = OrderedDict()
        for item in raw:
            try:
                space = VoiceSpace.from_dict(item)
                if space.id:
                    loaded[space.id] = space
            except Exception as exc:
                logger.warning(f"space.registry: skipped invalid entry: {exc}")
        _SPACES = loaded
        logger.info(f"space.registry: loaded {len(_SPACES)} space(s) from {SPACES_PATH}")
    except Exception as exc:
        logger.error(f"space.registry: failed to load {SPACES_PATH}: {exc}")


def _save() -> None:
    try:
        SPACES_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = [s.to_dict() for s in _SPACES.values()]
        SPACES_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        logger.error(f"space.registry: failed to save: {exc}")


def init() -> None:
    """Load spaces from disk. Call once at app startup."""
    with _REGISTRY_LOCK:
        _load()


def list_spaces() -> list[dict[str, Any]]:
    with _REGISTRY_LOCK:
        return [s.to_dict() for s in _SPACES.values()]


def get_space(space_id: str) -> VoiceSpace | None:
    with _REGISTRY_LOCK:
        return _SPACES.get(space_id)


def upsert_space(space: VoiceSpace) -> VoiceSpace:
    """Create or update a space and persist to disk."""
    with _REGISTRY_LOCK:
        _SPACES[space.id] = space
        _save()
        _ensure_slots_for_space(space)
    logger.info(f"space.registry: upserted space '{space.id}' ({space.display_name})")
    return space


def delete_space(space_id: str) -> bool:
    with _REGISTRY_LOCK:
        if space_id not in _SPACES:
            return False
        del _SPACES[space_id]
        _save()
    logger.info(f"space.registry: deleted space '{space_id}'")
    return True


def get_mirror_config_for_bot(bot_id: str) -> SpaceMirrorTelegram | None:
    """Return the mirror config of the active space containing *bot_id*.

    When multiple spaces share the same bot, the first match wins.
    The caller (turn_executor) can use this to get thread_id for mirror.
    """
    with _REGISTRY_LOCK:
        for space in _SPACES.values():
            for p in space.participants:
                if p.bot_id == bot_id:
                    return space.mirror_telegram
    return None


def resolve_space_for_slot(slot_id: str) -> VoiceSpace | None:
    """Find the space that contains a slot (by bot_id match)."""
    with _REGISTRY_LOCK:
        for space in _SPACES.values():
            for p in space.participants:
                if p.bot_id == slot_id:
                    return space
    return None


def _ensure_slots_for_space(space: VoiceSpace) -> None:
    """Make sure every participant has a corresponding slot in the slot registry."""
    try:
        from backend.runtime.slot_registry import get_slot, list_slots, set_slots, update_slot

        for p in space.participants:
            existing = get_slot(p.bot_id)
            if existing is None:
                all_slots = list_slots()
                all_slots.append({
                    "slotId": p.bot_id,
                    "accountId": p.bot_id,
                    "name": space.display_name,
                    "sessionKey": p.session_key,
                })
                set_slots(all_slots)
                logger.info(f"space.registry: created slot '{p.bot_id}' for space '{space.id}'")
            elif existing.get("sessionKey") != p.session_key:
                update_slot(p.bot_id, {"sessionKey": p.session_key})
                logger.info(
                    f"space.registry: updated slot '{p.bot_id}' sessionKey for space '{space.id}'"
                )
    except Exception as exc:
        logger.warning(f"space.registry: slot sync failed for space '{space.id}': {exc}")
