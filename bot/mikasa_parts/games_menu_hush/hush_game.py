"""Hush word game.

Part of bot/mikasa_parts/games_menu_hush/ (one of several parts)."""

import asyncio
import html
import logging
import random
import time

from aiogram import Bot, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from bot.games import local_games
from . import games_menu


# ── Word Hush ────────────────────────────────────────────────
active_hush: dict[int, dict] = {}
hush_lock_by_chat: dict[int, asyncio.Lock] = {}
HUSH_CLUE_STEP = 30  # seconds between automatic clues
HUSH_END_GRACE = 45  # seconds left after the last clue is shown
HUSH_CLUE_COOLDOWN = 10  # minimum seconds between manual clue unlocks


async def _generate_hush_word(difficulty: str = "medium") -> tuple[str, list[str]]:
    return local_games.hush_puzzle(difficulty)


def _hush_mask(word: str, revealed: set[int]) -> str:
    return " ".join(ch.upper() if i in revealed else "＿" for i, ch in enumerate(word))


def _hush_max_hints(word: str) -> int:
    # Same rule as Emoji Guesser: never reveal the full answer.
    return max(1, len(word) - 1)


def _hush_render(game: dict) -> str:
    word, hints = game["word"], game["hints"]
    shown = min(len(hints), game["hint_index"] + 1)
    parts = [
        f"<blockquote>🤫 <b>ᴡᴏʀᴅ ʜᴜsʜ</b> · {bits_storage.bits_config._small_caps(game['difficulty'])}\n"
        "━━━━━━━━━━━━━━\n"
        f"🎯 {bits_storage.bits_config._small_caps('reward')}  <b>+{games_menu.HUSH_REWARD} Bits</b> · <b>+2 Points</b>\n"
        f"🔎 {bits_storage.bits_config._small_caps('letters')}  <code>{_hush_mask(word, set())}</code>  <i>({len(word)})</i></blockquote>"
    ]
    for i in range(shown):
        parts.append(
            f"<blockquote>💭 <b>{bits_storage.bits_config._small_caps('clue')} {i + 1}/{len(hints)}</b>\n{html.escape(hints[i])}</blockquote>"
        )
    parts.append(
        "<blockquote><i>┊ Type your guess in the chat.\n"
        f"┊ 💡 Hint privately reveals a letter ({games_menu.HUSH_HINT_COST} Bits).\n"
        "┊ 🔎 Clues unlock automatically over time.</i></blockquote>"
    )
    return "\n".join(parts)


def _hush_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💡 ʜɪɴᴛ", callback_data="hush_hint_button", style="success"),
                InlineKeyboardButton(text="🔎 Clue", callback_data=f"hush_clue:{chat_id}"),
            ],
        ]
    )


async def _hush_refresh(bot: Bot, chat_id: int, game: dict) -> None:
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=game["message_id"],
            text=_hush_render(game),
            parse_mode="HTML",
            reply_markup=_hush_keyboard(chat_id),
        )
    except Exception:
        logging.warning("Could not refresh Word Hush card", exc_info=True)


async def _hush_close_card(bot: Bot, chat_id: int, game: dict, status: str) -> None:
    """Replace the live card with a final one (no buttons). Safe to call more than once."""
    if game.get("closed"):
        return
    game["closed"] = True
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=game["message_id"],
            text=(
                f"<blockquote>🤫 <b>ᴡᴏʀᴅ ʜᴜsʜ</b> · {status}\n━━━━━━━━━━━━━━\n"
                f"🔑 {bits_storage.bits_config._small_caps('answer')}  <code>{html.escape(game['word'].upper())}</code></blockquote>"
            ),
            parse_mode="HTML",
            reply_markup=None,
        )
    except Exception:
        logging.warning("Could not close Word Hush card", exc_info=True)


