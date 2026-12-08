"""Card game: /card and its buttons.

Part of bot/mikasa_parts/bits_games_greetings_spam/ (one of several parts)."""

import logging

import asyncio
import html
import random

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import bits_storage
from .. import economy_chain_actions
from .. import scramble_wordseek
from .. import chat_party_games


# ── Hilu (Higher / Lower) Gamble ────────────────────────────
active_card: dict[tuple[int, int], dict] = {}
CARD_SUITS = ["♥️", "♦️", "♣️", "♠️"]
CARD_RANKS = [
    (2, "2️⃣"),
    (3, "3️⃣"),
    (4, "4️⃣"),
    (5, "5️⃣"),
    (6, "6️⃣"),
    (7, "7️⃣"),
    (8, "8️⃣"),
    (9, "9️⃣"),
    (10, "🔟"),
    (11, "👑"),
    (12, "👸"),
    (13, "🤴"),
    (14, "🅰️"),
]


def _card_compare_rank(card):
    """Treat Ace as low (rank 1) for Hilu higher/lower comparisons."""
    return 1 if card[0] == 14 else card[0]


def _card_text(card):
    return f"{card[1]} {card[2]}"


def _card_name(user):
    return html.escape(user.full_name or user.first_name or "Player")


def _card_markup(game, display_name):
    bet = game["bet"]
    rows = [
        [
            InlineKeyboardButton(text="⬆️", callback_data=f"card_guess:{game['chat_id']}:{game['owner']}:higher"),
            InlineKeyboardButton(text="⬇️", callback_data=f"card_guess:{game['chat_id']}:{game['owner']}:lower"),
        ]
    ]
    if game["correct"] > 0 and int(bet * game["multiplier"]) > bet:
        rows.append([InlineKeyboardButton(text="💰", callback_data=f"card_cash:{game['chat_id']}:{game['owner']}")])
    if game["correct"] == 0:
        details = f"━━━━━━━━━━━━━━━━━━\n🎴 sᴛᴀʀᴛɪɴɢ ᴄᴀʀᴅ: {_card_text(game['current'])}\n━━━━━━━━━━━━━━━━━━\n\nɢᴜᴇss ᴛʜᴇ ɴᴇxᴛ ᴄᴀʀᴅ\n\n⬆️ ʜɪɢʜᴇʀ ᴏʀ ⬇️ ʟᴏᴡᴇʀ?\n\nᴇǫᴜᴀʟ ʀᴀɴᴋs ᴄᴏᴜɴᴛ ᴀs ᴀ ʟᴏss."
    else:
        payout = int(bet * game["multiplier"])
        profit = payout - bet
        old, current = game["last_draw"]
        details = (
            f"━━━━━━━━━━━━━━━━━━\n🎴 ʟᴀsᴛ ᴅʀᴀᴡ: {_card_text(old)} → {_card_text(current)}\n"
            f"🎯 ᴄᴏʀʀᴇᴄᴛ ɢᴜᴇssᴇs: {game['correct']}\n📈 ᴍᴜʟᴛɪᴘʟɪᴇʀ: {game['multiplier']:.1f}×\n\n"
            f"💰 ᴘᴏᴛᴇɴᴛɪᴀʟ ᴘᴀʏᴏᴜᴛ: {payout:,} $Bits\n┊ ɴᴇᴛ ᴘʀᴏғɪᴛ: +{profit:,} $Bits\n"
            "━━━━━━━━━━━━━━━━━━\n\nɢᴜᴇss ᴛʜᴇ ɴᴇxᴛ ᴄᴀʀᴅ\n\n⬆️ ʜɪɢʜᴇʀ ᴏʀ ⬇️ ʟᴏᴡᴇʀ?\n\nᴇǫᴜᴀʟ ʀᴀɴᴋs ᴄᴏᴜɴᴛ ᴀs ᴀ ʟᴏss."
        )
    return (
        f"<blockquote>🃏 <b>ʜɪʟᴜ · ʜɪɢʜᴇʀ ᴏʀ ʟᴏᴡᴇʀ</b>\n\n«{display_name} ʙᴇᴛ: {bet:,} $Bits\n\n{details}»</blockquote>",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


@boot_config.dp.message(Command("card", ignore_mention=False))
async def cmd_card(message: Message):
    if (
        message.chat.id in chat_party_games.rapid_typing.active_rapidtyping
        or message.chat.id in scramble_wordseek.describe_game.active_describer
    ):
        return await message.reply("Finish Rapid Typing with /stop before starting another game~ ⚠️")
    user = message.from_user
    if not user:
        return
    chat_id = message.chat.id
    if chat_id in scramble_wordseek.describe_game.active_describer:
        return await message.reply("Finish WordDescriber with /stop before starting Hilu. ⚠️")
    session_key = (chat_id, user.id)
    if session_key in active_card:
        return await message.reply("🃏 You already have an active Hilu round here.")
    args = economy_chain_actions.econ_core._command_argument_tokens(message)
    if len(args) != 1 or not args[0].isdigit() or int(args[0]) < 1:
        return await message.reply("Usage: <code>/card &lt;bet&gt;</code> (Hilu)", parse_mode="HTML")
    bet = int(args[0])
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, user)
        if profile.get("dead"):
            return await message.reply("💀 You must be revived first.")
        if profile["balance"] < bet:
            return await message.reply("💸 Not enough Bits for that bet.")
        profile["balance"] -= bet
        bits_storage.bits_io._save_bits(data)
    deck = [(rank, emoji, suit) for rank, emoji in CARD_RANKS for suit in CARD_SUITS]
    random.shuffle(deck)
    current = deck.pop()
    game = {
        "chat_id": chat_id,
        "owner": user.id,
        "name": _card_name(user),
        "bet": bet,
        "deck": deck,
        "current": current,
        "correct": 0,
        "multiplier": 1.0,
        "closed": False,
        "lock": asyncio.Lock(),
    }
    active_card[session_key] = game
    text, keyboard = _card_markup(game, game["name"])
    sent = await message.reply(text, parse_mode="HTML", reply_markup=keyboard)
    game["message_id"] = sent.message_id


