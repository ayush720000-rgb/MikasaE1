"""Emoji Guess: commands and setup menus.

Part of bot/games/emojiguess/ (one of several parts)."""

import asyncio
import html
import logging
import random
import re
import time

from aiogram import Bot
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup, Message

from . import emoji_config
from . import emoji_puzzles
from . import emoji_state


# NOTE: legacy AI helper, no longer called by the game flow (kept for compatibility).
# ───────────── SETUP FLOW: /emojiguess ─────────────


async def cmd_emojiguess(message: Message):
    if message.from_user is None:
        return
    reason = emoji_config._block_reason(message.chat.id)
    if reason:
        return await message.reply(reason[0], parse_mode=emoji_config.HTML)
    unavailable = emoji_config._setup_message(message.chat.id)
    if unavailable:
        return await message.reply(unavailable)
    uid = message.from_user.id
    await message.answer(
        "<blockquote>🎭 <b>ᴇᴍᴏᴊɪ ɢᴜᴇꜱꜱᴇʀ</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Decode the emoji clues and guess the hidden word.\n\n"
        "🟢 <b>Easy</b> — simpler clues\n"
        "🔵 <b>Medium</b> — trickier clues\n"
        "🔴 <b>Hard</b> — challenging clues\n\n"
        "Choose a difficulty:</blockquote>",
        parse_mode=emoji_config.HTML,
        reply_markup=emoji_config._difficulty_keyboard(uid),
    )


async def cb_start_from_menu(q: CallbackQuery):
    if q.message is None or q.from_user is None:
        return await q.answer()
    unavailable = emoji_config._setup_message(q.message.chat.id)
    if unavailable:
        return await q.answer(unavailable, show_alert=True)
    await q.answer()
    await q.message.edit_text(
        "<blockquote>🎭 <b>ᴇᴍᴏᴊɪ ɢᴜᴇꜱꜱᴇʀ</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Decode the emoji clues and guess the hidden word.\n\n"
        "🟢 <b>Easy</b> — simpler clues\n"
        "🔵 <b>Medium</b> — trickier clues\n"
        "🔴 <b>Hard</b> — challenging clues\n\n"
        "Choose a difficulty:</blockquote>",
        parse_mode=emoji_config.HTML,
        reply_markup=emoji_config._difficulty_keyboard(q.from_user.id, include_back=True),
    )


async def cb_difficulty(q: CallbackQuery):
    if q.message is None or q.from_user is None or not q.data:
        return await q.answer()
    try:
        _, uid, diff = q.data.split(":")
    except ValueError:
        return await q.answer("Invalid game setup.", show_alert=True)
    if q.from_user.id != int(uid):
        return await q.answer("Only the person who started this can choose.", show_alert=True)
    if diff not in emoji_config.POINTS:
        return await q.answer("Invalid difficulty.", show_alert=True)
    await q.answer()
    await q.message.edit_text(
        f"<blockquote>🎭 <b>ᴇᴍᴏᴊɪ ɢᴜᴇꜱꜱᴇʀ</b> · <b>{diff.title()}</b>\n"
        "━━━━━━━━━━━━━━━━━━\nChoose a category:</blockquote>",
        parse_mode=emoji_config.HTML,
        reply_markup=emoji_config._category_keyboard(int(uid), diff),
    )


async def cb_category(q: CallbackQuery):
    if q.message is None or q.from_user is None or not q.data:
        return await q.answer()
    try:
        _, uid, difficulty, category = q.data.split(":")
    except ValueError:
        return await q.answer("Invalid game setup.", show_alert=True)
    if q.from_user.id != int(uid):
        return await q.answer("Only the person who started this can choose.", show_alert=True)
    if difficulty not in emoji_config.POINTS or category not in {*emoji_config.CATEGORY_LABELS, "random"}:
        return await q.answer("Invalid category.", show_alert=True)

    selected_category = random.choice(emoji_config.RANDOM_CATEGORIES) if category == "random" else category
    category_label = emoji_config.CATEGORY_LABELS[selected_category]
    await q.answer()
    await q.message.edit_text(
        f"Difficulty: <b>{difficulty.title()}</b>\n"
        f"Category: <b>{html.escape(category_label)}</b>\n"
        "Choose number of rounds:",
        parse_mode=emoji_config.HTML,
        reply_markup=emoji_config._rounds_keyboard(int(uid), difficulty, selected_category),
    )


