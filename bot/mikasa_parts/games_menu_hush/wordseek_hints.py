"""WordSeek hints, reveal, skip and stop.

Part of bot/mikasa_parts/games_menu_hush/ (one of several parts)."""

import asyncio
import html
import logging
import time

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from .. import scramble_wordseek
from bot.games import emojiguess
from . import hush_game


# ── Hint button ──────────────────────────────────────────────


@boot_config.dp.callback_query(F.data == "ws_hint")
async def cb_ws_hint(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    chat_id = call.message.chat.id
    game = boot_config.active_scramble.get(chat_id)
    if not game:
        return await call.answer("No game is running right now~ 😅", show_alert=True)

    user_id = int(call.from_user.id)
    round_index = int(game["current"])
    word = game["words"][round_index][0]
    hint_counts = game.setdefault("hint_counts", {})
    revealed = bits_storage.bits_config._safe_int(hint_counts.get(user_id, 0))
    if revealed >= len(word):
        return await call.answer(
            "No more hints left~ just guess the word! 😤",
            show_alert=True,
        )

    pending_confirmations = game.setdefault("pending_hint_confirmations", {})
    pending = pending_confirmations.get(user_id)
    now = time.time()
    if scramble_wordseek.scramble_game._hint_confirmation_valid(pending, round_index, now):
        return await call.answer(
            "Confirm or cancel your pending hint request.",
            show_alert=True,
        )

    pending_confirmations[user_id] = {
        "round": round_index,
        "expires_at": now + 30,
    }
    confirmation = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Confirm",
                    callback_data=f"ws_hc:{round_index}:{user_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Cancel",
                    callback_data=f"ws_hx:{round_index}:{user_id}",
                ),
            ]
        ]
    )
    await call.answer()
    try:
        await call.bot.send_message(
            chat_id,
            f"💡 {html.escape(call.from_user.full_name)}, reveal one letter "
            f"for {scramble_wordseek.scramble_game.SCRAMBLE_HINT_COST} Bits?",
            parse_mode="HTML",
            reply_markup=confirmation,
        )
    except Exception:
        pending_confirmations.pop(user_id, None)
        raise


@boot_config.dp.message(Command("hint", ignore_mention=False))
async def cmd_ws_hint(message: Message):
    if await hush_game._handle_hush_hint(message):
        return
    # Route to Emoji Guess hint if that game is active
    if emojiguess.emoji_config.is_busy(message.chat.id):
        if await emojiguess.emoji_rounds.handle_hint_command(message):
            return
    user = message.from_user
    chat_id = message.chat.id
    game = boot_config.active_scramble.get(chat_id)
    if user is not None and not game:
        wordseek = boot_config.active_wordseek.get(chat_id)
        if wordseek is not None:
            uid = int(user.id)
            if bits_storage.bits_config._safe_int(wordseek.setdefault("hint_counts", {}).get(uid, 0)) >= 5:
                return await message.reply("No more hints available.")
            pending = wordseek.setdefault("pending_hint_confirmations", {}).get(uid)
            if scramble_wordseek.scramble_game._hint_confirmation_valid(pending, 0, time.time()):
                return await message.reply("Confirm or cancel your pending hint request.")
            wordseek["pending_hint_confirmations"][uid] = {"round": 0, "expires_at": time.time() + 30}
            return await message.reply(
                f"💡 Get a WordSeek clue for {scramble_wordseek.wordseek_game.WORDSEEK_HINT_COST} Bits?",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(text="✅ Confirm", callback_data=f"wshc:{uid}"),
                            InlineKeyboardButton(text="❌ Cancel", callback_data=f"wshx:{uid}"),
                        ]
                    ]
                ),
            )
    if user is None or not game:
        if user is not None:
            await message.reply(
                "No active game with hints right now. Use /hint during Word Scramble, Word Hush, WordSeek, or Emoji Guess."
            )
        return
    user_id = int(user.id)
    round_index = int(game["current"])
    if not 0 <= round_index < game["total"]:
        return
    word = game["words"][round_index][0]
    if bits_storage.bits_config._safe_int(game.setdefault("hint_counts", {}).get(user_id, 0)) >= len(word):
        return await message.reply("No more hints left~ just guess the word! 😤")
    pending_confirmations = game.setdefault("pending_hint_confirmations", {})
    now = time.time()
    if scramble_wordseek.scramble_game._hint_confirmation_valid(pending_confirmations.get(user_id), round_index, now):
        return await message.reply("Confirm or cancel your pending hint request.")
    pending_confirmations[user_id] = {"round": round_index, "expires_at": now + 30}
    await message.reply(
        f"💡 {html.escape(user.full_name)}, reveal one letter "
        f"for {scramble_wordseek.scramble_game.SCRAMBLE_HINT_COST} Bits?",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Confirm", callback_data=f"ws_hc:{round_index}:{user_id}"),
                    InlineKeyboardButton(text="❌ Cancel", callback_data=f"ws_hx:{round_index}:{user_id}"),
                ]
            ]
        ),
    )


