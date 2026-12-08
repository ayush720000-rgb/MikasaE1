"""WordSeek: game flow, hints and commands.

Part of bot/mikasa_parts/scramble_wordseek/ (one of several parts)."""

import asyncio
import html
import logging
import secrets
import time

from aiogram import F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from bot.games import local_games
from . import scramble_game


# ── WordSeek ─────────────────────────────────────────────────
WORDSEEK_SECONDS = 10 * 60
WORDSEEK_MAX_GUESSES = 30
WORDSEEK_HINT_COST = scramble_game.SCRAMBLE_HINT_COST


def _wordseek_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💡 ʜɪɴᴛ", callback_data="wordseek_hint", style="success"),
                InlineKeyboardButton(text="⏭️ sᴋɪᴘ", callback_data="wordseek_skip", style="primary"),
            ],
        ]
    )


async def _generate_wordseek_word() -> str:
    """Pick a common five-letter answer locally; always a valid guessable word."""
    return local_games.wordseek_word(bits_storage.bits_config.ENGLISH_WORDS)


def _wordseek_feedback(answer: str, guess: str) -> str:
    # Two-pass Wordle scoring handles repeated letters without over-counting yellows.
    marks = ["🟥"] * 5
    remaining = {}
    for i, char in enumerate(answer):
        if guess[i] == char:
            marks[i] = "🟩"
        else:
            remaining[char] = remaining.get(char, 0) + 1
    for i, char in enumerate(guess):
        if marks[i] == "🟩":
            continue
        if remaining.get(char, 0):
            marks[i] = "🟨"
            remaining[char] -= 1
    # Separate tiles for a clean, readable Telegram Wordle grid.
    return " ".join(marks)


