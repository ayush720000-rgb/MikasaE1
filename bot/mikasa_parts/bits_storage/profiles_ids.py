"""Fonts, rankings, identity lookup and id results.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

from typing import Any
import html
import logging
import re
import unicodedata

from aiogram.types import Message

from .. import boot_config
from ..lazy import LazyModule
from . import bits_config
from . import bits_io

members_settings_admin = LazyModule("bot.mikasa_parts", "members_settings_admin")
mass_actions_members = LazyModule("bot.mikasa_parts", "mass_actions_members")


def _game_wins(profile: dict) -> int:
    return sum(
        bits_config._safe_int(profile.get(key, 0))
        for key in ("dart_wins", "scramble_wins", "chain_wins", "word_hush_wins", "wordseek_wins", "rapidtyping_wins")
    )


def _overall_rankings(data: dict) -> tuple[dict[int, dict], dict[int, dict[str, int]], list[int]]:
    profiles: dict[int, dict] = {}
    for raw_id, profile in data.items():
        if not isinstance(profile, dict) or profile.get("is_bot") or profile.get("is_deleted"):
            continue
        try:
            profiles[int(raw_id)] = profile
        except (TypeError, ValueError):
            continue

    metrics = {
        "money": lambda profile: bits_config._safe_int(profile.get("balance", 0)),
        "kills": lambda profile: bits_config._safe_int(profile.get("kills", 0)),
        "games": _game_wins,
    }
    ranks: dict[int, dict[str, int]] = {user_id: {} for user_id in profiles}
    for metric, score in metrics.items():
        ordered = sorted(
            profiles,
            key=lambda user_id: (-score(profiles[user_id]), user_id),
        )
        prior_score = None
        prior_rank = 0
        for index, user_id in enumerate(ordered, start=1):
            current_score = score(profiles[user_id])
            if index == 1 or current_score != prior_score:
                prior_rank = index
                prior_score = current_score
            ranks[user_id][metric] = prior_rank
    overall = sorted(
        profiles,
        key=lambda user_id: (
            sum(ranks[user_id].values()),
            -_game_wins(profiles[user_id]),
            -bits_config._safe_int(profiles[user_id].get("balance", 0)),
            user_id,
        ),
    )
    for rank, user_id in enumerate(overall, start=1):
        ranks[user_id]["overall"] = rank
    return profiles, ranks, overall


def _display_width(value: str) -> int:
    """Approximate terminal-cell width for Unicode profile borders."""
    width = 0
    for char in str(value):
        if unicodedata.combining(char) or char in ("\u200d", "\ufe0f"):
            continue
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def _balance_profile_text(profile: dict, rank: int | None, user_id: int) -> str:
    player_name = str(profile.get("name") or "Player").strip() or "Player"
    clickable_name = members_settings_admin.mentions_members.make_mention(user_id, player_name)
    rank_text = f"#{rank}" if rank is not None else "—"
    xp = max(0, bits_config._safe_int(profile.get("xp", 0)))
    level = xp // 100
    progress = xp % 100
    # Header width follows the actual display name; no fixed cap that clips long names.
    visible_title = f"💕 {player_name}'s ᴘʀᴏғɪʟᴇ 💕"
    frame_width = max(26, _display_width(visible_title) + 8)
    top_fill = max(3, frame_width - _display_width(visible_title) - 8)
    top = f"╭━━━ {visible_title} " + "━" * top_fill + "╮"
    bottom = "╰" + "━" * max(1, _display_width(top) - 2) + "╯"
    return (
        f"{top}\n\n"
        f"👤 ɴᴀᴍᴇ ┊ {clickable_name}\n"
        f"💰 ʙɪᴛꜱ ┊ {bits_config._safe_int(profile.get('balance', 0)):,}\n"
        f"⭐ xᴘ ┊ {xp:,}  ·  ʟᴠʟ {level} ({progress}/100)\n"
        f"🔫 ᴋɪʟʟꜱ ┊ {bits_config._safe_int(profile.get('kills', 0)):,}\n"
        f"✴️ ᴘᴏɪɴᴛꜱ ┊ {bits_config._safe_int(profile.get('points', 0)):,}\n"
        f"💎 ʀᴀɴᴋ ┊ {rank_text}\n\n"
        f"{bottom}"
    )


def _identity_from_user(user) -> dict:
    return {
        "kind": "Bot" if getattr(user, "is_bot", False) else "User",
        "id": int(user.id),
        "name": user.full_name or getattr(user, "first_name", None) or "Unknown",
        "username": getattr(user, "username", None),
    }


def _identity_from_chat(chat) -> dict:
    chat_type = getattr(chat, "type", "chat")
    kind = {
        "group": "Group",
        "supergroup": "Group",
        "channel": "Channel",
        "private": "User",
    }.get(chat_type, "Chat")
    name = (
        getattr(chat, "title", None)
        or getattr(chat, "full_name", None)
        or getattr(chat, "first_name", None)
        or "Unknown"
    )
    return {
        "kind": kind,
        "id": int(chat.id),
        "name": name,
        "username": getattr(chat, "username", None),
    }


def _known_user_by_username(username: str) -> dict | None:
    wanted = username.casefold().lstrip("@")
    for raw_id, profile in bits_io._load_bits().items():
        if isinstance(profile, dict) and str(profile.get("username") or "").casefold().lstrip("@") == wanted:
            return {
                "kind": "Bot" if profile.get("is_bot") else "User",
                "id": int(raw_id),
                "name": str(profile.get("name") or username),
                "username": profile.get("username") or username,
            }
    for members in reversed(tuple(boot_config.seen_members.values())):
        for raw_id, info in members.items():
            if not isinstance(info, dict):
                continue
            history = info.get("username_history", [])
            candidates = [info.get("username")]
            if isinstance(history, list):
                candidates.extend(history)
            if any(str(value or "").casefold().lstrip("@") == wanted for value in candidates):
                return {
                    "kind": "User",
                    "id": int(raw_id),
                    "name": str(info.get("name") or username),
                    "username": info.get("username") or username,
                }
    return None


async def _mtproto_identity(username: str) -> dict | None:
    """Look up any public @username (user, bot, group or channel) with the bot's MTProto client."""
    if not await mass_actions_members.zombies_members._mtproto_start():
        return None
    try:
        from telethon.utils import get_peer_id

        entity = await mass_actions_members.zombies_members._mt_client.get_entity(f"@{username}")
        entity_id = int(get_peer_id(entity))
    except Exception:
        logging.warning("MTProto could not resolve @%s", username, exc_info=True)
        return None
    if hasattr(entity, "first_name"):
        name = " ".join(p for p in (entity.first_name, getattr(entity, "last_name", None)) if p) or username
        return {
            "kind": "Bot" if getattr(entity, "bot", False) else "User",
            "id": entity_id,
            "name": name,
            "username": getattr(entity, "username", None),
        }
    return {
        "kind": "Channel" if getattr(entity, "broadcast", False) else "Group",
        "id": entity_id,
        "name": getattr(entity, "title", None) or username,
        "username": getattr(entity, "username", None),
    }