@boot_config.dp.callback_query(F.data.startswith("ws_hc:"))
async def cb_ws_hint_confirm(call: CallbackQuery):
    if call.message is None or call.from_user is None or not call.data:
        return await call.answer()
    try:
        _, raw_round_index, raw_user_id = call.data.split(":")
        round_index, user_id = int(raw_round_index), int(raw_user_id)
    except (ValueError, TypeError):
        return await call.answer("This hint request has expired.", show_alert=True)
    if call.from_user.id != user_id:
        return await call.answer(
            "Only the player who requested this hint can confirm it.",
            show_alert=True,
        )

    chat_id = call.message.chat.id
    game = boot_config.active_scramble.get(chat_id)
    if game is None or int(game.get("current", -1)) != round_index:
        return await call.answer("This hint request has expired.", show_alert=True)
    pending_confirmations = game.setdefault("pending_hint_confirmations", {})
    if not scramble_wordseek.scramble_game._hint_confirmation_valid(
        pending_confirmations.get(user_id), round_index, time.time()
    ):
        pending_confirmations.pop(user_id, None)
        return await call.answer("This hint request has expired.", show_alert=True)

    result = None
    hint_number = 0
    async with bits_storage.bits_config.bits_lock:
        if boot_config.active_scramble.get(chat_id) is not game or int(game.get("current", -1)) != round_index:
            pending_confirmations.pop(user_id, None)
            result = "The round changed. Request a fresh hint."
        elif not scramble_wordseek.scramble_game._hint_confirmation_valid(
            pending_confirmations.get(user_id), round_index, time.time()
        ):
            pending_confirmations.pop(user_id, None)
            result = "This hint request has expired."
        else:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, call.from_user)
            word = game["words"][round_index][0]
            revealed = bits_storage.bits_config._safe_int(game.setdefault("hint_counts", {}).get(user_id, 0))
            if revealed >= len(word):
                pending_confirmations.pop(user_id, None)
                result = "No more hints left~ just guess the word! 😤"
            elif profile["balance"] < scramble_wordseek.scramble_game.SCRAMBLE_HINT_COST:
                pending_confirmations.pop(user_id, None)
                bits_storage.bits_io._save_bits(data)
                result = (
                    f"Not enough Bits. You need {scramble_wordseek.scramble_game.SCRAMBLE_HINT_COST}; "
                    f"your balance is {profile['balance']} Bits."
                )
            else:
                profile["balance"] -= scramble_wordseek.scramble_game.SCRAMBLE_HINT_COST
                hint_number = revealed + 1
                game["hint_counts"][user_id] = hint_number
                pending_confirmations.pop(user_id, None)
                bits_storage.bits_io._save_bits(data)

    if result is not None:
        return await call.answer(result, show_alert=True)

    await call.answer("Hint confirmed.")
    await call.message.edit_text(
        f"— <b>{html.escape(call.from_user.full_name)}</b> has taken a hint 💡",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔒 Reveal hint privately",
                        callback_data=f"ws_hr:{round_index}:{user_id}:{hint_number}",
                    )
                ]
            ]
        ),
    )


@boot_config.dp.callback_query(F.data.startswith("ws_hx:"))
async def cb_ws_hint_cancel(call: CallbackQuery):
    if call.message is None or call.from_user is None or not call.data:
        return await call.answer()
    try:
        _, raw_round_index, raw_user_id = call.data.split(":")
        round_index, user_id = int(raw_round_index), int(raw_user_id)
    except (ValueError, TypeError):
        return await call.answer("This hint request has expired.", show_alert=True)
    if call.from_user.id != user_id:
        return await call.answer(
            "Only the player who requested this hint can cancel it.",
            show_alert=True,
        )
    game = boot_config.active_scramble.get(call.message.chat.id)
    if game is None or int(game.get("current", -1)) != round_index:
        return await call.answer("This hint request has expired.", show_alert=True)
    game.setdefault("pending_hint_confirmations", {}).pop(user_id, None)
    await call.answer("Hint cancelled.")
    await call.message.edit_text("Hint cancelled.")


