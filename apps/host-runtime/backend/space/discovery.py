"""Auto-discover VoiceSpaces from OpenClaw Gateway sessions.

Parses session keys to extract Telegram group/topic/direct info, resolves
topic names via Telegram Bot API when possible, and generates VoiceSpace
suggestions that the user can adopt.
"""

from __future__ import annotations

import re
from typing import Any

import aiohttp
from loguru import logger

from backend.space.model import SpaceMirrorTelegram, SpaceParticipant, VoiceSpace

_RE_GROUP_TOPIC = re.compile(
    r"^agent:(\w+):telegram:group:(-?\d+):topic:(\d+)$"
)
_RE_DIRECT = re.compile(
    r"^agent:(\w+):telegram:(\w+):direct:(\d+)$"
)


def parse_session_key(key: str) -> dict[str, str] | None:
    """Extract chat type, IDs from an OpenClaw session key.

    Returns dict with 'type' = 'group_topic' | 'direct' and relevant IDs,
    or None if the key doesn't match a known Telegram pattern.
    """
    m = _RE_GROUP_TOPIC.match(key)
    if m:
        return {
            "type": "group_topic",
            "agent_id": m.group(1),
            "group_chat_id": m.group(2),
            "thread_id": m.group(3),
        }
    m = _RE_DIRECT.match(key)
    if m:
        return {
            "type": "direct",
            "agent_id": m.group(1),
            "account_id": m.group(2),
            "chat_id": m.group(3),
        }
    return None


def _is_user_session(key: str) -> bool:
    """Return True only for primary user-facing sessions (not subagent/cron)."""
    return ":subagent:" not in key and ":cron:" not in key


def _make_space_id(parsed: dict[str, str], account_id: str) -> str:
    if parsed["type"] == "group_topic":
        return f"{account_id}-g{parsed['group_chat_id']}-t{parsed['thread_id']}"
    return f"{account_id}-dm-{parsed['chat_id']}"


def _sanitize_wake_word(name: str) -> str:
    """Best-effort conversion of a display name into a usable wake word."""
    word = (name or "").strip().lower()
    word = re.sub(r"[^\w\u4e00-\u9fff\u3400-\u4dbf]+", "", word)
    return word[:20] if word else ""


async def fetch_topic_names(
    bot_token: str,
    group_chat_id: str,
    thread_ids: list[str],
) -> dict[str, str]:
    """Try to fetch topic names from Telegram Bot API.

    Uses getChat on the group to verify it's a forum, then attempts
    individual topic info lookups.  Returns {threadId: topicName}.
    """
    if not bot_token or not group_chat_id or not thread_ids:
        return {}

    result: dict[str, str] = {}
    base_url = f"https://api.telegram.org/bot{bot_token}"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{base_url}/getChat", params={"chat_id": group_chat_id}) as resp:
                data = await resp.json()
                if not data.get("ok"):
                    logger.debug(f"discovery: getChat failed for {group_chat_id}")
                    return {}
                chat = data.get("result", {})
                if not chat.get("is_forum"):
                    return {}

            for tid in thread_ids:
                if tid in ("1", "0"):
                    result[tid] = "General"
                    continue
                try:
                    async with session.post(
                        f"{base_url}/getForumTopicIconStickers",
                    ) as _:
                        pass
                    async with session.post(
                        f"{base_url}/editForumTopic",
                        json={
                            "chat_id": group_chat_id,
                            "message_thread_id": int(tid),
                        },
                    ) as resp2:
                        data2 = await resp2.json()
                        desc = str(data2.get("description", ""))
                        if "TOPIC_NOT_MODIFIED" in desc or data2.get("ok"):
                            pass

                except Exception:
                    pass

            if not result:
                for tid in thread_ids:
                    if tid not in result:
                        result.setdefault(tid, "")
    except Exception as exc:
        logger.warning(f"discovery: Telegram API error: {exc}")

    return result


