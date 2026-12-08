"""Hack: a group number-guessing game.

The host starts a game with /hack <digits> (3 to 6 digits). The reward depends on the digit count:
more digits means a bigger reward. The reward is paid by Mikasa, so the host pays nothing.
There is no join step: anyone in the group can guess with /g <number>.

Each guess must have exactly <digits> digits. A wrong guess narrows the secret range:
  too low  -> the secret is above the guess
  too high -> the secret is below the guess
The first player to hit the secret wins the reward. Each game allows MAX_GUESSES valid guesses.
If nobody cracks it, the secret is revealed and the game ends with no payout.
The host can cancel with /end.

Games are not kept across restarts. Legacy escrow records from the old reward system are refunded on startup.

Part of bot/mikasa_parts/ (one of several parts).
"""

import asyncio
import html
import logging
import re
import secrets
from types import SimpleNamespace

from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command

from . import boot_config
from . import bits_storage
from . import style

MIN_LENGTH = 3
MAX_LENGTH = 6
MAX_GUESSES = 10

# Reward per digit count. Edit these numbers to change the payouts.
HACK_REWARDS = {3: 1000, 4: 2500, 5: 5000, 6: 10000}

_games: dict[int, dict] = {}  # chat_id -> the open game (RAM only)
_hack_lock = asyncio.Lock()


# ───────────── helpers ─────────────


_sc = style.small_caps


def _tokens(message) -> list[str]:
    return (message.text or "").split()[1:]


def _user_ref(user_id: int, name: str) -> SimpleNamespace:
    return SimpleNamespace(id=user_id, full_name=name, first_name=name, is_bot=False, is_deleted=False)


def _usage_start() -> str:
    """Short usage notice, same compact style as the other commands."""
    from .members_settings_admin import admin_rights

    return admin_rights._styled_usage(
        "/hack",
        "<digits>",
        f"Usage: {MIN_LENGTH} to {MAX_LENGTH} digits",
    )


def _range_text(low: int, high: int) -> str:
    return f"[ {low} ──── {high} ]"


def _range_for(length: int) -> tuple[int, int]:
    return 10 ** (length - 1), 10**length - 1


def _secret_for(length: int) -> int:
    low, high = _range_for(length)
    return secrets.randbelow(high - low + 1) + low


async def _pay_winner(uid: int, name: str, amount: int) -> int:
    """Credit the reward to the winner. Returns their new balance."""
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, _user_ref(uid, name))
        profile["balance"] = int(profile.get("balance", 0)) + amount
        balance = profile["balance"]
        bits_storage.bits_io._save_bits(data)
    return balance


# ───────────── commands ─────────────


async def _cmd_hack(message):
    user = message.from_user
    if user is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply("🛸 Hack is played in a group. Add me to one and start a game there.")
    tokens = _tokens(message)
    if len(tokens) < 1:
        return await message.reply(_usage_start(), parse_mode="HTML")
    try:
        length = int(tokens[0])
    except ValueError:
        return await message.reply(_usage_start(), parse_mode="HTML")
    if not MIN_LENGTH <= length <= MAX_LENGTH:
        return await message.reply(_usage_start(), parse_mode="HTML")

    chat_id = message.chat.id
    reward = HACK_REWARDS[length]
    async with _hack_lock:
        if chat_id in _games:
            return await message.reply(
                "<blockquote>🛸 " + _sc("a hack is already running here") + "\n┊ /end " + _sc("cancels it") + "</blockquote>",
                parse_mode="HTML",
            )
        low, high = _range_for(length)
        _games[chat_id] = {
            "host_id": user.id,
            "reward": reward,
            "length": length,
            "secret": _secret_for(length),
            "low": low,
            "high": high,
            "guesses": 0,
        }

    await message.reply(
        "<blockquote>"
        + "<b>🛸 " + _sc("hack started") + "</b>\n"
        + f"┊ {_sc('secret')}: <b>{length} {_sc('digits')}</b>\n"
        + f"┊ {_sc('reward')}: <b>{reward:,} coins</b>\n"
        + f"┊ {_sc('guess with')} <code>/g &lt;number&gt;</code>\n"
        + f"┊ {_sc('guesses left')}: <b>{MAX_GUESSES}</b>\n"
        + f"🎯 {_range_text(low, high)}"
        + "</blockquote>",
        parse_mode="HTML",
    )


