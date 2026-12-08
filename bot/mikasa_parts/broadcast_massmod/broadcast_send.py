"""Building and sending broadcasts: buttons, delivery, /allcast, /dmcast and /gcast.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts)."""

import asyncio
import html
import logging
import secrets
import time

from aiogram import F
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import style
from .. import members_settings_admin
from .. import couple_search_moderation
from .. import panel_core
from . import send_mode
from . import shared_state


_broadcast_running = False
_broadcast_cancel = False


async def _delete_quietly(chat_id: int, message_id: int) -> bool:
    try:
        return bool(await boot_config.bot.delete_message(chat_id, message_id))
    except Exception:
        logging.warning("Could not remove a forwarded message", exc_info=True)
        return False


async def _send_sender_line(chat_id: int, user) -> None:
    """The '~ name' line, sent on its own when the message itself has no room for it."""
    text, entities = send_mode.with_sender("", [], user)
    await boot_config.bot.send_message(chat_id, text, entities=entities or None, parse_mode=None)


async def _send_payload(chat_id: int, payload: dict, **extra) -> Message:
    """Send a payload exactly: text with its formatting and buttons, or a copy of the original message.

    In visible mode the sender's name is shown: a real forward when Telegram allows it, otherwise
    a clickable '~ name' is added (to the caption, the text, or as its own line)."""
    bot = boot_config.bot
    markup = payload.get("reply_markup")
    visible = send_mode.is_visible(payload)
    if visible and send_mode.can_forward(payload):
        try:
            sent = await bot.forward_message(chat_id, payload["from_chat"], payload["message_id"])
        except TelegramBadRequest:
            logging.warning("Forwarding was refused; sending a copy with the sender's name", exc_info=True)
        else:
            if not send_mode.hides_sender(sent):
                return sent
            if not await _delete_quietly(chat_id, sent.message_id):  # can't take the hidden name off: keep it
                await _send_sender_line(chat_id, payload["sender"])
                return sent
    tag_apart = False
    if payload["kind"] == "text":
        text, entities = payload["text"], payload["entities"] or []
        if visible:
            joined = send_mode.with_sender(text, entities, payload["sender"])
            if joined is None:
                tag_apart = True
            else:
                text, entities = joined
        try:
            sent = await bot.send_message(
                chat_id,
                text,
                entities=entities or None,
                parse_mode=None,
                reply_markup=markup,
                **extra,
            )
            if tag_apart:
                await _send_sender_line(chat_id, payload["sender"])
            return sent
        except TelegramBadRequest:
            if payload.get("from_chat") is None:
                raise
            logging.warning("Exact text send was rejected; copying the original instead", exc_info=True)
    kwargs = dict(extra)
    if visible and payload.get("captionable"):
        joined = send_mode.with_sender(
            payload.get("caption") or "",
            payload.get("caption_entities") or [],
            payload["sender"],
            limit=send_mode.CAPTION_MAX,
        )
        if joined is None:
            tag_apart = True
            if "caption" in payload:
                kwargs.update(caption=payload["caption"], caption_entities=payload["caption_entities"] or None)
        else:
            kwargs.update(caption=joined[0], caption_entities=joined[1] or None)
        kwargs["parse_mode"] = None
    elif "caption" in payload:  # media caption with its button lines removed
        kwargs.update(
            caption=payload["caption"],
            caption_entities=payload["caption_entities"] or None,
            parse_mode=None,
        )
    elif visible:  # no caption on this kind of message (sticker, dice, text copy...): name goes apart
        tag_apart = True
    sent = await bot.copy_message(chat_id, payload["from_chat"], payload["message_id"], reply_markup=markup, **kwargs)
    if tag_apart:
        await _send_sender_line(chat_id, payload["sender"])
    return sent


async def _broadcast_send_one(user_id: int, payload: dict) -> None:
    await _send_payload(user_id, payload)


async def _broadcast_deliver(user_id: int, payload: dict) -> str:
    """'ok', 'blocked' (they never started me or blocked me) or 'failed'."""
    for _ in range(3):
        try:
            await _broadcast_send_one(user_id, payload)
            return "ok"
        except TelegramRetryAfter as e:
            await asyncio.sleep(min(int(e.retry_after) + 1, 30))
        except (TelegramNetworkError, TelegramServerError):
            await asyncio.sleep(1.5)
        except TelegramAPIError as e:
            text = members_settings_admin.admin_rights._api_error_text(e).casefold()
            if any(
                k in text
                for k in ("blocked", "deactivated", "chat not found", "forbidden", "user is deleted", "kicked")
            ):
                shared_state._forget_target(user_id)
                return "blocked"
            logging.warning("Broadcast to %s failed: %s", user_id, text)
            return "failed"
    return "failed"


async def _broadcast_gate(message: Message) -> bool:
    if message.chat.type != "private":
        if await panel_core._is_panel_staff(message):
            await message.reply(
                members_settings_admin.admin_rights._mod_note("🔒", "Use this command in my DM."), parse_mode="HTML"
            )
        return False
    if not panel_core._panel_allowed(message.from_user):
        return False
    if not panel_core._mod_has(message.from_user.id, "broadcast"):
        await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "🔒", style.reply_line("broadcast_perm")
            ),
            parse_mode="HTML",
        )
        return False
    return True