def _clean_custom_category(value: str) -> str | None:
    category = " ".join(value.split()).strip()
    if (
        not category
        or len(category) > 40
        or len(category.split()) > 4
        or not any(char.isalpha() for char in category)
        or re.fullmatch(r"[\w][\w\s&'’.-]{0,39}", category, re.UNICODE) is None
    ):
        return None
    return category


async def handle_custom_category(message: Message) -> bool:
    if message.from_user is None or message.text is None:
        return False
    if message.text.lstrip().startswith("/"):
        return False
    setup_key = (message.chat.id, message.from_user.id)
    state = emoji_state.pending_custom_categories.get(setup_key)
    if not isinstance(state, dict):
        return False
    if float(state.get("expires_at", 0)) < time.time():
        emoji_state.pending_custom_categories.pop(setup_key, None)
        return False
    if int(state.get("user_id", 0)) != message.from_user.id:
        return False

    category = _clean_custom_category(message.text)
    if category is None:
        await message.reply(
            "Please send a short category (up to 4 words), like <i>Cars</i>.",
            parse_mode=emoji_config.HTML,
        )
        return True

    state["category"] = category
    state["expires_at"] = time.time() + emoji_config.CUSTOM_CATEGORY_TTL
    difficulty = str(state["difficulty"])
    await message.reply(
        f"Category: <b>{html.escape(category)}</b>\nChoose number of rounds:",
        parse_mode=emoji_config.HTML,
        reply_markup=emoji_config._rounds_keyboard(message.from_user.id, difficulty, "custom"),
    )
    return True


async def cb_custom_rounds(q: CallbackQuery):
    if q.message is None or q.from_user is None or not q.data:
        return await q.answer()
    try:
        _, uid, diff, category_code = q.data.split(":")
    except ValueError:
        return await q.answer("Invalid game setup.", show_alert=True)
    if q.from_user.id != int(uid):
        return await q.answer("Only the person who started this can choose.", show_alert=True)
    if diff not in emoji_config.POINTS:
        return await q.answer("Invalid difficulty.", show_alert=True)
    chat_id = q.message.chat.id
    if category_code == "custom":
        setup = emoji_state.pending_custom_categories.get((chat_id, int(uid)))
        if not isinstance(setup, dict) or not setup.get("category") or setup.get("difficulty") != diff:
            return await q.answer("Choose a category first.", show_alert=True)
        category = str(setup["category"])
    elif category_code in emoji_config.CATEGORY_LABELS:
        category = emoji_config.CATEGORY_LABELS[category_code]
    else:
        return await q.answer("Invalid category.", show_alert=True)
    emoji_state.pending_custom_rounds[(chat_id, int(uid))] = {
        "user_id": int(uid),
        "difficulty": diff,
        "category": category,
        "expires_at": time.time() + emoji_config.CUSTOM_CATEGORY_TTL,
    }
    await q.answer()
    await q.message.edit_text(
        "<blockquote>🎭 <b>ᴇᴍᴏᴊɪ ɢᴜᴇꜱꜱᴇʀ</b>\n━━━━━━━━━━━━━━━━━━\nSend a whole number of rounds (1–500).</blockquote>",
        parse_mode=emoji_config.HTML,
        reply_markup=None,
    )


