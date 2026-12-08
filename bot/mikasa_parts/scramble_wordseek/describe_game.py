"""Word describer game.

Part of bot/mikasa_parts/scramble_wordseek/ (one of several parts)."""

import asyncio
import html
import logging
import re
import secrets
import time

from aiogram import F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start
from bot.games import local_games


# ── WordDescriber (Entertainment; no economy rewards) ────────
active_describer: dict[int, dict] = {}
describe_custom_sessions: dict[int, int] = {}  # user_id -> group chat_id awaiting a custom word
describe_locks: dict[int, asyncio.Lock] = {}


async def _describe_generate_word() -> str:
    return local_games.describer_word()


def _describe_keyboard(chat_id: int, bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✍️ Custom Word",
                    url=f"https://t.me/{bot_username}?start=describe_{chat_id}",
                ),
                InlineKeyboardButton(text="👀 See Word", callback_data=f"describe:see:{chat_id}", style="primary"),
            ],
            [
                InlineKeyboardButton(text="🔄 Change", callback_data=f"describe:change:{chat_id}", style="success"),
                InlineKeyboardButton(text="🚪 Quit", callback_data=f"describe:quit:{chat_id}", style="danger"),
            ],
        ]
    )


def _describe_card(word: str, describer_name: str) -> str:
    return (
        "╭━━━ 🎭 <b>ᴡᴏʀᴅᴅᴇꜱᴄʀɪʙᴇʀ</b> 🎭 ━━━╮\n"
        f"┊ ✨ ᴅᴇꜱᴄʀɪʙᴇʀ ┊ {html.escape(describer_name)}\n"
        "┊ 🗯️ ᴅᴇꜱᴄʀɪʙᴇ ᴛʜᴇ ᴡᴏʀᴅ ᴡɪᴛʜᴏᴜᴛ ꜱᴀʏɪɴɢ ɪᴛ!\n"
        "╰━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        "<blockquote>✦ ᴏᴛʜᴇʀꜱ: ɢᴜᴇꜱꜱ ᴛʜᴇ ʜɪᴅᴅᴇɴ ᴡᴏʀᴅ!\n"
        "✦ ᴅᴇꜱᴄʀɪʙᴇʀ: ᴅᴇꜱᴄʀɪʙᴇ ᴛʜᴇ ᴡᴏʀᴅ ᴡɪᴛʜᴏᴜᴛ ʀᴇᴠᴇᴀʟɪɴɢ ɪᴛ.</blockquote>"
    )


@boot_config.dp.message(Command("describe", ignore_mention=False))
async def cmd_describe(message: Message):
    if message.from_user is None or message.chat.type not in {"group", "supergroup"}:
        await message.reply(
            "🎭 Start <code>/describe</code> in a group to play WordDescriber.",
            parse_mode="HTML",
        )
        return
    chat_id = message.chat.id
    if await boot_config._gate_reply(message, "WordDescriber", False):
        return
    lock = describe_locks.setdefault(chat_id, asyncio.Lock())
    async with lock:
        if chat_id in active_describer:
            await message.reply("🎭 A WordDescriber round is already running here. Finish it or press 🚪 Quit first.")
            return
        try:
            word = await _describe_generate_word()
        except Exception:
            logging.exception("WordDescriber word generation failed")
            await message.reply("🥀 I couldn't generate a word right now. Try /describe again in a moment.")
            return
        try:
            me = await boot_config._bot_me()
            username = me.username or ""
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            username = ""
        active_describer[chat_id] = {
            "word": word,
            "session_token": secrets.token_hex(8),
            "starter": message.from_user.id,
            "describer": message.from_user.id,
            "name": message.from_user.full_name,
            "message_id": None,
            "winner_lock": None,
        }
        sent = await message.reply(
            _describe_card(word, message.from_user.full_name),
            parse_mode="HTML",
            reply_markup=_describe_keyboard(chat_id, username),
        )
        active_describer[chat_id]["message_id"] = sent.message_id


async def _describe_claim_timeout(chat_id: int, state: dict, token: str) -> None:
    """No accept within 5 seconds: the game stops (it does not continue on its own)."""
    await asyncio.sleep(5)
    pending = state.get("pending") or {}
    if active_describer.get(chat_id) is not state or pending.get("token") != token:
        return
    state["pending"] = None
    active_describer.pop(chat_id, None)
    claim = pending.get("claim")
    if claim is not None:
        try:
            await claim.edit_text(
                f"{pending.get('result_text', '')}\n\n"
                "⏰ Winner didn't pick his turn. Use /describe to become the host.",
                parse_mode="HTML",
                reply_markup=None,
            )
        except Exception:
            logging.warning("Could not edit the WordDescriber claim message", exc_info=True)


