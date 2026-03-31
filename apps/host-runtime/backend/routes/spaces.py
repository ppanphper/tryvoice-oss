"""
VoiceSpace REST API.

- GET    /api/spaces           -- list all spaces
- POST   /api/spaces           -- create / update a space
- DELETE /api/spaces/{id}      -- delete a space
- POST   /api/spaces/discover  -- auto-discover from Gateway sessions
- POST   /api/spaces/adopt     -- adopt a discovered space
"""

from __future__ import annotations

from typing import Any

import aiohttp
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from loguru import logger

from backend.space.model import VoiceSpace

router = APIRouter(prefix="/api/spaces", tags=["spaces"])


@router.get("")
async def list_spaces() -> JSONResponse:
    from backend.space.registry import list_spaces as _list

    return JSONResponse(_list())


@router.post("")
async def upsert_space(body: dict[str, Any]) -> JSONResponse:
    from backend.space.registry import upsert_space

    try:
        space = VoiceSpace.from_dict(body)
        if not space.id:
            return JSONResponse({"error": "id is required"}, status_code=400)
        result = upsert_space(space)
        return JSONResponse(result.to_dict())
    except Exception as exc:
        logger.warning(f"spaces.upsert: {exc}")
        return JSONResponse({"error": str(exc)}, status_code=400)


@router.delete("/{space_id}")
async def delete_space(space_id: str) -> JSONResponse:
    from backend.space.registry import delete_space as _delete

    ok = _delete(space_id)
    if not ok:
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse({"ok": True})


@router.post("/discover")
async def discover() -> JSONResponse:
    """Call Gateway sessions_list and return suggested VoiceSpaces."""
    from backend.adapter.openclaw.gateway import gateway_list_agents
    from backend.space.discovery import discover_spaces
    from backend.space.registry import get_space, list_spaces as _list_spaces

    try:
        async with aiohttp.ClientSession() as http:
            sessions = await gateway_list_agents(http)
    except Exception as exc:
        logger.warning(f"spaces.discover: gateway error: {exc}")
        return JSONResponse({"error": str(exc)}, status_code=502)

    if not sessions:
        return JSONResponse({"spaces": [], "message": "No sessions found from Gateway"})

    existing = {}
    for s_dict in _list_spaces():
        sid = s_dict.get("id", "")
        sp = get_space(sid)
        if sp:
            existing[sid] = sp

    bot_token = _resolve_bot_token()
    suggestions = await discover_spaces(sessions, existing, bot_token=bot_token)
    return JSONResponse({"spaces": suggestions})


@router.post("/adopt")
async def adopt_space(body: dict[str, Any]) -> JSONResponse:
    """Adopt a discovered space (create it from the suggestion payload)."""
    from backend.space.registry import upsert_space

    try:
        raw = dict(body)
        raw.pop("is_new", None)
        space = VoiceSpace.from_dict(raw)
        if not space.id:
            return JSONResponse({"error": "id is required"}, status_code=400)
        result = upsert_space(space)
        return JSONResponse(result.to_dict())
    except Exception as exc:
        logger.warning(f"spaces.adopt: {exc}")
        return JSONResponse({"error": str(exc)}, status_code=400)


def _resolve_bot_token() -> str:
    """Try to get a Telegram bot token from config for topic name resolution."""
    import os

    from backend.runtime.slot_registry import list_slots

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if token:
        return token

    for slot in list_slots():
        mirror = slot.get("mirror", {})
        tg = mirror.get("telegram", {})
        t = str(tg.get("token", "")).strip()
        if t:
            return t
        t = str(slot.get("telegramBotToken", "")).strip()
        if t:
            return t

    return ""