async def _wordseek_timeout(chat_id: int, game_id: str) -> None:
    try:
        await asyncio.sleep(WORDSEEK_SECONDS)
        lock = boot_config.wordseek_locks.setdefault(chat_id, asyncio.Lock())
        async with lock:
            game = boot_config.active_wordseek.get(chat_id)
            if not game or game.get("game_id") != game_id:
                return
            boot_config.active_wordseek.pop(chat_id, None)
        await boot_config.bot.send_message(
            chat_id,
            f"<blockquote>⌛ <b>{bits_storage.bits_config._small_caps('WordSeek')}</b>\n━━━━━━━━━━━━━━\n"
            f"Time's up! The word was <code>{html.escape(game['word'].upper())}</code>.\n"
            "Better luck next time~ 🔤</blockquote>",
            parse_mode="HTML",
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        logging.exception("WordSeek timeout failed in chat %s", chat_id)


@boot_config.dp.message(Command("wordseek", "new", ignore_mention=False))
async def cmd_wordseek(message: Message):
    if message.from_user is None:
        return
    chat_id = message.chat.id
    if await boot_config._gate_reply(message, "Word Seek", False):
        return
    try:
        answer = await _generate_wordseek_word()
    except Exception:
        logging.exception("WordSeek word generation failed")
        return await message.reply("WordSeek couldn't start right now. Please try again~")
    # Recheck after awaiting Groq to prevent simultaneous starts.
    if await boot_config._gate_reply(message, "Word Seek", False):
        return
    game_id = secrets.token_hex(8)
    game = {
        "game_id": game_id,
        "word": answer,
        "started_by": message.from_user.id,
        "started_at": time.time(),
        "deadline": time.time() + WORDSEEK_SECONDS,
        "hint_counts": {},
        "hint_message_id": None,
        "hint_lines": [],
        "pending_hint_confirmations": {},
        "guesses": [],
    }
    boot_config.active_wordseek[chat_id] = game
    game["timeout_task"] = boot_config._spawn(_wordseek_timeout(chat_id, game_id))
    await message.reply(
        "<blockquote>🔤 <b>WORDSEEK</b>\n━━━━━━━━━━━━━━\n"
        "Guess the hidden 5-letter English word.\n"
        f"• Up to {WORDSEEK_MAX_GUESSES} guesses\n• 10 minutes on the clock\n"
        f"• Hint: {WORDSEEK_HINT_COST} Bits (confirmation required)\n"
        "━━━━━━━━━━━━━━</blockquote>\n\n"
        "<blockquote>Send exactly one 5-letter word per message. Invalid messages are ignored.\n"
        "• 🟩 Correct spot\n• 🟨 Wrong spot\n• 🟥 Not in the word\n"
        "━━━━━━━━━━━━━━</blockquote>",
        parse_mode="HTML",
        reply_markup=_wordseek_keyboard(),
    )


@boot_config.dp.callback_query(F.data.in_({"wordseek_skip", "wordseek_stop"}))
async def cb_wordseek_end(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    chat_id = call.message.chat.id
    game = boot_config.active_wordseek.get(chat_id)
    if not game:
        return await call.answer("No active WordSeek game.", show_alert=True)
    is_stop = call.data == "wordseek_stop"
    if (
        is_stop
        and call.from_user.id != boot_config.OWNER_ID
        and call.from_user.id != game.get("started_by")
        and not await members_settings_admin.admin_rights.is_admin(chat_id, call.from_user.id)
    ):
        return await call.answer("Only the starter or an admin can stop WordSeek here.", show_alert=True)
    if not is_stop and call.from_user.id != game.get("started_by", call.from_user.id):
        return await call.answer("Only the player who started this game can give up.", show_alert=True)
    boot_config.active_wordseek.pop(chat_id, None)
    task = game.get("timeout_task")
    if task and not task.done():
        task.cancel()
    await call.answer("WordSeek stopped." if is_stop else "WordSeek skipped.")
    await call.message.edit_text(
        f"<blockquote>{'🛑 <b>WordSeek stopped</b>' if is_stop else '⏭️ <b>WordSeek ended</b>'}\n"
        f"━━━━━━━━━━━━━━━━━━\n🔑 Answer: <code>{html.escape(game['word'].upper())}</code></blockquote>",
        parse_mode="HTML",
        reply_markup=None,
    )


@boot_config.dp.message(Command("skip", ignore_mention=False))
async def cmd_skip_wordseek(message: Message):
    """/skip for WordSeek: same as its Give Up button (starter only). Emoji Guess's /skip runs first when it's active."""
    game = boot_config.active_wordseek.get(message.chat.id)
    if game is None or message.from_user is None:
        raise SkipHandler
    if message.from_user.id != game.get("started_by", message.from_user.id):
        return await message.reply("Only the player who started this game can skip.")
    boot_config.active_wordseek.pop(message.chat.id, None)
    task = game.get("timeout_task")
    if task and not task.done():
        task.cancel()
    await message.reply(
        f"<blockquote>⏭️ <b>WordSeek ended</b>\n━━━━━━━━━━━━━━━━━━\n🔑 Answer: <code>{html.escape(game['word'].upper())}</code></blockquote>",
        parse_mode="HTML",
    )


@boot_config.dp.callback_query(F.data == "wordseek_hint")
async def cb_wordseek_hint(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    game = boot_config.active_wordseek.get(call.message.chat.id)
    if not game or time.time() >= game["deadline"]:
        return await call.answer("No active WordSeek game~", show_alert=True)
    uid = int(call.from_user.id)
    if bits_storage.bits_config._safe_int(game["hint_counts"].get(uid, 0)) >= 5:
        return await call.answer("No more hints available.", show_alert=True)
    pending = game["pending_hint_confirmations"].get(uid)
    if scramble_game._hint_confirmation_valid(pending, 0, time.time()):
        return await call.answer("Confirm or cancel your pending hint request.", show_alert=True)
    game["pending_hint_confirmations"][uid] = {"round": 0, "expires_at": time.time() + 30}
    await call.answer()
    await call.bot.send_message(
        call.message.chat.id,
        f"💡 Get a WordSeek clue for {WORDSEEK_HINT_COST} Bits?",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Confirm", callback_data=f"wshc:{uid}"),
                    InlineKeyboardButton(text="❌ Cancel", callback_data=f"wshx:{uid}"),
                ]
            ]
        ),
    )