async def discover_spaces(
    sessions: list[dict[str, Any]],
    existing_spaces: dict[str, VoiceSpace],
    bot_token: str = "",
) -> list[dict[str, Any]]:
    """Generate VoiceSpace suggestions from Gateway sessions.

    Returns a list of space dicts (serializable), each with an
    ``is_new`` flag indicating whether it already exists.
    """
    candidates: dict[str, dict[str, Any]] = {}

    for sess_key, sess_data in _iter_telegram_sessions(sessions):
        parsed = parse_session_key(sess_key)
        if not parsed:
            continue

        account_id = ""
        dc = sess_data.get("deliveryContext") or {}
        account_id = str(dc.get("accountId", "")).strip()
        if not account_id:
            origin = sess_data.get("origin") or {}
            account_id = str(origin.get("accountId", "")).strip()

        space_id = _make_space_id(parsed, account_id or parsed.get("agent_id", ""))

        if space_id in candidates:
            continue

        subject = str(sess_data.get("subject", "")).strip()
        display_name = subject or str(sess_data.get("displayName", "")).strip()

        if parsed["type"] == "group_topic":
            tid = parsed["thread_id"]
            mirror = SpaceMirrorTelegram(
                chat_id=parsed["group_chat_id"],
                thread_id=tid,
            )
            topic_label = f"Topic #{tid}"
            full_name = f"{display_name} > {topic_label}" if display_name else topic_label
            wake = _sanitize_wake_word(topic_label)
        else:
            mirror = SpaceMirrorTelegram(chat_id=parsed["chat_id"])
            full_name = display_name or account_id or "DM"
            wake = _sanitize_wake_word(full_name)

        candidates[space_id] = {
            "space_id": space_id,
            "display_name": full_name,
            "wake_word": wake,
            "parsed": parsed,
            "account_id": account_id,
            "session_key": sess_key,
            "mirror": mirror,
        }

    if bot_token and candidates:
        groups: dict[str, list[str]] = {}
        for info in candidates.values():
            p = info["parsed"]
            if p["type"] == "group_topic":
                groups.setdefault(p["group_chat_id"], []).append(p["thread_id"])

        topic_names: dict[str, dict[str, str]] = {}
        for gid, tids in groups.items():
            names = await fetch_topic_names(bot_token, gid, tids)
            if names:
                topic_names[gid] = names

        for info in candidates.values():
            p = info["parsed"]
            if p["type"] == "group_topic":
                gid = p["group_chat_id"]
                tid = p["thread_id"]
                tname = topic_names.get(gid, {}).get(tid, "")
                if tname:
                    subject = str(info.get("display_name", "")).split(" > ")[0]
                    info["display_name"] = f"{subject} > {tname}" if subject else tname
                    info["wake_word"] = _sanitize_wake_word(tname)

    result: list[dict[str, Any]] = []
    for space_id, info in candidates.items():
        existing = existing_spaces.get(space_id)
        if existing:
            space_dict = existing.to_dict()
            space_dict["is_new"] = False
        else:
            space = VoiceSpace(
                id=space_id,
                display_name=info["display_name"],
                wake_word=info["wake_word"],
                mode="direct",
                participants=[
                    SpaceParticipant(
                        bot_id=info["account_id"] or info["parsed"].get("agent_id", ""),
                        session_key=info["session_key"],
                    )
                ],
                mirror_telegram=info["mirror"],
            )
            space_dict = space.to_dict()
            space_dict["is_new"] = True
        result.append(space_dict)

    return result


def _iter_telegram_sessions(
    sessions: list[dict[str, Any]],
) -> list[tuple[str, dict[str, Any]]]:
    """Filter and yield (session_key, session_data) for Telegram sessions.

    Supports two input shapes:
    1. Gateway sessions_list result: list of dicts with 'key' field
    2. Raw sessions.json: single dict where keys are session keys
    """
    out: list[tuple[str, dict[str, Any]]] = []

    if sessions and isinstance(sessions[0], dict) and "key" in sessions[0]:
        for s in sessions:
            key = str(s.get("key", "")).strip()
            if not key or not _is_user_session(key):
                continue
            channel = str((s.get("deliveryContext") or {}).get("channel", "")).strip()
            if channel != "telegram" and ":telegram:" not in key:
                continue
            out.append((key, s))
    elif sessions and isinstance(sessions, list) and len(sessions) == 1 and isinstance(sessions[0], dict):
        raw = sessions[0]
        for key, data in raw.items():
            if not isinstance(data, dict):
                continue
            if not _is_user_session(key):
                continue
            if ":telegram:" not in key:
                continue
            channel = str(data.get("channel", "")).strip()
            if channel != "telegram":
                continue
            out.append((key, data))

    return out
