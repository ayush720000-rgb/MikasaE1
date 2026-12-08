"""Rapid typing game.

Part of bot/mikasa_parts/chat_party_games/ (one of several parts)."""

import asyncio
import html
import time

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from bot.games import local_games


# ── Rapid Typing ─────────────────────────────────────────────
active_rapidtyping: dict[int, dict] = {}
RAPID_SENTENCES = {
    "easy": [
        "the sun is warm today",
        "cats like to sleep",
        "we can play outside",
        "please bring me water",
        "the little bird can fly",
        "I like fresh apples",
        "dogs love to run fast",
        "open the door for me",
        "she has a red bag",
        "the sky looks very blue",
        "I drink milk every day",
        "he reads books at night",
        "the baby smiled at me",
        "fish live in the sea",
        "we ate rice for lunch",
        "the flowers smell so nice",
        "put the books on the table",
        "it is cold outside today",
        "my mother cooks very well",
        "the train left on time",
        "the dog ran into the park",
        "she drinks tea in the morning",
        "the kids played in the rain",
        "he gave me a big smile",
        "the cake was very sweet",
    ],
    "medium": [
        "The quiet village wakes before sunrise.",
        "Please remember to bring your notebook tomorrow.",
        "A curious traveler followed the winding forest path.",
        "Small changes can make a meaningful difference.",
        "She left her umbrella on the bus yesterday.",
        "The market is closed on every Sunday morning.",
        "He forgot to charge his phone before the trip.",
        "We decided to take the longer but scenic route.",
        "The children were excited about the school trip.",
        "My sister learned to bake bread during the holidays.",
        "The library is the best place to study quietly.",
        "A good night's sleep makes the next day easier.",
        "They planted a mango tree in the backyard last year.",
        "The match was postponed due to heavy rain.",
        "She always keeps a notebook in her pocket.",
        "He returned the borrowed book before the due date.",
        "The evening sky turned a beautiful shade of orange.",
        "We should call her before leaving the house.",
        "The dog barked loudly at every passing car.",
        "Fresh vegetables are cheaper at the local market.",
        "He stayed up late to finish the important project.",
        "The whole family gathered for dinner on Friday night.",
        "She wrapped the gift carefully before the party.",
        "Turn off the lights when you leave the room.",
        "The old clock on the wall has stopped working.",
    ],
    "hard": [
        "Although the forecast looked uncertain, we continued our carefully planned journey.",
        "Creativity is not accidental; it grows through patience, practice, and observation!",
        "Before submitting the final report, double-check every figure, comma, and conclusion.",
        "Quickly, she whispered: 'Is this really the correct address?'",
        "The meeting was rescheduled three times before it finally took place last Thursday.",
        "Despite the heavy traffic, the delivery arrived exactly on time — much to everyone's relief.",
        "She carefully reviewed every clause of the contract before signing it.",
        "Consistent effort over time produces results that sudden bursts of energy cannot.",
        "The technician replaced the faulty component and restored the system within the hour.",
        "He paused at the junction, unsure whether to take the familiar road or explore a new one.",
        "The documentary explored the cultural traditions of communities living near the river delta.",
        "Learning a second language rewires the brain in ways that benefit memory and attention.",
        "Not everything that feels urgent is actually important — prioritise wisely.",
        "The architect presented three distinct proposals, each with its own advantages and trade-offs.",
        "She answered every question confidently, even the ones she had not expected.",
        "The expedition team navigated through dense fog using only a compass and a paper map.",
        "Please ensure the invoice reflects the correct quantities, unit prices, and delivery dates.",
        "The old photographs reminded him of a summer he had nearly forgotten.",
        "Every professional skill, no matter how complex, begins with a single awkward attempt.",
        "The committee reviewed the proposal overnight and requested several revisions by morning.",
        "Reliable habits matter far more than rare moments of inspiration.",
        "The bridge was closed for maintenance, forcing commuters to use an alternate route.",
        "She organised her workspace so efficiently that she never spent time searching for anything.",
        "The festival drew visitors from across the region, filling every guesthouse in town.",
        "A well-written paragraph makes its point clearly, then steps aside without overstaying.",
    ],
}


