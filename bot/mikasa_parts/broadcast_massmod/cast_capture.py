"""/cast and /capture, and resolving the target group.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts)."""

import asyncio
import html
import logging
import re
import time

from aiogram import F
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message, ReplyParameters, ReactionTypeEmoji

from .. import boot_config
from .. import style
from .. import members_settings_admin
from .. import couple_search_moderation
from .. import spaces_registry
from .. import panel_commands
from ..lazy import LazyModule
from . import broadcast_send
from . import send_mode
from . import shared_state

mass_actions_members = LazyModule("bot.mikasa_parts", "mass_actions_members")
chat_party_games = LazyModule("bot.mikasa_parts", "chat_party_games")


def _known_chat_for_bare_id(number: int) -> int | None:
    """A group ID typed without its minus sign, e.g. 1898831862 for -1001898831862."""
    for candidate in (-int(f"100{number}"), -number):
        if candidate in spaces_registry.bot_groups:
            return candidate
    return None


async def _cast_resolve(token: str) -> int | None:
    name = token.lstrip("@")
    if re.fullmatch(r"-?\d+", name):  # user id, or a group id such as -1001234567890
        number = int(name)
        if number > 0 and number not in shared_state.dm_users:
            chat_id = _known_chat_for_bare_id(number)
            if chat_id is not None:  # a group Mikasa is in, given without the -100
                return chat_id
        return number
    for user_id, info in shared_state.dm_users.items():
        if info.get("username") == name.lower():
            return user_id
    try:
        found = await boot_config.bot.get_chat("@" + name)
        if getattr(found, "type", "") in {"private", "group", "supergroup"}:
            return found.id
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    if mass_actions_members.zombies_members._mt_client is not None:
        try:
            entity = await mass_actions_members.zombies_members._mt_client.get_entity(name)
            if getattr(entity, "id", None) and hasattr(entity, "first_name"):
                return int(entity.id)
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    return None


@boot_config.dp.message(Command("cast", ignore_mention=False))
async def cmd_cast(message: Message):
    if not await broadcast_send._broadcast_gate(message):
        return
    tokens = (message.text or "").split()[1:]
    if message.content_type == "text" and len(tokens) == 2 and shared_state._capture_count(tokens[0]) is not None:
        uid = await _cast_resolve(tokens[1])
        if uid is None:
            return await message.reply(
                members_settings_admin.admin_rights._mod_note(
                    "❌",
                    style.reply_line("cast_not_found"),
                ),
                parse_mode="HTML",
            )
        name = html.escape(shared_state.dm_users.get(uid, {}).get("name") or str(uid))
        return await _capture_start(
            message, "cast", shared_state._capture_count(tokens[0]), f"{name} · <code>{uid}</code>", uid=uid
        )
    target, body, entities = shared_state._broadcast_parse(message, with_target=True)
    usage = members_settings_admin.admin_rights._mod_note(
        "ℹ️",
        "Usage: <code>/cast &lt;@username|id&gt; &lt;message&gt;</code>\nReply to a message with <code>/cast &lt;@username|id&gt;</code> to send it exactly.",
    )
    if not target:
        return await message.reply(usage, parse_mode="HTML")
    payload, error = shared_state._broadcast_payload(message, body, entities)
    if payload is None:
        return await message.reply(
            usage if error == "empty" else members_settings_admin.admin_rights._mod_note("ℹ️", html.escape(error)),
            parse_mode="HTML",
        )
    send_mode.stamp(payload, message)
    user_id = await _cast_resolve(target)
    if user_id is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "❌",
                style.reply_line("cast_not_found"),
            ),
            parse_mode="HTML",
        )
    result = await broadcast_send._broadcast_deliver(user_id, payload)
    label = html.escape(
        shared_state.dm_users.get(user_id, {}).get("name") or spaces_registry.bot_groups.get(user_id) or str(user_id)
    )
    if result == "ok":
        return await message.reply(
            couple_search_moderation._mod_card(
                "📨",
                "message sent",
                [
                    ("👤" if user_id > 0 else "📢", "to", f"{label} · <code>{user_id}</code>"),
                    ("💬", "message", broadcast_send._broadcast_label(payload)),
                ],
            ),
            parse_mode="HTML",
        )
    if user_id < 0 and result in {"blocked", "failed"}:  # a group, not a person
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "🚫",
                style.replies.pick_fmt("missing_right", right="Post Messages"),
            ),
            parse_mode="HTML",
        )
    if result == "blocked" and user_id > 0 and re.fullmatch(r"100\d{7,}", str(user_id)):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️",
                f"That looks like a group ID. Put a minus sign in front: <code>/cast -{user_id} …</code>. If it still fails, I'm not in that chat (see /groups).",
            ),
            parse_mode="HTML",
        )
    if result == "blocked":
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "🚫", style.reply_line("link_unreachable")
            ),
            parse_mode="HTML",
        )
    await message.reply(
        members_settings_admin.admin_rights._mod_note("❌", style.reply_line("technical")),
        parse_mode="HTML",
    )