async def handle_custom_rounds(message: Message) -> bool:
    if message.from_user is None or not message.text or message.text.lstrip().startswith("/"):
        raise SkipHandler
    key = (message.chat.id, message.from_user.id)
    state = emoji_state.pending_custom_rounds.get(key)
    if not isinstance(state, dict):
        raise SkipHandler
    if float(state.get("expires_at", 0)) < time.time():
        emoji_state.pending_custom_rounds.pop(key, None)
        raise SkipHandler
    try:
        rounds = int(message.text.strip())
    except ValueError:
        await message.reply("Send a whole number between 1 and 500.")
        return True
    if not 1 <= rounds <= 500:
        await message.reply("Choose between 1 and 500 rounds.")
        return True
    emoji_state.pending_custom_rounds.pop(key, None)
    chat_id = message.chat.id
    diff, category = str(state["difficulty"]), str(state["category"])
    if (
        chat_id in emoji_config.games
        or chat_id in emoji_config.generating
        or emoji_config._chat_has_other_game(chat_id)
    ):
        reason = emoji_config._block_reason(chat_id)
        await message.reply(
            reason[0] if reason else "Another game is already running here. Finish it before starting Emoji Guesser.",
            parse_mode=emoji_config.HTML,
        )
        return True
    emoji_config.generating.add(chat_id)
    status = await message.reply("🧠 Generating emoji puzzles...")
    try:
        puzzles = await emoji_puzzles.generate_puzzles(diff, rounds, category)
        if len(puzzles) < min(rounds, 3):
            raise ValueError("not enough valid puzzles")
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        await status.edit_text(
            "❌ Couldn't build enough puzzles for that category. Try another category or fewer rounds."
        )
        return True
    finally:
        emoji_config.generating.discard(chat_id)
    if chat_id in emoji_config.games or emoji_config._chat_has_other_game(chat_id):
        return await status.edit_text("Another game started here, so Emoji Guesser wasn't launched.")
    game = emoji_config.Game(chat_id, message.from_user.id, diff, len(puzzles), puzzles, category=category)
    emoji_config.games[chat_id] = game
    await status.edit_text(
        f"<blockquote>✅ <b>Game starting!</b> {len(puzzles)} rounds\n"
        f"📂 Category: <b>{html.escape(category)}</b>\n🏆 {emoji_config.POINTS[diff]} points per correct guess.</blockquote>",
        parse_mode=emoji_config.HTML,
    )
    await start_round(message.bot, game)
    return True


async def cb_rounds(q: CallbackQuery):
    if q.message is None or q.from_user is None or not q.data:
        return await q.answer()
    try:
        _, uid, diff, category_code, n = q.data.split(":")
        round_count = int(n)
    except ValueError:
        return await q.answer("Invalid game setup.", show_alert=True)
    if diff not in emoji_config.POINTS or not 1 <= round_count <= 500:
        return await q.answer("Invalid game setup.", show_alert=True)
    chat_id = q.message.chat.id
    if q.from_user.id != int(uid):
        return await q.answer("Only the person who started this can choose.", show_alert=True)
    if category_code == "custom":
        setup_key = (chat_id, int(uid))
        setup = emoji_state.pending_custom_categories.get(setup_key)
        if (
            not isinstance(setup, dict)
            or setup.get("category") is None
            or int(setup.get("user_id", 0)) != int(uid)
            or setup.get("difficulty") != diff
            or float(setup.get("expires_at", 0)) < time.time()
        ):
            emoji_state.pending_custom_categories.pop(setup_key, None)
            return await q.answer("Custom category expired. Start again.", show_alert=True)
        selected_category = str(setup["category"])
        emoji_state.pending_custom_categories.pop(setup_key, None)
    elif category_code in emoji_config.CATEGORY_LABELS:
        selected_category = emoji_config.CATEGORY_LABELS[category_code]
    else:
        return await q.answer("Invalid category.", show_alert=True)
    if chat_id in emoji_config.games:
        return await q.answer("A game is already running.", show_alert=True)
    if chat_id in emoji_config.generating:
        return await q.answer("Puzzles are already being generated here.", show_alert=True)
    if emoji_config._chat_has_other_game(chat_id):
        reason = emoji_config._block_reason(chat_id)
        return await q.answer(
            reason[1] if reason else "Finish the other active game here before starting Emoji Guesser.",
            show_alert=True,
        )
    await q.answer()
    await q.message.edit_text("🧠 Generating emoji puzzles...")
    emoji_config.generating.add(chat_id)
    try:
        try:
            puzzles = await emoji_puzzles.generate_puzzles(diff, round_count, selected_category)
            if len(puzzles) < min(round_count, 3):
                raise ValueError("not enough valid single-word puzzles")
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            return await q.message.edit_text(
                "❌ Couldn't build puzzles for that category. Try again, or pick Companies, Movies or Items."
            )
    finally:
        emoji_config.generating.discard(chat_id)
    if chat_id in emoji_config.games or emoji_config._chat_has_other_game(chat_id):
        # Another game may have started while Groq was generating puzzles.
        return await q.message.edit_text(
            "Another game started here, so Emoji Guesser wasn't launched. Try again after it ends."
        )
    game = emoji_config.Game(
        chat_id,
        int(uid),
        diff,
        len(puzzles),
        puzzles,
        category=selected_category,
    )
    emoji_config.games[chat_id] = game
    await q.message.edit_text(
        f"✅ Game starting! <b>{len(puzzles)}</b> rounds, <b>{diff}</b> mode.\n"
        f"Category: <b>{html.escape(selected_category)}</b>\n"
        f"🏆 {emoji_config.POINTS[diff]} points per correct guess."
        + (
            f"\nℹ️ Only {len(puzzles)} good puzzles were available for this category."
            if len(puzzles) < round_count
            else ""
        ),
        parse_mode=emoji_config.HTML,
    )
    await start_round(q.bot, game)