def _broadcast_label(payload: dict) -> str:
    return html.escape(payload["preview"][:120] + ("…" if len(payload["preview"]) > 120 else ""))


async def _broadcast_command(message: Message, scope: str) -> None:
    if not await _broadcast_gate(message):
        return
    cmd = shared_state.SCOPE_COMMAND[scope]
    targets = shared_state._scope_targets(scope)
    where = shared_state.SCOPE_WHERE[scope]
    nobody = members_settings_admin.admin_rights._mod_note(
        "ℹ️",
        (
            "I'm not in any groups yet, so there is nobody to send to."
            if scope == "groups"
            else "Nobody to send to yet: no DMs since tracking began and I'm in no groups."
            if scope == "all"
            else "Nobody has started me in DM since tracking began, so there is nobody to send to yet."
        ),
    )
    tokens = (message.text or "").split()[1:]
    if (
        message.content_type == "text"
        and len(tokens) == 1
        and shared_state._capture_count(tokens[0]) is not None
        and message.reply_to_message is None
    ):
        if not targets:
            return await message.reply(nobody, parse_mode="HTML")
        n = shared_state._capture_count(tokens[0])
        token = secrets.token_hex(6)
        shared_state.pending_broadcasts[token] = {
            "kind": "capture",
            "n": n,
            "owner": message.from_user.id,
            "at": time.time(),
            "scope": scope,
            "preview": f"your next {n} message{'s' if n != 1 else ''}",
            "media": True,
        }
        return await message.reply(
            couple_search_moderation._mod_card(
                "📢",
                "multi-broadcast confirmation",
                [("👥", "recipients", f"<b>{len(targets)}</b>"), ("🔢", "messages", f"<b>{n}</b>")],
                f"Your next messages will go to {where}. This can't be undone.",
            ),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Start", callback_data=f"bc:go:{token}", style="danger"),
                        InlineKeyboardButton(text="❌ Cancel", callback_data=f"bc:no:{token}", style="primary"),
                    ]
                ]
            ),
        )
    _, body, entities = shared_state._broadcast_parse(message, with_target=False)
    then = 0
    if message.content_type != "text":
        body, entities = "", []  # commands in captions aren't read: reply to the message instead
    elif (
        message.reply_to_message is not None and len(tokens) == 1 and shared_state._capture_count(tokens[0]) is not None
    ):
        then = shared_state._capture_count(tokens[0]) - 1  # "/gcast 4" on a reply: that message, then the next 3
        body, entities = "", []
    payload, error = shared_state._broadcast_payload(message, body, entities)
    if payload is not None:
        send_mode.stamp(payload, message)
    if payload is not None and then > 0:
        payload["then"] = then
    if payload is None:
        note = (
            (
                f"Usage: <code>/{cmd} &lt;message&gt;</code>\n"
                f"Reply to any message with <code>/{cmd}</code> to send that exact message, "
                f"or <code>/{cmd} 4</code> to also send the next 3 messages you post."
            )
            if error == "empty"
            else html.escape(error)
        )
        return await message.reply(members_settings_admin.admin_rights._mod_note("ℹ️", note), parse_mode="HTML")
    if _broadcast_running:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "⏳", "A broadcast is already running. Wait for it to finish."
            ),
            parse_mode="HTML",
        )
    if not targets:
        return await message.reply(nobody, parse_mode="HTML")
    now = time.time()
    for key in [
        k for k, v in shared_state.pending_broadcasts.items() if now - v["at"] > shared_state.BROADCAST_CONFIRM_TTL
    ]:
        shared_state.pending_broadcasts.pop(key, None)
    token = secrets.token_hex(6)
    shared_state.pending_broadcasts[token] = {**payload, "owner": message.from_user.id, "at": now, "scope": scope}
    await message.reply(
        couple_search_moderation._mod_card(
            "📢",
            "broadcast confirmation",
            [
                ("👥", "recipients", f"<b>{len(targets)}</b>"),
                ("📎", "attachment", "yes" if payload["media"] else "no"),
                ("📝", "message", _broadcast_label(payload)),
                ("🎭", "sent as", send_mode.MODE_LABELS[send_mode.current_mode()]),
            ],
            f"This goes to {where} and can't be undone.",
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Send to all", callback_data=f"bc:go:{token}", style="danger"),
                    InlineKeyboardButton(text="❌ Cancel", callback_data=f"bc:no:{token}", style="primary"),
                ]
            ]
        ),
    )


@boot_config.dp.message(Command("allcast", ignore_mention=False))
async def cmd_allcast(message: Message):
    await _broadcast_command(message, "all")


@boot_config.dp.message(Command("dmcast", ignore_mention=False))
async def cmd_dmcast(message: Message):
    await _broadcast_command(message, "dm")