@boot_config.dp.callback_query(F.data.startswith("ws_hr:"))
async def cb_ws_hint_reveal(call: CallbackQuery):
    if call.message is None or call.from_user is None or not call.data:
        return await call.answer()
    try:
        _, raw_round_index, raw_user_id, raw_hint_number = call.data.split(":")
        round_index, user_id, hint_number = (
            int(raw_round_index),
            int(raw_user_id),
            int(raw_hint_number),
        )
    except (ValueError, TypeError):
        return await call.answer("This hint is no longer available.", show_alert=True)
    if call.from_user.id != user_id:
        return await call.answer(
            "Only the player who paid for this hint can reveal it.",
            show_alert=True,
        )
    game = boot_config.active_scramble.get(call.message.chat.id)
    if game is None or int(game.get("current", -1)) != round_index:
        return await call.answer("This hint is no longer available.", show_alert=True)
    if bits_storage.bits_config._safe_int(game.setdefault("hint_counts", {}).get(user_id, 0)) < hint_number:
        return await call.answer("This hint is no longer available.", show_alert=True)
    word = game["words"][round_index][0]
    hint_text = f"💡 Word Scramble hint {hint_number}: {scramble_wordseek.scramble_game._hint_text(word, hint_number)}"
    # Telegram callback alert is visible only to the player who pressed the button;
    # never send a separate DM or publish the revealed letters in the group.
    await call.answer(hint_text, show_alert=True)


# ── Skip button ──────────────────────────────────────────────


@boot_config.dp.callback_query(F.data == "ws_skip")
async def cb_ws_skip(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    chat_id = call.message.chat.id
    await call.answer()
    answer_lock = boot_config.scramble_answer_locks.setdefault(chat_id, asyncio.Lock())
    async with answer_lock:
        game = boot_config.active_scramble.get(chat_id)
        if not game:
            return
        question_id = bits_storage.bits_config._safe_int(game.get("q_msg_id", 0))
        if question_id and call.message.message_id != question_id:
            return
        round_index = bits_storage.bits_config._safe_int(game.get("current", -1), -1)
        if not 0 <= round_index < game["total"]:
            return
        uid = call.from_user.id
        name = call.from_user.full_name
        game["players"].setdefault(uid, {"name": name, "correct": 0, "skipped": 0})
        game["players"][uid]["skipped"] += 1
        game["players"][uid]["name"] = name
        word = game["words"][round_index][0]
        session_id = game.get("session_id")
        game["accepting_answers"] = False
        game["current"] = round_index + 1

        try:
            await call.message.delete()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
        if boot_config.active_scramble.get(chat_id) is not game or game.get("session_id") != session_id:
            return
        if game["current"] >= game["total"]:
            await boot_config.bot.send_message(
                chat_id,
                f"⏭️ Skipped! Word tha: <code>{html.escape(word.upper())}</code>",
                parse_mode="HTML",
            )
            await scramble_wordseek.scramble_game._end_scramble(chat_id)
        else:
            await boot_config.bot.send_message(
                chat_id,
                f"⏭️ Skipped! Word tha: <code>{html.escape(word.upper())}</code>\nNext round aa raha hai~",
                parse_mode="HTML",
            )
            await asyncio.sleep(0.8)
            if (
                boot_config.active_scramble.get(chat_id) is game
                and game.get("session_id") == session_id
                and game.get("current") == round_index + 1
            ):
                await scramble_wordseek.scramble_game._send_scramble_q(chat_id)


# ── Stop game button (admin or owner) ───────────────────────


@boot_config.dp.callback_query(F.data == "ws_stop")
async def cb_ws_stop(call: CallbackQuery):
    chat_id = call.message.chat.id
    game = boot_config.active_scramble.get(chat_id)
    if not game:
        await call.answer("No game is running right now~ 😅", show_alert=True)
        return

    uid = call.from_user.id
    if not (await members_settings_admin.admin_rights.is_admin(chat_id, uid) or uid == boot_config.OWNER_ID):
        await call.answer("Only admins can stop the game~ 😤", show_alert=True)
        return

    try:
        await call.message.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    await call.answer("Game stopped~ 🛑")
    await scramble_wordseek.scramble_game._end_scramble(
        chat_id, stopped=True, stopped_by=(uid, call.from_user.full_name)
    )


@boot_config.dp.callback_query(F.data.startswith("eg_stop:"))
async def cb_eg_stop(call: CallbackQuery):
    """Emoji Guess Stop button: the game starter, admins, or the owner."""
    try:
        chat_id = int(call.data.split(":", 1)[1])
    except (ValueError, IndexError):
        return await call.answer()
    game = emojiguess.emoji_config.games.get(chat_id)
    if game is None:
        await call.answer("No game is running right now~ 😅", show_alert=True)
        return

    uid = call.from_user.id
    is_starter = uid == game.starter_id
    if not (
        is_starter or await members_settings_admin.admin_rights.is_admin(chat_id, uid) or uid == boot_config.OWNER_ID
    ):
        await call.answer("Only the game starter or admins can stop the game~ 😤", show_alert=True)
        return

    try:
        await call.message.delete()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    await call.answer("Game stopped~ 🛑")
    await emojiguess.emoji_rounds.stop_game(call.bot, game, (uid, call.from_user.full_name))


# (WordSeek answers are checked in chat_and_spam.chat_handler)