async def _resolve_id_targets(message: Message, args: str) -> tuple[list[dict], list[str]]:
    reply = message.reply_to_message
    if reply is not None:
        if reply.from_user is not None:
            return [_identity_from_user(reply.from_user)], []
        if reply.sender_chat is not None:
            return [_identity_from_chat(reply.sender_chat)], []
    if args.strip().casefold() in {"chat", "group", "channel"}:
        return [_identity_from_chat(message.chat)], []

    targets: list[dict] = []
    unresolved: list[str] = []
    for entity in getattr(message, "entities", None) or []:
        entity_type = getattr(entity, "type", None)
        if entity_type == "text_mention" or getattr(entity_type, "value", None) == "text_mention":
            entity_user = getattr(entity, "user", None)
            if entity_user is not None:
                targets.append(_identity_from_user(entity_user))
    usernames = re.findall(r"(?<![\w])@([A-Za-z0-9_]{5,32})", args)
    bot_user = None
    if usernames:
        try:
            bot_user = await boot_config._bot_me()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    for username in usernames:
        if bot_user is not None and bot_user.username and bot_user.username.casefold() == username.casefold():
            targets.append(_identity_from_user(bot_user))
            continue
        target = _known_user_by_username(username)
        if target is None:
            try:
                target = _identity_from_chat(await boot_config.bot.get_chat(f"@{username}"))
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
                target = await _mtproto_identity(username)  # any public @username, via API_ID/API_HASH
                if target is None:
                    unresolved.append(f"@{username}")
                    continue
        targets.append(target)
    for raw_id in re.findall(r"(?<!\w)-?\d{5,16}(?!\w)", args):
        try:
            target_id = int(raw_id)
            try:
                target = _identity_from_chat(await boot_config.bot.get_chat(target_id))
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
                member = await boot_config.bot.get_chat_member(message.chat.id, target_id)
                target = _identity_from_user(member.user)
            targets.append(target)
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            unresolved.append(raw_id)

    if not targets and not unresolved:
        if message.from_user is not None:
            targets.append(_identity_from_user(message.from_user))
        else:
            targets.append(_identity_from_chat(message.chat))
    unique: list[dict] = []
    seen_ids: set[int] = set()
    for target in targets:
        if target["id"] not in seen_ids:
            unique.append(target)
            seen_ids.add(target["id"])
    return unique, unresolved


def _member_history(user_id: int, current_name: str, current_username: str | None) -> tuple[list[str], list[str]]:
    names: list[str] = []
    usernames: list[str] = []

    def append_unique(values: list[str], value: Any) -> None:
        if isinstance(value, str):
            value = value.strip().lstrip("@") if values is usernames else value.strip()
            if value and value not in values:
                values.append(value)

    for members in boot_config.seen_members.values():
        info = members.get(user_id, members.get(str(user_id), {}))
        if not isinstance(info, dict):
            continue
        for value in info.get("name_history", []) if isinstance(info.get("name_history"), list) else []:
            append_unique(names, value)
        append_unique(names, info.get("name"))
        for value in info.get("username_history", []) if isinstance(info.get("username_history"), list) else []:
            append_unique(usernames, value)
        append_unique(usernames, info.get("username"))
    profile = bits_io._load_bits().get(str(user_id), {})
    if isinstance(profile, dict):
        append_unique(names, profile.get("name"))
        append_unique(usernames, profile.get("username"))
    append_unique(names, current_name)
    append_unique(usernames, current_username)
    return names[-100:], usernames[-100:]


def _id_result_text(target: dict) -> str:
    username = str(target.get("username") or "").strip().lstrip("@")
    username_text = f"@{html.escape(username)}" if username else "—"
    return (
        f"<b>{html.escape(str(target['kind']))}</b>\n"
        f"{html.escape(str(target['name']))}\n"
        f"ID: <code>{int(target['id'])}</code>\n"
        f"Username: {username_text}"
    )
