"""Emoji Guess: rounds, guesses, hints and skipping.

Part of bot/games/emojiguess/ (one of several parts)."""

import html

from aiogram import Bot, F
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup, Message

from . import emoji_config
from . import emoji_menus
from . import emoji_puzzles
from . import emoji_state


async def stop_game(bot: Bot, game: emoji_config.Game, stopped_by: tuple[int, str]) -> None:
    """Stop the game early (Stop button or /stop). Shows the stopped-early line."""
    game.round_open = False
    await emoji_menus.finish_game(bot, game, stopped_by=stopped_by)


# ───────────── GUESSES ─────────────


def correct_guess(message: Message) -> bool:
    """Only matches CORRECT guesses, so wrong messages fall through
    to the rest of Mikasa's handlers untouched."""
    game = emoji_config.games.get(message.chat.id)
    message_id = int(getattr(message, "message_id", 0) or 0)
    return bool(
        game
        and game.round_open
        and message.text
        and emoji_puzzles._is_single_word_answer(message.text)
        and emoji_state.norm(message.text) == emoji_state.norm(game.current["answer"])
        and (not message_id or message_id > game.msg_id)
        and message_id not in game.processed_message_ids
    )


def wrong_guess(message: Message) -> bool:
    """Match only one-word incorrect guesses during an open Emoji Guesser round."""
    game = emoji_config.games.get(message.chat.id)
    message_id = int(getattr(message, "message_id", 0) or 0)
    return bool(
        game
        and game.round_open
        and message.text
        and emoji_puzzles._is_single_word_answer(message.text)
        and emoji_state.norm(message.text) != emoji_state.norm(game.current["answer"])
        and (not message_id or message_id > game.msg_id)
        and message_id not in game.processed_message_ids
    )


async def on_wrong_guess(message: Message):
    if message.from_user is None or getattr(message.from_user, "is_bot", False):
        return
    game = emoji_config.games.get(message.chat.id)
    if game is None or not game.round_open or not wrong_guess(message):
        return
    message_id = int(getattr(message, "message_id", 0) or 0)
    if message_id:
        game.processed_message_ids.add(message_id)
        if len(game.processed_message_ids) > 512:
            game.processed_message_ids.pop()


async def on_correct_guess(message: Message):
    if message.from_user is None:
        return
    game = emoji_config.games.get(message.chat.id)
    if (
        game is None
        or not game.round_open
        or not message.text
        or not emoji_puzzles._is_single_word_answer(message.text)
        or emoji_state.norm(message.text) != emoji_state.norm(game.current["answer"])
    ):
        return
    message_id = int(getattr(message, "message_id", 0) or 0)
    if message_id and (message_id <= game.msg_id or message_id in game.processed_message_ids):
        return
    if message_id:
        game.processed_message_ids.add(message_id)
        if len(game.processed_message_ids) > 512:
            game.processed_message_ids.pop()
    user = message.from_user
    pts = emoji_config.POINTS[game.difficulty]
    game.scores[user.id] = game.scores.get(user.id, 0) + pts
    game.wins[user.id] = game.wins.get(user.id, 0) + 1
    game.names[user.id] = user.full_name
    if await emoji_menus.close_round(message.bot, game, f"✅ {html.escape(user.full_name)} got it! (+{pts} pts)"):
        if emoji_config.record_score_callback is None:
            raise RuntimeError("Emoji Guesser score integration is not configured")
        await emoji_config.record_score_callback(user, pts)
        remaining = max(0, game.total - game.idx - 1)
        result_lines = [
            f"🎉 {emoji_puzzles._mention(user.id, user.full_name or user.first_name or 'Player')} guessed it!",
            f"📝 Word: <code>{html.escape(str(game.current['answer']).upper())}</code>",
            f"✴️ +{pts} Points + 💰 +100 Bits",
        ]
        if remaining:
            result_lines.append(f"🎯 {remaining} rounds left")
        await message.reply("\n".join(result_lines), parse_mode=emoji_config.HTML)


# ───────────── HINT BUTTON ─────────────