async def _capture_start(message, kind: str, n: int, label: str, **ctx) -> None:
    user = message.from_user
    shared_state.capture_sessions[user.id] = {
        "kind": kind,
        "left": n,
        "total": n,
        "label": label,
        "dm_chat": user.id,
        "at": time.time(),
        "ok": 0,
        "failed": 0,
        "delivered": 0,
        "unreachable": 0,
        "error": None,
        "lock": asyncio.Lock(),
        **ctx,
    }
    rows = [("🎯", "to", label), ("🔢", "messages", f"<b>{n}</b>")]
    if ctx.get("reply_to"):
        rows.append(("↩️", "reply to", f"<code>{ctx['reply_to']}</code>"))
    await message.reply(
        couple_search_moderation._mod_card(
            "🔁", "multi-send ready", rows, f"Send your next {n} message{'s' if n != 1 else ''} here. /stop cancels."
        ),
        parse_mode="HTML",
    )


async def _capture_active(message: Message) -> bool:
    user = message.from_user
    if message.chat.type != "private" or user is None or user.id not in shared_state.capture_sessions:
        return False
    if not boot_config.is_bot_owner_id(user.id) or (message.text or "").startswith("/"):
        return False
    if time.time() - shared_state.capture_sessions[user.id]["at"] > shared_state.CAPTURE_TTL:
        shared_state.capture_sessions.pop(user.id, None)
        return False
    return True


async def _capture_one(message: Message, session: dict) -> bool:
    """Copy this message (no sender name) to where the capture points. True if it went through."""
    kind = session["kind"]
    if kind == "send":
        extra = {}
        if session.get("reply_to"):
            extra["reply_parameters"] = ReplyParameters(
                message_id=session["reply_to"], allow_sending_without_reply=False
            )
        try:
            copied = await broadcast_send._send_payload(
                session["chat_id"], shared_state._snapshot_message(message), **extra
            )
            chat_party_games.conversation_replies._remember_conversation_reply(session["chat_id"], copied.message_id)
            return True
        except TelegramAPIError as e:
            session["error"] = re.sub(r"<[^>]+>", "", panel_commands._panel_api_note("Send", e))
            return False
    payload = send_mode.stamp(shared_state._snapshot_message(message), message)
    if kind == "cast":
        result = await broadcast_send._broadcast_deliver(session["uid"], payload)
        if result == "blocked":
            session["error"] = (
                style.replies.pick_fmt("missing_right", right="Post Messages")
                if session["uid"] < 0
                else "They haven't started me, or they blocked me."
            )
            session["left"] = 0  # nothing more can be delivered: finish now
        return result == "ok"
    delivered = 0
    for user_id in session["recipients"]:
        if await broadcast_send._broadcast_deliver(user_id, payload) == "ok":
            delivered += 1
        await asyncio.sleep(0.05)
    session["delivered"] += delivered
    session["unreachable"] += len(session["recipients"]) - delivered
    return delivered > 0


async def _capture_react(message: Message, ok: bool) -> None:
    try:
        await boot_config.bot.set_message_reaction(
            message.chat.id, message.message_id, reaction=[ReactionTypeEmoji(emoji="👍" if ok else "👎")]
        )
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)


@boot_config.dp.message(F.chat.type == "private", _capture_active)
async def cmd_capture(message: Message):
    user_id = message.from_user.id
    session = shared_state.capture_sessions.get(user_id)
    if session is None:
        return
    async with session["lock"]:  # one at a time, in the order they arrived
        if session["left"] <= 0 or shared_state.capture_sessions.get(user_id) is not session:
            return
        session["left"] -= 1
        ok = await _capture_one(message, session)
        session["at"] = time.time()
        session["ok" if ok else "failed"] += 1
        await _capture_react(message, ok)
        if session["left"] > 0:
            return
        shared_state.capture_sessions.pop(user_id, None)
    rows = [("🎯", "to", session["label"]), ("✅", "sent", f"<b>{session['ok']}/{session['total']}</b>")]
    if session["kind"] in ("broadcast", "gcast"):
        rows.append(("👥", "delivered", f"<b>{session['delivered']}</b> · 🚫 {session['unreachable']}"))
    if session["failed"]:
        rows.append(("⚠️", "failed", f"<b>{session['failed']}</b>"))
    if session["error"]:
        rows.append(("ℹ️", "last error", html.escape(session["error"])))
    await members_settings_admin.admin_rights._reply_to(
        message, couple_search_moderation._mod_card("🔁", "multi-send done", rows), parse_mode="HTML"
    )