async def _hush_timer(bot: Bot, chat_id: int, game: dict) -> None:
    """Unlocks clues on a schedule and ends the round, so a round can never hang forever."""
    try:
        while game["hint_index"] + 1 < len(game["hints"]):
            await asyncio.sleep(HUSH_CLUE_STEP)
            if active_hush.get(chat_id) is not game:
                return await _hush_close_card(bot, chat_id, game, "ᴇɴᴅᴇᴅ")
            if game["hint_index"] + 1 < len(game["hints"]):
                game["hint_index"] += 1
                game["last_clue_at"] = time.time()
                await _hush_refresh(bot, chat_id, game)
        await asyncio.sleep(HUSH_END_GRACE)
        if active_hush.get(chat_id) is not game:
            return await _hush_close_card(bot, chat_id, game, "ᴇɴᴅᴇᴅ")
        active_hush.pop(chat_id, None)
        await _hush_close_card(bot, chat_id, game, "⏰ ᴛɪᴍᴇ'ꜱ ᴜᴘ")
        try:
            await bot.send_message(
                chat_id,
                f"<blockquote>⏰ <b>{bits_storage.bits_config._small_caps('time is up')}</b>\n"
                f"The word was <code>{html.escape(game['word'].upper())}</code>.\n"
                "Start another round with /hush.</blockquote>",
                parse_mode="HTML",
            )
        except Exception:
            logging.warning("Could not announce Word Hush timeout", exc_info=True)
    except asyncio.CancelledError:
        raise
    except Exception:
        logging.exception("Word Hush timer crashed")


@boot_config.dp.message(Command("hush", ignore_mention=False))
async def cmd_hush(message: Message):
    if message.from_user is None:
        return
    if await boot_config._gate_reply(message, "Word Hush", False):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🟢 Easy", callback_data="hush_diff:easy", style="success"),
                InlineKeyboardButton(text="🔵 Medium", callback_data="hush_diff:medium", style="primary"),
                InlineKeyboardButton(text="🔴 Hard", callback_data="hush_diff:hard", style="danger"),
            ]
        ]
    )
    await message.reply(
        f"<blockquote>🤫 <b>ᴡᴏʀᴅ ʜᴜsʜ</b>\n━━━━━━━━━━━━━━\n"
        f"• Guess the secret word from clues\n"
        f"• Reward <b>+{games_menu.HUSH_REWARD} Bits</b> · <b>+2 Points</b>\n"
        f"• Letter hints cost <b>{games_menu.HUSH_HINT_COST} Bits</b>\n\n"
        f"{bits_storage.bits_config._small_caps('choose difficulty')} 👇</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data.startswith("hush_diff:"))
async def cb_hush_difficulty(call: CallbackQuery):
    if not call.message or not call.data:
        return await call.answer()
    difficulty = call.data.split(":", 1)[1]
    if difficulty not in {"easy", "medium", "hard"}:
        return await call.answer("Invalid difficulty.", show_alert=True)
    chat_id = call.message.chat.id
    if await boot_config._gate_alert(call, "Word Hush", False):
        return
    await call.answer("Picking your word…")
    try:
        word, hints = await _generate_hush_word(difficulty)
    except Exception as exc:
        logging.warning("Word Hush puzzle selection failed; using fallback: %s", exc)
        try:
            word = local_games.hush_fallback_word(difficulty)
        except RuntimeError:
            return await call.message.answer("Word Hush can't start: word list unavailable.")
        hints = [
            f"It has {len(word)} letters.",
            f"It starts with the letter {word[0].upper()}.",
            f"It ends with the letter {word[-1].upper()}.",
        ]
    if chat_id in active_hush:  # another tap won the race while we were picking
        return
    game = {
        "word": word,
        "hints": hints,
        "hint_index": 0,
        "user_hints": {},
        "started_by": call.from_user.id,
        "started_at": time.time(),
        "last_clue_at": time.time(),
        "pending": {},
        "difficulty": difficulty,
        "message_id": call.message.message_id,
        "closed": False,
    }
    active_hush[chat_id] = game
    try:
        await call.message.edit_text(_hush_render(game), parse_mode="HTML", reply_markup=_hush_keyboard(chat_id))
    except Exception:
        active_hush.pop(chat_id, None)
        logging.exception("Could not show Word Hush card")
        return await call.message.answer("Word Hush couldn't start. Please try /hush again.")
    game["timer"] = boot_config._spawn(_hush_timer(call.bot, chat_id, game))


@boot_config.dp.callback_query(F.data.startswith("hush_clue:"))
async def cb_hush_clue(call: CallbackQuery):
    try:
        chat_id = int(call.data.split(":", 1)[1])
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await call.answer("Round ended.", show_alert=True)
    game = active_hush.get(chat_id)
    if not game or not call.message or call.message.chat.id != chat_id:
        return await call.answer("Round ended.", show_alert=True)
    if game["hint_index"] + 1 >= len(game["hints"]):
        return await call.answer("All clues are already shown.", show_alert=True)
    wait = HUSH_CLUE_COOLDOWN - (time.time() - game.get("last_clue_at", 0))
    if wait > 0:
        return await call.answer(f"Next clue unlocks in {int(wait) + 1}s.", show_alert=False)
    game["hint_index"] += 1
    game["last_clue_at"] = time.time()
    await call.answer(f"Clue {game['hint_index'] + 1} unlocked!")
    await _hush_refresh(call.bot, chat_id, game)


def _hush_hint_blocker(game: dict, uid: int) -> str | None:
    used = len(game.setdefault("user_hints", {}).get(uid, set()))
    if used >= _hush_max_hints(game["word"]):
        return "No more hints for this word. Keep guessing!"
    if game.get("pending", {}).get(uid, 0) >= time.time():
        return "Confirm or cancel your pending hint request."
    return None


def _hush_confirm_markup(chat_id: int, uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"✅ Confirm ({games_menu.HUSH_HINT_COST} bits)",
                    callback_data=f"hush_hint_yes:{chat_id}:{uid}",
                ),
                InlineKeyboardButton(text="Cancel", callback_data=f"hush_hint_no:{chat_id}:{uid}"),
            ]
        ]
    )


