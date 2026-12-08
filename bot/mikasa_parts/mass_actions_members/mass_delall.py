"""/delall: mass deletion of messages.

Part of bot/mikasa_parts/mass_actions_members/ (one of several parts)."""

import asyncio
import html
import logging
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
from .. import spaces_registry


# ── /delall: delete every message in the group (old ones too) ───────────────
delall_tasks: dict[int, asyncio.Task] = {}


@boot_config.dp.message(Command("delall", ignore_mention=False))
async def cmd_delall(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    if not await members_settings_admin.mentions_members._verify_mass_actor(message.chat.id, message.from_user.id):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "🚫", style.reply_line("creator_only")
            ),
            parse_mode="HTML",
        )
    if not await members_settings_admin.admin_rights.bot_is_admin(message.chat.id):
        return await message.reply(members_settings_admin.admin_rights.BOT_NOT_ADMIN_TEXT, parse_mode="HTML")
    if await couple_search_moderation._need_rights(message, "can_delete_messages"):
        return
    chat_id = message.chat.id
    if chat_id in delall_tasks and not delall_tasks[chat_id].done():
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "⏳", style.reply_line("mass_running")
            ),
            parse_mode="HTML",
        )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🗑 Yes, Delete Everything", callback_data="delall_do", style="danger"),
                InlineKeyboardButton(text="❌ Cancel", callback_data="delall_cancel", style="primary"),
            ]
        ]
    )
    await message.reply(
        couple_search_moderation._mod_card(
            "🗑",
            "delete all confirmation",
            [
                ("⚠️", "action", "<b>every message</b> in this group will be deleted, including old ones"),
                ("📌", "note", "only what Telegram lets the bot delete; very old messages may be skipped"),
                ("⛔", "stop", "an admin can cancel at any time with <code>/stop</code>"),
            ],
            "This cannot be undone. Are you sure?",
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data == "delall_cancel")
async def cb_delall_cancel(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    if not await members_settings_admin.mentions_members._verify_mass_actor(call.message.chat.id, call.from_user.id):
        return await call.answer(style.reply_line("creator_only"), show_alert=True)
    await call.answer("Cancelled.")
    await call.message.edit_text(
        couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "nothing was deleted")]),
        parse_mode="HTML",
    )


@boot_config.dp.callback_query(F.data == "delall_do")
async def cb_delall_do(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    chat_id = call.message.chat.id
    if not await members_settings_admin.mentions_members._verify_mass_actor(chat_id, call.from_user.id):
        return await call.answer(style.reply_line("creator_only"), show_alert=True)
    if chat_id in delall_tasks and not delall_tasks[chat_id].done():
        return await call.answer(style.reply_line("mass_running"), show_alert=True)
    if not await members_settings_admin.admin_rights.bot_is_admin(chat_id):
        return await call.answer(style.reply_line("bot_not_admin"), show_alert=True)
    await call.answer("Starting now…")
    status = await call.message.edit_text(
        couple_search_moderation._mod_card("🗑", "delete all running", [("⏳", "status", "deleting messages...")]),
        parse_mode="HTML",
    )
    couple_search_moderation._MASS_T0[chat_id] = time.monotonic()
    delall_tasks[chat_id] = boot_config._spawn(_run_delall(chat_id, status))


async def _run_delall(chat_id: int, status) -> None:
    """Walk message ids from this message down to 1 in batches of 100.

    Telegram skips ids that do not exist / cannot be deleted, so this also
    clears history from before Mikasa joined (as far as Telegram allows).
    """
    upper = status.message_id - 1  # keep the status message itself
    preview = await spaces_registry._preview_messages(chat_id, list(range(max(1, upper - 11), upper + 1)))
    if preview:
        try:
            await status.edit_text(
                couple_search_moderation._mod_card(
                    "🗑",
                    "delete all running",
                    [("👀", "about to delete", "the newest messages shown below"), ("⏳", "status", "deleting...")],
                )
                + "\n<blockquote expandable>"
                + "\n".join(preview)
                + "</blockquote>",
                parse_mode="HTML",
            )
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    batches = 0
    aborted = None
    last = 0.0
    try:
        hi = upper
        while hi >= 1:
            ids = list(range(max(1, hi - 99), hi + 1))
            for attempt in range(5):
                try:
                    await boot_config.bot.delete_messages(chat_id, ids)
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(max(1, int(e.retry_after) + 1))
                except (TelegramNetworkError, TelegramServerError):
                    await asyncio.sleep(min(8, 1.5**attempt))
                except TelegramBadRequest as e:
                    text = members_settings_admin.admin_rights._api_error_text(e).casefold()
                    if "rights" in text or "administrator" in text or "forbidden" in text:
                        aborted = members_settings_admin.admin_rights._oops_plain(e, "delete all rights")
                    break
                except TelegramAPIError as e:
                    aborted = members_settings_admin.admin_rights._oops_plain(e, "delete all")
                    break
            if aborted:
                break
            batches += 1
            hi -= 100
            await asyncio.sleep(0.35)
            now = time.monotonic()
            if now - last >= 6:
                last = now
                try:
                    await status.edit_text(
                        couple_search_moderation._mod_card(
                            "🗑",
                            "delete all running",
                            [("🔎", "checked ids", f"<b>{upper - max(hi, 0)}</b> / <b>{upper}</b>")],
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)
        title = "delete all stopped" if aborted else "delete all done"
        rows = [("🔎", "ids scanned", f"<b>{min(batches * 100, upper)}</b> / <b>{upper}</b>")]
        if aborted:
            rows.append(("⚠️", "reason", html.escape(aborted)))
        await status.edit_text(
            couple_search_moderation._mod_card_timed(
                chat_id, "🗑", title, rows, "Everything Telegram allowed was deleted."
            ),
            parse_mode="HTML",
        )
    except asyncio.CancelledError:
        try:
            await status.edit_text(
                couple_search_moderation._mod_card(
                    "⛔", "delete all stopped", [("🔎", "batches done", f"<b>{batches}</b>")]
                ),
                parse_mode="HTML",
            )
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
    finally:
        delall_tasks.pop(chat_id, None)