# ───────────── ROUND LOGIC ─────────────


async def start_round(bot: Bot, game: emoji_config.Game):
    game.idx += 1
    if game.idx >= game.total:
        return await finish_game(bot, game)
    for key in [key for key in emoji_state.pending_hint_reveals if key[0] == game.chat_id and key[1] != game.idx]:
        emoji_state.pending_hint_reveals.pop(key, None)
    game.hints = {}
    game.pending_hint_confirmations = {}
    game.round_open = True
    kb = Markup(
        inline_keyboard=[
            [
                Btn(text="💡 ʜɪɴᴛ", callback_data=f"eg_h:{game.chat_id}:{game.idx}", style="success"),
                Btn(text="⏭ sᴋɪᴘ", callback_data=f"eg_s:{game.chat_id}:{game.idx}", style="primary"),
            ],
        ]
    )
    msg = await bot.send_message(
        game.chat_id,
        f"🎯 <b>Round {game.idx + 1}/{game.total}</b>\n\n"
        f"Category: <b>{html.escape(game.category)}</b>\n"
        f"{emoji_puzzles.format_emoji_question(game.current['emojis'])}\n\n"
        f"Type your guess! ⏱ {emoji_config.ROUND_TIME}s",
        parse_mode=emoji_config.HTML,
        reply_markup=kb,
    )
    game.msg_id = msg.message_id
    game.timeout_task = asyncio.create_task(round_timeout(bot, game, game.idx))


async def round_timeout(bot: Bot, game: emoji_config.Game, idx: int):
    await asyncio.sleep(emoji_config.ROUND_TIME)
    if emoji_config.games.get(game.chat_id) is game and game.idx == idx and game.round_open:
        game.timed_out += 1
        await close_round(bot, game, "⌛ Time's up!")


async def delayed_next(bot: Bot, game: emoji_config.Game):
    await asyncio.sleep(emoji_config.NEXT_ROUND_DELAY)
    if emoji_config.games.get(game.chat_id) is game:
        await start_round(bot, game)