def _hush_confirm_text(user) -> str:
    return f"💡 <b>{html.escape(user.full_name)}</b>, reveal one letter for {games_menu.HUSH_HINT_COST} bits?"


async def _handle_hush_hint(message: Message) -> bool:
    user = message.from_user
    game = active_hush.get(message.chat.id)
    if user is None or game is None:
        return False
    blocked = _hush_hint_blocker(game, user.id)
    if blocked:
        await message.reply(blocked)
        return True
    game.setdefault("pending", {})[user.id] = time.time() + 30
    await message.reply(
        _hush_confirm_text(user), parse_mode="HTML", reply_markup=_hush_confirm_markup(message.chat.id, user.id)
    )
    return True


@boot_config.dp.callback_query(F.data == "hush_hint_button")
async def cb_hush_hint_button(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    game = active_hush.get(call.message.chat.id)
    if not game:
        return await call.answer("No active Word Hush round.", show_alert=True)
    blocked = _hush_hint_blocker(game, call.from_user.id)
    if blocked:
        return await call.answer(blocked, show_alert=True)
    game.setdefault("pending", {})[call.from_user.id] = time.time() + 30
    await call.answer()
    await call.bot.send_message(
        call.message.chat.id,
        _hush_confirm_text(call.from_user),
        parse_mode="HTML",
        reply_markup=_hush_confirm_markup(call.message.chat.id, call.from_user.id),
    )


@boot_config.dp.callback_query(F.data.startswith("hush_hint_yes:"))
async def cb_hush_hint_confirm(call: CallbackQuery):
    try:
        _, raw_chat, raw_uid = call.data.split(":")
        chat_id, uid = int(raw_chat), int(raw_uid)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await call.answer("This request expired.", show_alert=True)
    if call.from_user.id != uid:
        return await call.answer("This request belongs to another player.", show_alert=True)
    game = active_hush.get(chat_id)
    if not game or game.get("pending", {}).get(uid, 0) < time.time():
        return await call.answer("This request expired.", show_alert=True)
    mine = game.setdefault("user_hints", {}).setdefault(uid, set())
    if len(mine) >= _hush_max_hints(game["word"]):
        game["pending"].pop(uid, None)
        return await call.answer("No more hints for this word. Keep guessing!", show_alert=True)
    lock = hush_lock_by_chat.setdefault(chat_id, asyncio.Lock())
    async with lock:
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, call.from_user)
            if profile["balance"] < games_menu.HUSH_HINT_COST:
                game["pending"].pop(uid, None)
                return await call.answer(f"You need {games_menu.HUSH_HINT_COST} Bits.", show_alert=True)
            available = [i for i in range(len(game["word"])) if i not in mine]
            if not available or active_hush.get(chat_id) is not game:
                game["pending"].pop(uid, None)
                return await call.answer("The round changed; request another hint.", show_alert=True)
            index = random.choice(available)
            profile["balance"] -= games_menu.HUSH_HINT_COST
            bits_storage.bits_io._award_xp(profile, bits_storage.bits_io._xp_for_value(games_menu.HUSH_HINT_COST))
            mine.add(index)
            game["pending"].pop(uid, None)
            bits_storage.bits_io._save_bits(data)
    # The letter itself is only ever shown privately, in a callback alert.
    try:
        await call.message.edit_text(
            f"— <b>{html.escape(call.from_user.full_name)}</b> has taken a hint 💡",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🔒 Reveal hint privately", callback_data=f"hush_hint_reveal:{chat_id}:{uid}:{index}"
                        )
                    ]
                ]
            ),
        )
    except Exception:
        logging.exception("Could not update Word Hush hint confirmation message")