@boot_config.dp.message(Command("gcast", "gbroadcast", ignore_mention=False))
async def cmd_gcast(message: Message):
    await _broadcast_command(message, "groups")


@boot_config.dp.callback_query(F.data.startswith("bc:"))
async def cb_broadcast(call: CallbackQuery):
    global _broadcast_running
    if not await panel_core._panel_guard(call):
        return
    try:
        _, action, token = call.data.split(":")
    except ValueError:
        return await call.answer(style.reply_line("bad_input"), show_alert=True)
    payload = shared_state.pending_broadcasts.get(token)
    if (
        payload is None
        or payload["owner"] != call.from_user.id
        or time.time() - payload["at"] > shared_state.BROADCAST_CONFIRM_TTL
    ):
        shared_state.pending_broadcasts.pop(token, None)
        return await call.answer(style.reply_line("expired"), show_alert=True)
    if action == "no":
        shared_state.pending_broadcasts.pop(token, None)
        await call.answer("Cancelled.")
        return await panel_core._pn_edit(
            call.message,
            couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "nothing was sent")]),
            parse_mode="HTML",
        )
    if action != "go":
        return await call.answer(style.reply_line("bad_input"), show_alert=True)
    if payload.get("kind") == "capture":
        shared_state.pending_broadcasts.pop(token, None)
        await call.answer("Ready.")
        scope = payload.get("scope", "dm")
        targets = shared_state._scope_targets(scope)
        label = shared_state._scope_label(scope, len(targets))
        shared_state.capture_sessions[call.from_user.id] = {
            "kind": "gcast" if scope == "groups" else "broadcast",
            "left": payload["n"],
            "total": payload["n"],
            "label": label,
            "dm_chat": call.from_user.id,
            "at": time.time(),
            "ok": 0,
            "failed": 0,
            "delivered": 0,
            "unreachable": 0,
            "error": None,
            "lock": asyncio.Lock(),
            "recipients": targets,
        }
        return await panel_core._pn_edit(
            call.message,
            couple_search_moderation._mod_card(
                "🔁",
                "multi-send ready",
                [("🎯", "to", label), ("🔢", "messages", f"<b>{payload['n']}</b>")],
                "Send your next messages here. /stop cancels.",
            ),
            parse_mode="HTML",
        )
    if _broadcast_running:
        return await call.answer(style.reply_line("broadcast_running"), show_alert=True)
    shared_state.pending_broadcasts.pop(token, None)
    _broadcast_running = True
    await call.answer("Sending…")
    status = await panel_core._pn_edit(
        call.message,
        couple_search_moderation._mod_card("📢", "broadcast running", [("⏳", "status", "starting...")]),
        parse_mode="HTML",
    )
    then = payload.get("then", 0)
    if then:
        scope = payload.get("scope", "dm")
        targets = shared_state._scope_targets(scope)
        label = shared_state._scope_label(scope, len(targets))
        shared_state.capture_sessions[call.from_user.id] = {
            "kind": "gcast" if scope == "groups" else "broadcast",
            "left": then,
            "total": then,
            "label": label,
            "dm_chat": call.from_user.id,
            "at": time.time(),
            "ok": 0,
            "failed": 0,
            "delivered": 0,
            "unreachable": 0,
            "error": None,
            "lock": asyncio.Lock(),
            "recipients": targets,
        }
    boot_config._spawn(_run_broadcast(status, payload, shared_state._scope_targets(payload.get("scope", "dm"))))


async def _run_broadcast(status, payload: dict, recipients: list[int]) -> None:
    global _broadcast_running
    sent = blocked = failed = 0
    last = 0.0
    try:
        for count, user_id in enumerate(recipients, start=1):
            if _broadcast_cancel:
                break
            result = await _broadcast_deliver(user_id, payload)
            if result == "ok":
                sent += 1
            elif result == "blocked":
                blocked += 1
            else:
                failed += 1
            await asyncio.sleep(0.05)
            now = time.monotonic()
            if count % 30 == 0 and now - last >= 4:
                last = now
                try:
                    await status.edit_text(
                        couple_search_moderation._mod_card(
                            "📢",
                            "broadcast running",
                            [
                                ("✅", "sent", f"<b>{sent}</b>"),
                                ("🚫", "unreachable", f"<b>{blocked}</b>"),
                                ("⚠️", "failed", f"<b>{failed}</b>"),
                                ("🔎", "progress", f"<b>{count}/{len(recipients)}</b>"),
                            ],
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)
    except Exception:
        logging.exception("Broadcast crashed")
    finally:
        _broadcast_running = False
    try:
        await status.edit_text(
            couple_search_moderation._mod_card(
                "📢",
                "broadcast done",
                [
                    ("✅", "sent", f"<b>{sent}</b>"),
                    ("🚫", "unreachable", f"<b>{blocked}</b>"),
                    ("⚠️", "failed", f"<b>{failed}</b>"),
                ],
                "Unreachable people (blocked me) were removed from the list.",
            ),
            parse_mode="HTML",
        )
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