@boot_config.dp.message()
async def worddescriber_message(message: Message):
    if message.from_user is None or message.chat.type not in {"group", "supergroup"}:
        raise SkipHandler
    text = (message.text or "").strip()
    if not text or text.startswith("/"):
        raise SkipHandler
    chat_id = message.chat.id
    state = active_describer.get(chat_id)
    if not state or message.from_user.is_bot:
        raise SkipHandler

    # A winner has exclusive first claim for five seconds; messages from others
    # cannot steal the next describing turn during that window.
    pending = state.get("pending")
    if pending and time.monotonic() < pending["until"]:
        raise SkipHandler

    if message.from_user.id != state["describer"]:
        if text.casefold().strip(" .,!?:;'\"") != state["word"].casefold():
            raise SkipHandler
        winner = message.from_user
        boot_config._spawn(keyboards_assets_start.start_help._win_big_reaction(message))
        state["pending"] = {
            "user_id": winner.id,
            "name": winner.full_name,
            "until": time.monotonic() + 5,
            "token": secrets.token_hex(6),
        }
        # Award +100 Bits and +2 points to the guesser
        async with bits_storage.bits_config.bits_lock:
            _wd_data = bits_storage.bits_io._load_bits()
            _wd_profile = bits_storage.bits_io._bits_profile(_wd_data, winner)
            _wd_profile["balance"] = bits_storage.bits_config._safe_int(_wd_profile.get("balance", 0)) + 100
            _wd_profile["describer_points"] = (
                bits_storage.bits_config._safe_int(_wd_profile.get("describer_points", 0)) + 2
            )
            bits_storage.bits_io._award_points(_wd_profile)
            bits_storage.bits_io._award_xp(_wd_profile, 10)
            bits_storage.bits_io._save_bits(_wd_data)
        result_text = (
            f"🎉 <b>{html.escape(winner.full_name)}</b> guessed it!\n"
            f"📝 Word: <code>{html.escape(state['word'].upper())}</code>\n"
            f"✴️ +2 Points + 💰 +100 Bits"
        )
        claim = await message.reply(
            result_text + "\n"
            "You have <b>5 seconds</b> to claim the next describing turn. "
            "A fresh word is being prepared!",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="✅ Accept turn", callback_data=f"describe:accept:{chat_id}", style="success"
                        )
                    ]
                ]
            ),
        )
        state["pending"]["claim"] = claim
        state["pending"]["result_text"] = result_text
        boot_config._spawn(_describe_claim_timeout(chat_id, state, state["pending"]["token"]))
        return

    # Cancel immediately if the describer reveals the secret word.
    normalized_text = re.sub(r"[^\w]+", " ", text.casefold()).strip()
    normalized_word = re.sub(r"[^\w]+", " ", state["word"].casefold()).strip()
    if normalized_word and re.search(rf"(?<!\w){re.escape(normalized_word)}(?!\w)", normalized_text):
        active_describer.pop(chat_id, None)
        describe_custom_sessions.pop(state.get("describer"), None)
        await members_settings_admin.admin_rights._reply_to(
            message,
            f"🚫 NO CHEATING! {html.escape(state.get('name') or message.from_user.full_name)} REVEALED THE WORD",
        )
        return
    # No generated hints or hint/message tracking.
    raise SkipHandler


@boot_config.dp.callback_query(F.data.startswith("describe:"))
async def worddescriber_callback(call: CallbackQuery):
    parts = (call.data or "").split(":")
    if len(parts) != 3:
        await call.answer("Invalid game action.", show_alert=True)
        return
    action, raw_chat = parts[1], parts[2]
    try:
        chat_id = int(raw_chat)
    except ValueError:
        await call.answer("Invalid game.", show_alert=True)
        return
    state = active_describer.get(chat_id)
    if not state:
        await call.answer("This WordDescriber game has ended.", show_alert=True)
        return
    if action == "accept":
        pending = state.get("pending")
        if (
            not pending
            or not call.from_user
            or call.from_user.id != pending["user_id"]
            or time.monotonic() >= pending["until"]
        ):
            return await call.answer("Only the guesser can claim this turn, within 5 seconds.", show_alert=True)
        state["pending"] = None
        state["describer"] = pending["user_id"]
        state["name"] = pending["name"]
        try:
            state["word"] = await _describe_generate_word()
        except Exception:
            logging.exception("WordDescriber word generation failed on accept")
            active_describer.pop(chat_id, None)
            return await call.answer("Couldn't prepare a word. Try /describe again.", show_alert=True)
        await call.answer("🎭 Turn claimed!")
        me = await boot_config._bot_me()
        sent = await boot_config.bot.send_message(
            chat_id,
            _describe_card(state["word"], state["name"]),
            parse_mode="HTML",
            reply_markup=_describe_keyboard(chat_id, me.username or ""),
        )
        state["message_id"] = sent.message_id
    elif action == "see":
        if not call.from_user or call.from_user.id != state.get("describer"):
            return await call.answer("👀 Only the describer can see the word.", show_alert=True)
        await call.answer(f"👀 Current word: {state['word']}", show_alert=True)
    elif action == "change":
        if not call.from_user or call.from_user.id != state["starter"]:
            await call.answer("Only the person who started the game can change the word.", show_alert=True)
            return
        try:
            word = await _describe_generate_word()
            state["word"] = word
            await call.answer("🔄 Word changed!")
            if call.message:
                me = await boot_config._bot_me()
                await call.message.edit_text(
                    _describe_card(word, state["name"]),
                    parse_mode="HTML",
                    reply_markup=_describe_keyboard(chat_id, me.username or ""),
                )
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            await call.answer("Couldn't generate a new word. Try again.", show_alert=True)
    elif action == "quit":
        if not call.from_user or call.from_user.id not in (state["starter"], state.get("describer")):
            await call.answer("Only the game starter or the current describer can quit it.", show_alert=True)
            return
        active_describer.pop(chat_id, None)
        describe_custom_sessions.pop(call.from_user.id, None)
        await call.answer("WordDescriber ended.")
        if call.message:
            await call.message.edit_text(
                "╭━━━ 🎭 <b>ᴡᴏʀᴅᴅᴇꜱᴄʀɪʙᴇʀ</b> ━━━╮\n┊ 🚪 ɢᴀᴍᴇ ᴇɴᴅᴇᴅ\n╰━━━━━━━━━━━━━━━━━━━━━━╯",
                parse_mode="HTML",
                reply_markup=None,
            )
