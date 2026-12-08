"""Scramble game commands.

Part of bot/mikasa_parts/games_menu_hush/ (one of several parts)."""

import asyncio
import logging
import random
import secrets
import time

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import bits_storage
from .. import keyboards_assets_start
from .. import scramble_wordseek
from bot.games import local_games
from . import games_menu


@boot_config.dp.message(Command("scramble", ignore_mention=False))
async def cmd_scramble(message: Message):
    if message.from_user is None:
        return
    if await boot_config._gate_reply(message, "Word Scramble", True):
        return
    sent = await message.reply(
        games_menu._scramble_menu_text(),
        parse_mode="HTML",
        reply_markup=keyboards_assets_start.keyboards._strip_home_back(games_menu._scramble_menu_keyboard("back_home")),
    )
    boot_config.register_command_menu(
        message,
        sent,
        "scramble_menu",
        parent="home",
        root_parent="home",
        cmd_origin="scramble",
    )


@boot_config.dp.callback_query(F.data == "ws_menu")
async def cb_ws_menu(call: CallbackQuery):
    if await boot_config._gate_alert(call, "Word Scramble", True):
        return
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        games_menu._scramble_menu_text(),
        games_menu._scramble_menu_keyboard(boot_config.navigation_back_callback(call, "games_guide")),
    )
    await call.answer()


# ── Difficulty chosen → pick rounds ─────────────────────────


@boot_config.dp.callback_query(F.data.startswith("ws_diff_"))
async def cb_ws_diff(call: CallbackQuery):
    if await boot_config._gate_alert(call, "Word Scramble", True):
        return
    diff = call.data.split("_")[2]
    diff_emoji = {"easy": "🌟", "medium": "🔥", "hard": "💀"}[diff]
    text = (
        f"<blockquote>🔤 <b>ᴡᴏʀᴅ ꜱᴄʀᴀᴍʙʟᴇ</b> {diff_emoji} <b>{diff.title()}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Choose how many rounds you want to play:</blockquote>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="10", callback_data=f"ws_rounds_{diff}_10", style="primary"),
                InlineKeyboardButton(text="20", callback_data=f"ws_rounds_{diff}_20", style="primary"),
                InlineKeyboardButton(text="30", callback_data=f"ws_rounds_{diff}_30", style="primary"),
            ],
            [
                InlineKeyboardButton(text="50", callback_data=f"ws_rounds_{diff}_50", style="primary"),
                InlineKeyboardButton(text="100", callback_data=f"ws_rounds_{diff}_100", style="primary"),
            ],
            [InlineKeyboardButton(text="Custom", callback_data=f"ws_custom_{diff}", style="success")],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="ws_menu", style="primary")],
        ]
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, kb)
    await call.answer()


# Custom round selection is kept separate from bets and scoped to the chat/starter.
pending_custom_rounds: dict[int, dict] = {}


@boot_config.dp.callback_query(F.data.startswith("ws_custom_"))
async def cb_ws_custom(call: CallbackQuery):
    if not call.message:
        return await call.answer()
    diff = call.data.rsplit("_", 1)[-1]
    if diff not in {"easy", "medium", "hard"}:
        return await call.answer("Invalid difficulty.", show_alert=True)
    chat_id = call.message.chat.id
    if await boot_config._gate_alert(call, "Word Scramble", True):
        return
    pending_custom_rounds[chat_id] = {"starter": call.from_user.id, "difficulty": diff, "expires": time.time() + 120}
    await call.answer()
    await call.message.answer("Reply with a whole number for the number of rounds you want.")


# ── Groq word generator (called once at game start) ──────────


async def _groq_generate_words(diff: str, count: int) -> list[tuple]:
    """Local Scramble words (name kept for callers); no AI call is made."""
    return local_games.scramble_words(
        diff, count, scramble_wordseek.scramble_words.SCRAMBLE_WORDS, bits_storage.bits_config.ENGLISH_WORDS
    )


# ── Rounds chosen → start game ───────────────────────────────


async def _start_scramble_with_rounds(chat_id: int, diff: str, total: int, source_message: Message):
    if not 1 <= total <= 500:
        return await source_message.reply("Choose between 1 and 500 rounds.")
    if await boot_config._gate_reply(source_message, "Word Scramble", True):
        return
    diff_emoji = {"easy": "🌟", "medium": "🔥", "hard": "💀"}[diff]
    gen_msg = await boot_config.bot.send_message(
        chat_id,
        f"🔤 <b>Word Scramble</b> {diff_emoji}\nDifficulty: <b>{diff.title()}</b>  |  Rounds: <b>{total}</b>\n\n<i>✨ Generating fresh words with AI~ please wait...</i>",
        parse_mode="HTML",
    )
    pool = await _groq_generate_words(diff, total)
    if not pool:
        try:
            await gen_msg.edit_text("Word Scramble can't start: no words are available right now.", parse_mode="HTML")
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return
    reduced_note = ""
    if len(pool) < total:  # never repeat a word inside one game: play the unique words we have
        reduced_note = (
            f"\n<i>Only {len(pool)} unique words are available for {diff}, so this game has {len(pool)} rounds.</i>"
        )
        total = len(pool)
    random.shuffle(pool)
    words = pool[:total]
    blocked = boot_config._game_gate(chat_id, "Word Scramble", True)
    if blocked is not None:  # another game started while words were being prepared
        try:
            return await gen_msg.edit_text(blocked[0], parse_mode="HTML")
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            return
    boot_config.active_scramble[chat_id] = {
        "session_id": secrets.token_hex(8),
        "words": words,
        "current": 0,
        "total": total,
        "difficulty": diff,
        "players": {},
        "start_time": time.time(),
        "q_msg_id": None,
        "hint_counts": {},
        "pending_hint_confirmations": {},
        "scrambled_shown": "",
        "processed_message_ids": [],
        "accepting_answers": False,
    }
    try:
        await gen_msg.edit_text(
            f"🔤 <b>Word Scramble started!</b> {diff_emoji}\nDifficulty: <b>{diff.title()}</b>  |  Rounds: <b>{total}</b>{reduced_note}\n\n<i>⚠️ Mikasa will only send game messages during the game.\nShe'll be back to normal when it ends! 💕</i>",
            parse_mode="HTML",
        )
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    await asyncio.sleep(1)
    await scramble_wordseek.scramble_game._send_scramble_q(chat_id)


@boot_config.dp.callback_query(F.data.startswith("ws_rounds_"))
async def cb_ws_rounds(call: CallbackQuery):
    if not call.message or not call.data:
        return await call.answer()
    parts = call.data.split("_")
    try:
        diff, total = parts[2], int(parts[3])
    except (IndexError, ValueError):
        return await call.answer("Invalid round count.", show_alert=True)
    if diff not in {"easy", "medium", "hard"}:
        return await call.answer("Invalid difficulty.", show_alert=True)
    await call.answer()
    try:
        await call.message.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    await _start_scramble_with_rounds(call.message.chat.id, diff, total, call.message)