@boot_config.dp.message(Command("rapidtyping", ignore_mention=False))
async def cmd_rapidtyping(message: Message):
    if await boot_config._gate_reply(message, "Rapid Typing", True):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🟢 Easy", callback_data="rapid_diff:easy", style="success"),
                InlineKeyboardButton(text="🔵 Medium", callback_data="rapid_diff:medium", style="primary"),
                InlineKeyboardButton(text="🔴 Hard", callback_data="rapid_diff:hard", style="danger"),
            ]
        ]
    )
    await message.reply(
        "<blockquote>⌨️ <b>ʀᴀᴘɪᴅ ᴛʏᴘɪɴɢ</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Type the sentence as quickly and accurately as you can.\n\n"
        "🟢 <b>Easy</b> — short, simple sentences\n"
        "🔵 <b>Medium</b> — longer sentences\n"
        "🔴 <b>Hard</b> — challenging sentences\n\n"
        "Choose a difficulty:</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data.startswith("rapid_diff:"))
async def cb_rapid_diff(call: CallbackQuery):
    if not call.message:
        return await call.answer()
    difficulty = call.data.split(":", 1)[1]
    if call.message.chat.id in active_rapidtyping:
        return await call.answer("Rapid Typing is already active here.", show_alert=True)
    if difficulty not in RAPID_SENTENCES:
        return await call.answer("Invalid difficulty.", show_alert=True)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="10", callback_data=f"rapid_rounds:{difficulty}:10", style="primary"),
                InlineKeyboardButton(text="20", callback_data=f"rapid_rounds:{difficulty}:20", style="primary"),
                InlineKeyboardButton(text="30", callback_data=f"rapid_rounds:{difficulty}:30", style="primary"),
            ],
            [
                InlineKeyboardButton(text="50", callback_data=f"rapid_rounds:{difficulty}:50", style="primary"),
                InlineKeyboardButton(text="100", callback_data=f"rapid_rounds:{difficulty}:100", style="primary"),
            ],
            [InlineKeyboardButton(text="Custom", callback_data=f"rapid_custom:{difficulty}", style="success")],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="rapid_back:difficulty", style="primary")],
        ]
    )
    await call.answer()
    await call.message.edit_text(
        f"<blockquote>⌨️ <b>ʀᴀᴘɪᴅ ᴛʏᴘɪɴɢ</b> · <b>{difficulty.title()}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Choose how many rounds you want to play:</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data == "rapid_back:difficulty")
async def cb_rapid_back_difficulty(call: CallbackQuery):
    if not call.message:
        return await call.answer()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🟢 Easy", callback_data="rapid_diff:easy", style="success"),
                InlineKeyboardButton(text="🔵 Medium", callback_data="rapid_diff:medium", style="primary"),
                InlineKeyboardButton(text="🔴 Hard", callback_data="rapid_diff:hard", style="danger"),
            ]
        ]
    )
    await call.message.edit_text(
        "<blockquote>⌨️ <b>ʀᴀᴘɪᴅ ᴛʏᴘɪɴɢ</b>\n━━━━━━━━━━━━━━━━━━\n"
        "Type the sentence as quickly and accurately as you can.\n\n"
        "🟢 <b>Easy</b> — short, simple sentences\n"
        "🔵 <b>Medium</b> — longer sentences\n"
        "🔴 <b>Hard</b> — challenging sentences\n\n"
        "Choose a difficulty:</blockquote>",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@boot_config.dp.callback_query(F.data.startswith("rapid_custom:"))
async def cb_rapid_custom(call: CallbackQuery):
    if not call.message:
        return await call.answer()
    difficulty = call.data.split(":", 1)[1]
    if difficulty not in RAPID_SENTENCES:
        return await call.answer("Invalid difficulty.", show_alert=True)
    if call.message.chat.id in active_rapidtyping:
        return await call.answer("Rapid Typing is already active here.", show_alert=True)
    active_rapidtyping[call.message.chat.id] = {
        "phase": "custom",
        "difficulty": difficulty,
        "starter": call.from_user.id,
    }
    await call.answer()
    await call.message.answer("Reply with a whole number for the number of rounds you want.")


async def _rapid_begin(chat_id: int, difficulty: str, rounds: int, message: Message):
    if (active_rapidtyping.get(chat_id) or {}).get("phase") == "custom":
        active_rapidtyping.pop(chat_id, None)  # our own setup placeholder, not a running game
    if await boot_config._gate_reply(message, "Rapid Typing", True):
        return
    if not 1 <= rounds <= 500:
        return await message.reply("Choose between 1 and 500 rounds.")
    active_rapidtyping[chat_id] = {
        "phase": "playing",
        "difficulty": difficulty,
        "total": rounds,
        "round": 1,
        "starter": message.from_user.id if message.from_user else 0,
        "scores": {},
        "started": time.monotonic(),
        "target": None,  # chosen by local_games.rapid_sentence in _rapid_send_round
        "answered": set(),
        "wins": {},
    }
    await _rapid_send_round(chat_id, message)


async def _rapid_send_round(chat_id: int, message: Message):
    game = active_rapidtyping.get(chat_id)
    if not game:
        return
    game["target"] = local_games.rapid_sentence(game["difficulty"], RAPID_SENTENCES, game.get("target"))
    # Capitalize the first character to match mobile keyboards' automatic capitalization.
    game["target"] = game["target"][:1].upper() + game["target"][1:]
    game["started"] = time.monotonic()
    game["answered"] = set()
    await message.answer(
        f"<blockquote>⌨️ <b>ʀᴏᴜɴᴅ {game['round']}/{game['total']}</b>\n━━━━━━━━━━━━━━━━━━\n{html.escape(game['target'])}\n\nType the sentence exactly. First correct answer wins +100 Bits.</blockquote>",
        parse_mode="HTML",
    )
    session_id = id(game)
    round_no = game["round"]
    old_task = game.get("timeout_task")
    if old_task and not old_task.done():
        old_task.cancel()
    game["timeout_task"] = boot_config._spawn(_rapid_round_timeout(chat_id, session_id, round_no, message))


async def _rapid_round_timeout(chat_id: int, session_id: int, round_no: int, message: Message):
    await asyncio.sleep(45)
    game = active_rapidtyping.get(chat_id)
    if not game or id(game) != session_id or game.get("phase") != "playing" or game.get("round") != round_no:
        return
    if game.get("answered"):
        return
    if round_no >= game.get("total", 1):
        active_rapidtyping.pop(chat_id, None)
        await message.answer("⌨️ Time's up — Rapid Typing ended. Use /rapidtyping to play again.")
        return
    game["round"] += 1
    await message.answer("⌛ No correct answer this round — next sentence!")
    await _rapid_send_round(chat_id, message)


@boot_config.dp.callback_query(F.data.startswith("rapid_rounds:"))
async def cb_rapid_rounds(call: CallbackQuery):
    if not call.message:
        return await call.answer()
    try:
        _, difficulty, raw = call.data.split(":", 2)
        rounds = int(raw)
    except (ValueError, TypeError):
        return await call.answer("Invalid round count.", show_alert=True)
    if difficulty not in RAPID_SENTENCES or not 1 <= rounds <= 500:
        return await call.answer("Choose 1 to 500 rounds.", show_alert=True)
    if call.message.chat.id in active_rapidtyping:
        return await call.answer("Rapid Typing is already active here.", show_alert=True)
    await call.answer()
    await call.message.edit_text("⌨️ Rapid Typing starting…")
    await _rapid_begin(call.message.chat.id, difficulty, rounds, call.message)