async def cb_hint(q: CallbackQuery):
    if not q.data or q.from_user is None:
        return await q.answer()
    try:
        _, raw_chat_id, raw_idx = q.data.split(":")
        chat_id, idx = int(raw_chat_id), int(raw_idx)
    except (ValueError, TypeError):
        return await q.answer("This round is already over.", show_alert=True)
    game = emoji_config.games.get(chat_id)
    if not game or game.idx != idx or not game.round_open:
        return await q.answer("This round is already over.", show_alert=True)

    uid = q.from_user.id
    answer = game.current["answer"]
    used = game.hints.get(uid, 0)
    if used >= emoji_puzzles.max_hints(answer):
        return await q.answer("No more hints for this word. Keep guessing!", show_alert=True)
    if game.pending_hint_confirmations.get(uid) == game.idx:
        return await q.answer("Confirm or cancel your pending hint request.", show_alert=True)

    game.pending_hint_confirmations[uid] = game.idx
    confirmation = Markup(
        inline_keyboard=[
            [
                Btn(
                    text=f"✅ Confirm ({emoji_config.HINT_COST} bits)",
                    callback_data=f"eg_hc:{chat_id}:{game.idx}:{uid}",
                ),
                Btn(
                    text="Cancel",
                    callback_data=f"eg_hx:{chat_id}:{game.idx}:{uid}",
                ),
            ]
        ]
    )
    await q.answer()
    try:
        await q.bot.send_message(
            chat_id,
            f"💡 <b>{html.escape(q.from_user.full_name)}</b>, reveal one letter for {emoji_config.HINT_COST} bits?",
            parse_mode=emoji_config.HTML,
            reply_markup=confirmation,
        )
    except Exception:
        game.pending_hint_confirmations.pop(uid, None)
        raise


async def cb_confirm_hint(q: CallbackQuery):
    if not q.data or q.from_user is None:
        return await q.answer()
    try:
        _, raw_chat_id, raw_idx, raw_owner_id = q.data.split(":")
        chat_id, idx, owner_id = (
            int(raw_chat_id),
            int(raw_idx),
            int(raw_owner_id),
        )
    except (ValueError, TypeError):
        return await q.answer("This hint request has expired.", show_alert=True)
    if q.from_user.id != owner_id:
        return await q.answer(
            "Only the player who requested this hint can confirm it.",
            show_alert=True,
        )
    game = emoji_config.games.get(chat_id)
    if game is None or game.idx != idx or not game.round_open or game.pending_hint_confirmations.get(owner_id) != idx:
        return await q.answer("This hint request has expired.", show_alert=True)

    game.pending_hint_confirmations.pop(owner_id, None)
    answer = game.current["answer"]
    hint_number = game.hints.get(owner_id, 0) + 1
    if emoji_config.deduct_bits_callback is None:
        raise RuntimeError("Emoji Guesser Bits integration is not configured")
    if not await emoji_config.deduct_bits_callback(q.from_user, emoji_config.HINT_COST):
        return await q.answer(
            f"❌ You need {emoji_config.HINT_COST} bits for a hint.",
            show_alert=True,
        )

    key = (chat_id, idx, owner_id, hint_number)
    emoji_state.pending_hint_reveals[key] = emoji_puzzles.make_hint(answer, hint_number)
    game.hints[owner_id] = hint_number
    await q.answer("Hint confirmed.")
    await q.message.edit_text(
        f"— <b>{html.escape(q.from_user.full_name)}</b> has taken a hint 💡",
        parse_mode=emoji_config.HTML,
        reply_markup=Markup(
            inline_keyboard=[
                [
                    Btn(
                        text="🔒 Reveal hint privately",
                        callback_data=f"eg_hr:{chat_id}:{idx}:{owner_id}:{hint_number}",
                    )
                ]
            ]
        ),
    )


async def cb_cancel_hint(q: CallbackQuery):
    if not q.data or q.from_user is None:
        return await q.answer()
    try:
        _, raw_chat_id, raw_idx, raw_owner_id = q.data.split(":")
        chat_id, idx, owner_id = (
            int(raw_chat_id),
            int(raw_idx),
            int(raw_owner_id),
        )
    except (ValueError, TypeError):
        return await q.answer("This hint request has expired.", show_alert=True)
    if q.from_user.id != owner_id:
        return await q.answer(
            "Only the player who requested this hint can cancel it.",
            show_alert=True,
        )
    game = emoji_config.games.get(chat_id)
    if game is None or game.idx != idx or game.pending_hint_confirmations.get(owner_id) != idx:
        return await q.answer("This hint request has expired.", show_alert=True)
    game.pending_hint_confirmations.pop(owner_id, None)
    await q.answer("Hint cancelled.")
    if q.message is not None:
        await q.message.edit_text("Hint cancelled.")


async def cb_reveal_hint(q: CallbackQuery):
    if not q.data or q.from_user is None:
        return await q.answer()
    try:
        _, chat_id, round_idx, owner_id, hint_number = q.data.split(":")
        key = (int(chat_id), int(round_idx), int(owner_id), int(hint_number))
    except (ValueError, TypeError):
        return await q.answer("This hint is no longer available.", show_alert=True)

    if q.from_user.id != key[2]:
        return await q.answer(
            "Only the player who used this hint can reveal it.",
            show_alert=True,
        )
    game = emoji_config.games.get(key[0])
    if game is None or game.idx != key[1] or not game.round_open:
        return await q.answer("This hint is no longer available.", show_alert=True)
    hint = emoji_state.pending_hint_reveals.get(key)
    if hint is None:
        return await q.answer("This hint is no longer available.", show_alert=True)
    await q.answer(f"💡 Hint {key[3]}:\n{hint}", show_alert=True)


# ───────────── SKIP ─────────────