@boot_config.dp.callback_query(F.data.startswith("hush_hint_reveal:"))
async def cb_hush_hint_reveal(call: CallbackQuery):
    try:
        _, raw_chat, raw_uid, raw_index = call.data.split(":")
        chat_id, uid, letter_index = int(raw_chat), int(raw_uid), int(raw_index)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await call.answer("This hint is no longer available.", show_alert=True)
    if call.from_user.id != uid:
        return await call.answer("Only the player who used this hint can reveal it.", show_alert=True)
    game = active_hush.get(chat_id)
    mine = game.get("user_hints", {}).get(uid, set()) if game else set()
    if not game or letter_index not in mine:
        return await call.answer("This hint is no longer available.", show_alert=True)
    await call.answer(
        f"💡 Hint {len(mine)}:\nLetter {letter_index + 1} is {game['word'][letter_index].upper()}\n"
        f"{_hush_mask(game['word'], mine)}",
        show_alert=True,
    )


@boot_config.dp.callback_query(F.data.startswith("hush_stop:"))
async def cb_hush_stop(call: CallbackQuery):
    try:
        chat_id = int(call.data.split(":", 1)[1])
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await call.answer("This round has ended.", show_alert=True)
    game = active_hush.get(chat_id)
    if not game or call.message is None or call.message.chat.id != chat_id:
        return await call.answer("This round has ended.", show_alert=True)
    if call.from_user.id != game.get("started_by") and not await members_settings_admin.admin_rights.is_admin(
        chat_id, call.from_user.id
    ):
        return await call.answer("Only the starter or an admin can stop this round.", show_alert=True)
    active_hush.pop(chat_id, None)
    task = game.get("timer")
    if task:
        task.cancel()
    await call.answer("Word Hush stopped.")
    await _hush_close_card(call.bot, chat_id, game, "🛑 ꜱᴛᴏᴘᴘᴇᴅ")


@boot_config.dp.callback_query(F.data.startswith("hush_hint_no:"))
async def cb_hush_hint_cancel(call: CallbackQuery):
    try:
        _, raw_chat, raw_uid = call.data.split(":")
        chat_id, uid = int(raw_chat), int(raw_uid)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await call.answer("This request expired.", show_alert=True)
    if call.from_user.id != uid:
        return await call.answer("This request belongs to another player.", show_alert=True)
    game = active_hush.get(chat_id)
    if game:
        game.setdefault("pending", {}).pop(uid, None)
    await call.answer("Cancelled.")
    try:
        await call.message.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