async def _cmd_hack_guess(message):
    user = message.from_user
    if user is None:
        return
    chat_id = message.chat.id
    game = _games.get(chat_id)
    if game is None:
        raise SkipHandler  # no Hack game here: let the other games claim /g

    tokens = _tokens(message)
    guess = tokens[0] if tokens else ""
    length = game["length"]
    if not re.fullmatch(rf"[0-9]{{{length}}}", guess):
        return await message.reply(
            "<blockquote>"
            + f"┊ {_sc('enter exactly')} {length} {_sc('digits')}, {_sc('for example')} <code>/g {'1' * length}</code>"
            + "</blockquote>",
            parse_mode="HTML",
        )
    value = int(guess)
    name = html.escape(user.full_name)

    async with _hack_lock:
        game = _games.get(chat_id)
        if game is None:
            return await message.reply("That hack has already ended.")
        game["guesses"] += 1
        left = MAX_GUESSES - game["guesses"]

        if value == game["secret"]:
            total = game["guesses"]
            secret = game["secret"]
            reward = game["reward"]
            _games.pop(chat_id, None)
            new_balance = await _pay_winner(int(user.id), user.full_name, reward)
            return await message.reply(
                "<blockquote>"
                + f"🎉 <b>{_sc('congratulations')}</b> {name}!\n"
                + f"┊ {_sc('you guessed the right number')}\n"
                + f"┊ 🔑 {_sc('secret number')}: <b>{secret}</b>\n"
                + f"┊ 🎯 {_sc('total guesses')}: <b>{total}</b>\n"
                + f"┊ 💰 {_sc('prize won')}: <b>+{reward:,}</b>\n"
                + f"┊ 💼 {_sc('new balance')}: <b>{new_balance:,}</b>"
                + "</blockquote>",
                parse_mode="HTML",
            )

        if value < game["secret"]:
            game["low"] = max(game["low"], value + 1)
            hint = f"📉 [ {value} ] {_sc('is too low')}!"
        else:
            game["high"] = min(game["high"], value - 1)
            hint = f"📈 [ {value} ] {_sc('is too high')}!"
        low, high = game["low"], game["high"]

        if left <= 0:
            secret = game["secret"]
            _games.pop(chat_id, None)
            return await message.reply(
                "<blockquote>"
                + f"💀 <b>{_sc('out of guesses')}</b>\n"
                + f"┊ 🔑 {_sc('secret number')}: <b>{secret}</b>\n"
                + f"┊ {_sc('no one cracked it, the reward stays with mikasa')}"
                + "</blockquote>",
                parse_mode="HTML",
            )

    await message.reply(
        "<blockquote>"
        + f"{hint}\n"
        + f"🎯 {_sc('range')}: {_range_text(low, high)}\n"
        + f"⚠️ {_sc('guesses left')}: <b>{left}</b>"
        + "</blockquote>",
        parse_mode="HTML",
    )


async def _cmd_hack_end(message):
    game = _games.get(message.chat.id)
    if game is None:
        raise SkipHandler  # no Hack game here: let the other games claim /end
    user = message.from_user
    if user is None:
        return
    if user.id != game["host_id"]:
        return await message.reply("Only the host who started this hack can end it.")
    async with _hack_lock:
        game = _games.pop(message.chat.id, None)
    if game is None:
        return await message.reply("That hack has already ended.")
    await message.reply(
        "<blockquote>"
        + f"🛑 <b>{_sc('hack cancelled by the host')}</b>\n"
        + f"┊ 🔑 {_sc('secret number')}: <b>{game['secret']}</b>"
        + "</blockquote>",
        parse_mode="HTML",
    )


async def _refund_hack_escrows() -> int:
    """Startup: refund any stakes left in escrow by the old reward system, then clear RAM games."""
    refunded = 0
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        escrow = data.get("_hack_escrow", {})
        if not isinstance(escrow, dict) or not escrow:
            _games.clear()
            return 0
        for entry in list(escrow.values()):
            if not isinstance(entry, dict):
                continue
            host = entry.get("host", {})
            uid, name = host.get("id"), host.get("name")
            amount = bits_storage.bits_config._safe_int(host.get("stake") or 0)
            if uid is None or amount <= 0:
                continue
            profile = bits_storage.bits_io._bits_profile(data, _user_ref(int(uid), str(name or "Player")))
            profile["balance"] += amount
            refunded += 1
        data["_hack_escrow"] = {}
        bits_storage.bits_io._save_bits(data)
    _games.clear()
    logging.info("Hack: refunded %d legacy escrow stake(s) at startup", refunded)
    return refunded


# Registered handlers: each one hands the message to its logic above (tests call the logic directly).


@boot_config.dp.message(Command("hack", ignore_mention=False, ignore_case=True))
async def cmd_hack(message):
    return await _cmd_hack(message)


@boot_config.dp.message(Command("g", ignore_mention=False, ignore_case=True))
async def cmd_hack_guess(message):
    return await _cmd_hack_guess(message)


@boot_config.dp.message(Command("end", ignore_mention=False, ignore_case=True))
async def cmd_hack_end(message):
    return await _cmd_hack_end(message)