async def close_round(bot: Bot, game: emoji_config.Game, header: str) -> bool:
    if not game.round_open:
        return False
    game.round_open = False  # set before any await -> no double close
    t = game.timeout_task
    if t and t is not asyncio.current_task():
        t.cancel()
    p = game.current
    emojis = emoji_puzzles._emoji_components(p["emojis"])
    answer = str(p["answer"]).upper()
    answer_emoji = str(p.get("answer_emoji", "")).strip()
    safe_answer_emoji = f" {html.escape(answer_emoji)}" if emoji_puzzles._is_emoji_component(answer_emoji) else ""
    answer_line = (
        f"{' + '.join(html.escape(emoji) for emoji in emojis)} = <b>{html.escape(answer)}</b>{safe_answer_emoji}"
    )

    reasoning = ""
    parts = p.get("emoji_parts")
    if (
        isinstance(parts, list)
        and len(parts) == len(emojis)
        and all(isinstance(part, str) and emoji_puzzles._is_reasoning_part(part) for part in parts)
    ):
        display_parts = [part.strip().upper() for part in parts]
        reasoning_lines = [f"{html.escape(emoji)} = {html.escape(part)}" for emoji, part in zip(emojis, display_parts, strict=False)]
        composition = " + ".join(html.escape(part) for part in display_parts)
        reasoning_lines.append(f"{composition} = <b>{html.escape(answer)}</b>{safe_answer_emoji}")
        reasoning = "\n\n<blockquote>" + "\n".join(reasoning_lines) + "</blockquote>"
    try:
        await bot.edit_message_text(
            f"🎯 <b>Round {game.idx + 1}/{game.total}</b>\n\n{answer_line}\n\n{header}{reasoning}",
            chat_id=game.chat_id,
            message_id=game.msg_id,
            parse_mode=emoji_config.HTML,
        )
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    game.next_task = asyncio.create_task(delayed_next(bot, game))
    return True


def _stopper_mention(user_id: int, name: str) -> str:
    return f'<a href="tg://user?id={int(user_id)}">{html.escape(name or "Player", quote=False)}</a>'


async def finish_game(bot: Bot, game: emoji_config.Game, stopped_by: tuple[int, str] | None = None):
    emoji_config.games.pop(game.chat_id, None)
    for key in [key for key in emoji_state.pending_hint_reveals if key[0] == game.chat_id]:
        emoji_state.pending_hint_reveals.pop(key, None)
    for t in (game.timeout_task, game.next_task):
        if t and t is not asyncio.current_task():
            t.cancel()
    played = max(0, min(game.idx + 1, game.total))
    elapsed = max(0, int(time.time() - game.started_at))
    correct = sum(game.wins.values())
    skipped_line = f"⏭ Skipped: {game.skipped}"
    if game.timed_out:
        skipped_line += f" | ⌛ Timed out: {game.timed_out}"
    lines = [
        "🏁 <b>ᴳᵃᵐᵉ ᴼᵛᵉʳ!</b>",
        f"Mode: {game.difficulty.title()} | Rounds: {played}",
        f"✅ Correct: {correct} | {skipped_line}",
        f"⏱ Time: {elapsed // 60}m {elapsed % 60}s",
    ]
    if stopped_by is not None:
        lines.append("")
        lines.append(f"🛑 Game stopped early by {_stopper_mention(*stopped_by)}")
    lines += ["", "🏆 <b>Rankings</b>"]
    if game.scores:
        medals = ["🥇", "🥈", "🥉"]
        ranked = sorted(game.scores.items(), key=lambda x: -x[1])
        ranking_lines = []
        for i, (uid, pts) in enumerate(ranked):
            icon = medals[i] if i < 3 else f"{i + 1}."
            ranking_lines.append(f"{icon} {html.escape(game.names[uid])} — {pts} pts ({game.wins[uid]} wins)")
        lines.append("<blockquote>" + "\n".join(ranking_lines) + "</blockquote>")
    else:
        lines.append("<blockquote>Nobody scored this game 😅</blockquote>")
    lines.append("<blockquote><i>Mikasa is back~ let's chat! 💕</i></blockquote>")
    await bot.send_message(game.chat_id, "\n".join(lines), parse_mode=emoji_config.HTML)