async def do_skip(bot: Bot, game: emoji_config.Game):
    if await emoji_menus.close_round(bot, game, "⏭ Round skipped."):
        game.skipped += 1


async def cb_skip(q: CallbackQuery):
    if not q.data:
        return await q.answer()
    _, chat_id, idx = q.data.split(":")
    game = emoji_config.games.get(int(chat_id))
    if not game or game.idx != int(idx) or not game.round_open:
        return await q.answer("This round is already over.", show_alert=True)
    if not await emoji_puzzles.can_control(q.bot, game, q.from_user.id):
        return await q.answer("Only the game starter or admins can skip.", show_alert=True)
    await q.answer()
    await do_skip(q.bot, game)


async def cmd_skip(message: Message):
    if message.from_user is None:
        raise SkipHandler
    game = emoji_config.games.get(message.chat.id)
    if not game or not game.round_open:
        raise SkipHandler  # shared /skip: let the other games claim it

    if not await emoji_puzzles.can_control(message.bot, game, message.from_user.id):
        return await message.reply("Only the game starter or admins can skip.")
    await do_skip(message.bot, game)


# ───────────── END ─────────────


async def cmd_end(message: Message):
    if message.from_user is None:
        raise SkipHandler
    game = emoji_config.games.get(message.chat.id)
    if not game:
        raise SkipHandler  # shared /end: let the other games claim it
    if not await emoji_puzzles.can_control(message.bot, game, message.from_user.id):
        return await message.reply("Only the game starter or admins can end it.")
    game.round_open = False
    await emoji_menus.finish_game(message.bot, game)


def register_handlers(dispatcher) -> None:
    """Register before Mikasa's catch-all message handler."""
    dispatcher.message.register(emoji_menus.cmd_emojiguess, Command("emojiguess", ignore_mention=False))
    dispatcher.callback_query.register(emoji_menus.cb_start_from_menu, F.data == "emoji_guess_start")
    dispatcher.callback_query.register(emoji_menus.cb_difficulty, F.data.startswith("eg_d:"))
    dispatcher.callback_query.register(emoji_menus.cb_category, F.data.startswith("eg_c:"))
    dispatcher.callback_query.register(emoji_menus.cb_rounds, F.data.startswith("eg_r:"))
    dispatcher.callback_query.register(emoji_menus.cb_custom_rounds, F.data.startswith("eg_rc:"))
    dispatcher.message.register(emoji_menus.handle_custom_rounds, F.text)
    dispatcher.message.register(on_correct_guess, F.text, correct_guess)
    dispatcher.message.register(on_wrong_guess, F.text, wrong_guess)
    dispatcher.callback_query.register(cb_hint, F.data.startswith("eg_h:"))
    dispatcher.callback_query.register(cb_confirm_hint, F.data.startswith("eg_hc:"))
    dispatcher.callback_query.register(cb_cancel_hint, F.data.startswith("eg_hx:"))
    dispatcher.callback_query.register(cb_reveal_hint, F.data.startswith("eg_hr:"))
    dispatcher.callback_query.register(cb_skip, F.data.startswith("eg_s:"))
    dispatcher.message.register(cmd_skip, Command("skip", ignore_mention=False))
    dispatcher.message.register(cmd_end, Command("end", ignore_mention=False))


async def handle_hint_command(message) -> bool:
    """
    Called by the universal /hint handler in mikasa_bot.py when Emoji Guess is active.
    Returns True if an Emoji Guess game was found and handled (even if hint was denied).
    Follows the same confirmation flow as the in-game hint button.
    """
    import html as _html
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

    user = message.from_user
    chat_id = message.chat.id
    game = emoji_config.games.get(chat_id)
    if game is None or user is None:
        return False
    if not game.round_open:
        await message.reply("No active Emoji Guess round right now.")
        return True
    uid = user.id
    answer = game.current["answer"]
    used = game.hints.get(uid, 0)
    if used >= emoji_puzzles.max_hints(answer):
        await message.reply("No more hints for this word. Keep guessing!")
        return True
    if game.pending_hint_confirmations.get(uid) == game.idx:
        await message.reply("Confirm or cancel your pending hint request.")
        return True
    game.pending_hint_confirmations[uid] = game.idx
    confirmation = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"✅ Confirm ({emoji_config.HINT_COST} bits)",
                    callback_data=f"eg_hc:{chat_id}:{game.idx}:{uid}",
                ),
                InlineKeyboardButton(
                    text="Cancel",
                    callback_data=f"eg_hx:{chat_id}:{game.idx}:{uid}",
                ),
            ]
        ]
    )
    try:
        await message.reply(
            f"💡 <b>{_html.escape(user.full_name)}</b>, reveal one letter for {emoji_config.HINT_COST} bits?",
            parse_mode="HTML",
            reply_markup=confirmation,
        )
    except Exception:
        game.pending_hint_confirmations.pop(uid, None)
        raise
    return True
