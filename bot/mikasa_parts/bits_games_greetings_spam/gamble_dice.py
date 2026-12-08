"""Dice and slot-style gamble commands: /slot, /basket, /bowling, /football.

Part of bot/mikasa_parts/bits_games_greetings_spam/ (one of several parts)."""

import logging

import asyncio
import html

from aiogram.filters import Command
from aiogram.types import Message

from .. import boot_config
from .. import bits_storage
from .. import scramble_wordseek
from .. import chat_party_games


# ── Slot / Basket / Ball / Football Bits games ─────────────────
GAMBLE_DICE_GAMES = {
    "slot": {
        "emoji": "🎰",
        "win": {64},
        "multiplier": 10,
        "win_title": "🎰 SLOT MACHINE JACKPOT!",
        "win_line": "Lucky spin, {mention}! You won +{reward} $Bits! 💰",
        "loss_title": "🎰 SLOT MACHINE SPUN!",
        "loss_line": "Unlucky, {mention}! You lost {loss} $Bits. 💸",
    },
    "basket": {
        "emoji": "🏀",
        "win": {4, 5},
        "multiplier": 2,
        "win_title": "🏀 PERFECT SHOT! BASKET SCORED!",
        "win_line": "Amazing shot, {mention}! You won +{reward} $Bits! 💰",
        "loss_title": "🏀 SHOT MISSED THE BASKET!",
        "loss_line": "Unlucky, {mention}! You lost {loss} $Bits. 💸",
    },
    "bowling": {
        "emoji": "🎳",
        "win": {6},
        "multiplier": 3,
        "win_title": "🎳 STRIKE!!! ALL PINS DOWN!",
        "win_line": "Perfect roll, {mention}! You won +{reward} $Bits! 💰",
        "loss_title": "🎳 GUTTER BALL!",
        "loss_line": "Unlucky, {mention}! You lost {loss} $Bits. 💸",
    },
    "football": {
        "emoji": "⚽",
        "win": {3, 4, 5},
        "multiplier": 2,
        "win_title": "⚽ GOAL!!! WHAT A FINISH!",
        "win_line": "Brilliant shot, {mention}! You won +{reward} $Bits! 💰",
        "loss_title": "⚽ SHOT WENT WIDE!",
        "loss_line": "Unlucky, {mention}! You lost {loss} $Bits. 💸",
    },
}
gamble_user_locks: dict[int, asyncio.Lock] = {}


async def _play_gamble_dice(message: Message, game_key: str):
    if message.chat.id in scramble_wordseek.describe_game.active_describer:
        return await message.reply("Finish WordDescriber with /stop before starting another game~ ⚠️")
    if (
        message.chat.id in chat_party_games.rapid_typing.active_rapidtyping
        or message.chat.id in scramble_wordseek.describe_game.active_describer
    ):
        return await message.reply("Finish Rapid Typing with /stop before starting another game~ ⚠️")
    user = message.from_user
    if user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdecimal() or int(parts[1]) <= 0:
        return await message.reply(f"Usage: <code>/{game_key} &lt;bet&gt;</code>", parse_mode="HTML")
    bet = int(parts[1])
    lock = gamble_user_locks.setdefault(user.id, asyncio.Lock())
    async with lock:
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            if profile.get("dead"):
                return await message.reply("💀 You must be revived first.")
            if bet > bits_storage.bits_config._safe_int(profile.get("balance", 0)):
                balance = bits_storage.bits_config._safe_int(profile.get("balance", 0))
                return await message.reply(f"⚠️ You only have <code>{balance:,} $Bits</code>.", parse_mode="HTML")
            profile["balance"] -= bet
            bits_storage.bits_io._save_bits(data)
        spec = GAMBLE_DICE_GAMES[game_key]
        try:
            rolled = await boot_config.bot.send_dice(message.chat.id, emoji=spec["emoji"])
            value = rolled.dice.value
            await asyncio.sleep(3)
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            async with bits_storage.bits_config.bits_lock:
                data = bits_storage.bits_io._load_bits()
                profile = bits_storage.bits_io._bits_profile(data, user)
                profile["balance"] = bits_storage.bits_config._safe_int(profile.get("balance", 0)) + bet
                bits_storage.bits_io._save_bits(data)
            return await message.reply("😣 The game failed to roll; your bet was returned.")
        won = value in spec["win"]
        reward = bet * spec["multiplier"] if won else 0
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            if won:
                profile["balance"] = bits_storage.bits_config._safe_int(profile.get("balance", 0)) + reward
                profile[f"{game_key}_wins"] = bits_storage.bits_config._safe_int(profile.get(f"{game_key}_wins", 0)) + 1
            levels_gained = bits_storage.bits_io._award_xp(profile, 10)
            level_line = f"\n🎉 Level Up! Level {profile['level']}" if levels_gained else ""
            balance = bits_storage.bits_config._safe_int(profile.get("balance", 0))
            bits_storage.bits_io._save_bits(data)
        mention = (
            f"@{html.escape(user.username)}"
            if user.username
            else html.escape(user.full_name or user.first_name or "Player")
        )
        if won:
            title, line = spec["win_title"], spec["win_line"].format(mention=mention, reward=f"{reward:,}")
            detail = f"┊ 💰 Reward ┊ +{reward:,} $Bits"
        else:
            title, line = spec["loss_title"], spec["loss_line"].format(mention=mention, loss=f"{bet:,}")
            detail = f"┊ 💸 Loss ┊ -{bet:,} $Bits"
        result = (
            f"<blockquote><b>{title}</b>\n\n{line}\n\n"
            "━━━━━━━━━━━━━━━━━━\n" + detail + f"\n┊ ⭐ XP ┊ +10{level_line}\n"
            f"┊ 💵 New Balance ┊ {balance:,} $Bits\n"
            "━━━━━━━━━━━━━━━━━━</blockquote>"
        )
        await message.reply(result, parse_mode="HTML")


@boot_config.dp.message(Command("slot", ignore_mention=False))
async def cmd_slot(message: Message):
    await _play_gamble_dice(message, "slot")


@boot_config.dp.message(Command("basket", ignore_mention=False))
async def cmd_basket(message: Message):
    await _play_gamble_dice(message, "basket")


@boot_config.dp.message(Command("bowling", ignore_mention=False))
async def cmd_bowling(message: Message):
    await _play_gamble_dice(message, "bowling")


@boot_config.dp.message(Command("football", ignore_mention=False))
async def cmd_football(message: Message):
    await _play_gamble_dice(message, "football")