@boot_config.dp.callback_query(F.data.startswith("card_guess:"))
async def cb_card_guess(call: CallbackQuery):
    try:
        _, raw_chat, raw_owner, direction = call.data.split(":")
        chat_id = int(raw_chat)
        owner_id = int(raw_owner)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await call.answer("Round ended.", show_alert=True)
    session_key = (chat_id, owner_id)
    game = active_card.get(session_key)
    if not game or game.get("closed") or not call.message or call.message.chat.id != chat_id:
        return await call.answer("Round ended.", show_alert=True)
    if call.from_user.id != game["owner"]:
        return await call.answer("This is not your Hilu game.", show_alert=True)
    if call.message.chat.id != chat_id or call.message.message_id != game.get("message_id", call.message.message_id):
        return await call.answer("Round ended.", show_alert=True)
    async with game["lock"]:
        if active_card.get(session_key) is not game or game.get("closed"):
            return await call.answer("Round ended.", show_alert=True)
        if direction not in ("higher", "lower"):
            return await call.answer("Invalid guess.", show_alert=True)
        if not game["deck"]:
            game["closed"] = True
            active_card.pop(session_key, None)
            return await call.answer("Deck finished. Start another round.", show_alert=True)
        nxt = game["deck"].pop()
        old = game["current"]
        old_rank, nxt_rank = _card_compare_rank(old), _card_compare_rank(nxt)
        if (
            nxt_rank == old_rank
            or (direction == "higher" and nxt_rank < old_rank)
            or (direction == "lower" and nxt_rank > old_rank)
        ):
            game["closed"] = True
            active_card.pop(session_key, None)
            async with bits_storage.bits_config.bits_lock:
                data = bits_storage.bits_io._load_bits()
                profile = bits_storage.bits_io._bits_profile(data, call.from_user)
                balance = bits_storage.bits_config._safe_int(profile.get("balance", 0))
                bits_storage.bits_io._save_bits(data)
            await call.answer("Wrong guess! Bet lost.")
            text = (
                f"<blockquote>🃏 <b>{game['name']} LOST HILU!</b>\n\nWrong guess! Better luck next time. 💸\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"┊ 🎴 Correct Guesses ┊ {game['correct']}\n┊ 💸 Loss ┊ -{game['bet']:,} $Bits\n┊ 💵 New Balance ┊ {balance:,} $Bits\n"
                "━━━━━━━━━━━━━━━━━━</blockquote>"
            )
            return await call.message.edit_text(text, parse_mode="HTML", reply_markup=None)
        game["correct"] += 1
        game["multiplier"] = min(5.0, game["multiplier"] + 0.5)
        game["last_draw"] = (old, nxt)
        game["current"] = nxt
        text, keyboard = _card_markup(game, game["name"])
        await call.answer("Correct guess!")
        return await call.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)


@boot_config.dp.callback_query(F.data.startswith("card_cash:"))
async def cb_card_cash(call: CallbackQuery):
    try:
        _, raw_chat, raw_owner = call.data.split(":")
        chat_id = int(raw_chat)
        owner_id = int(raw_owner)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await call.answer("Round ended.", show_alert=True)
    session_key = (chat_id, owner_id)
    game = active_card.get(session_key)
    if not game or game.get("closed") or not call.message:
        return await call.answer("Round ended.", show_alert=True)
    if call.from_user.id != game["owner"]:
        return await call.answer("This is not your Hilu game.", show_alert=True)
    if call.message.chat.id != chat_id or call.message.message_id != game.get("message_id", call.message.message_id):
        return await call.answer("Round ended.", show_alert=True)
    async with game["lock"]:
        if active_card.get(session_key) is not game or game.get("closed"):
            return await call.answer("Round ended.", show_alert=True)
        payout = int(game["bet"] * game["multiplier"])
        profit = payout - game["bet"]
        if game["correct"] < 1 or profit <= 0:
            return await call.answer("Cash out unlocks after a profitable correct guess.", show_alert=True)
        game["closed"] = True
        active_card.pop(session_key, None)
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, call.from_user)
            profile["balance"] = bits_storage.bits_config._safe_int(profile.get("balance", 0)) + payout
            bits_storage.bits_io._award_xp(profile, 10)
            bits_storage.bits_io._save_bits(data)
            balance = profile["balance"]
        await call.answer("Cashed out!")
        text = (
            f"<blockquote>🃏 <b>{game['name']} WON HILU!</b>\n\nLucky guesses! You secured +{profit:,} $Bits! 💰\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"┊ 🎴 Correct Guesses ┊ {game['correct']}\n┊ 💰 Profit ┊ +{profit:,} $Bits\n┊ 💵 New Balance ┊ {balance:,} $Bits\n"
            "━━━━━━━━━━━━━━━━━━</blockquote>"
        )
        return await call.message.edit_text(text, parse_mode="HTML", reply_markup=None)