@boot_config.dp.callback_query(F.data.startswith("wshc:"))
async def cb_wordseek_hint_confirm(call: CallbackQuery):
    if call.message is None or call.from_user is None or not call.data:
        return await call.answer()
    try:
        uid = int(call.data.split(":", 1)[1])
    except ValueError:
        return await call.answer("This hint request has expired.", show_alert=True)
    if call.from_user.id != uid:
        return await call.answer("Only the requester can confirm this hint.", show_alert=True)
    chat_id = call.message.chat.id
    game = boot_config.active_wordseek.get(chat_id)
    if (
        not game
        or time.time() >= game.get("deadline", 0)
        or not scramble_game._hint_confirmation_valid(game["pending_hint_confirmations"].get(uid), 0, time.time())
    ):
        return await call.answer("This hint request has expired.", show_alert=True)
    number = bits_storage.bits_config._safe_int(game["hint_counts"].get(uid, 0)) + 1
    async with bits_storage.bits_config.bits_lock:
        if boot_config.active_wordseek.get(chat_id) is not game or time.time() >= game.get("deadline", 0):
            return await call.answer("WordSeek has ended.", show_alert=True)
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, call.from_user)
        if profile["balance"] < WORDSEEK_HINT_COST:
            game["pending_hint_confirmations"].pop(uid, None)
            return await call.answer(f"Not enough Bits. You need {WORDSEEK_HINT_COST}.", show_alert=True)
        profile["balance"] -= WORDSEEK_HINT_COST
        bits_storage.bits_io._award_xp(profile, bits_storage.bits_io._xp_for_value(WORDSEEK_HINT_COST))
        game["hint_counts"][uid] = number
        game["pending_hint_confirmations"].pop(uid, None)
        hint_line = local_games.wordseek_hint(game["word"], len(game.get("hint_lines", [])) + 1)
        game.setdefault("hint_lines", []).append(f"{number}. {html.escape(hint_line)}")
        bits_storage.bits_io._save_bits(data)
    await call.answer(f"Hint {number} added. {WORDSEEK_HINT_COST} Bits charged.")
    text = (
        "<blockquote>💡 <b>WORDSEEK HINTS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n" + "\n".join(game["hint_lines"]) + "\n━━━━━━━━━━━━━━━━━━</blockquote>"
    )
    try:
        # Every hint: the message just confirmed becomes the one board (old + new hints), and the previous board is removed.
        old_id = game.get("hint_message_id")
        await call.message.edit_text(text, parse_mode="HTML", reply_markup=None)
        game["hint_message_id"] = call.message.message_id
        if old_id and old_id != call.message.message_id:
            try:
                await call.bot.delete_message(chat_id, old_id)
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
    except Exception:
        logging.exception("Could not update WordSeek hint message")


@boot_config.dp.callback_query(F.data.startswith("wshx:"))
async def cb_wordseek_hint_cancel(call: CallbackQuery):
    if call.message is None or call.from_user is None or not call.data:
        return await call.answer()
    try:
        uid = int(call.data.split(":", 1)[1])
    except ValueError:
        return await call.answer()
    if call.from_user.id != uid:
        return await call.answer("Only the requester can cancel this hint.", show_alert=True)
    game = boot_config.active_wordseek.get(call.message.chat.id)
    if game:
        game["pending_hint_confirmations"].pop(uid, None)
    await call.answer("Hint cancelled.")
    await call.message.edit_text("Hint cancelled.")


@boot_config.dp.callback_query(F.data.startswith("wshr:"))
async def cb_wordseek_hint_reveal(call: CallbackQuery):
    if call.message is None or call.from_user is None or not call.data:
        return await call.answer()
    try:
        _, raw_uid, raw_number = call.data.split(":")
        uid, number = int(raw_uid), int(raw_number)
    except ValueError:
        return await call.answer("This hint is no longer available.", show_alert=True)
    if call.from_user.id != uid:
        return await call.answer("Only the player who paid can reveal this hint.", show_alert=True)
    game = boot_config.active_wordseek.get(call.message.chat.id)
    if not game or bits_storage.bits_config._safe_int(game["hint_counts"].get(uid, 0)) < number:
        return await call.answer("This hint is no longer available.", show_alert=True)
    word = game["word"]
    await call.answer(f"💡 Hint {number}: {scramble_game._hint_text(word, number)}", show_alert=True)
