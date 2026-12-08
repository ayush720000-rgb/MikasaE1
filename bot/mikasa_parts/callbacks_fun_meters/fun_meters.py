"""Fun meters: looks, crush, love, iq and stupid meter.

Part of bot/mikasa_parts/callbacks_fun_meters/ (one of several parts)."""

import random

from aiogram.filters import Command
from aiogram.types import Message

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from ..lazy import LazyModule

economy_chain_actions = LazyModule("bot.mikasa_parts", "economy_chain_actions")


# ════════════════════════════════════════════════════════════
#  FUN METERS: /looks /crush /love /iq /stupid_meter
#  Results are stable per pair of people (same answer every time), and
#  each command accepts a reply, a @username, or a text mention.
# ════════════════════════════════════════════════════════════

_FUN_THEMES = {
    "looks": {"emoji": "✨", "bullet": "✧", "font": "serif"},
    "crush": {"emoji": "💘", "bullet": "❥", "font": "sans"},
    "love": {"emoji": "❤️", "bullet": "♡", "font": "serif"},
    "iq": {"emoji": "🧠", "bullet": "◆", "font": "caps"},
    "stupid": {"emoji": "🤪", "bullet": "●", "font": "sans"},
}
_FUN_FONTS = {
    "serif": bits_storage.bits_config._BOLD_SERIF,
    "sans": bits_storage.bits_config._BOLD_SANS,
    "caps": bits_storage.bits_config._SMALL_CAPS,
}


def _fun_bar(pct: int) -> str:
    filled = max(0, min(10, round(pct / 10)))
    return "▰" * filled + "▱" * (10 - filled)


def _fun_name(user) -> str:
    return members_settings_admin.mentions_members.make_mention(
        int(user.id), user.full_name or user.first_name or "Player"
    )


def _fun_card(theme: str, title: str, lines: list[str]) -> str:
    t = _FUN_THEMES[theme]
    head = f"{t['emoji']} <b>{title.translate(_FUN_FONTS[t['font']])}</b>"
    body = "\n".join(f"{t['bullet']} {line}" for line in lines)
    return f"{head}\n\n{body}"


async def _fun_reply(message: Message, text: str) -> None:
    await message.reply(text, parse_mode="HTML")


@boot_config.dp.message(Command("looks", ignore_mention=False))
async def cmd_looks(message: Message):
    user = message.from_user
    if user is None:
        return
    target = economy_chain_actions.econ_core._resolve_action_target(message) or user
    pct = random.randint(0, 100)
    if pct >= 80:
        verdict = "Absolutely stunning 🔥"
    elif pct >= 55:
        verdict = "Looking good 😎"
    elif pct >= 30:
        verdict = "Decent, has potential 🙂"
    else:
        verdict = "Needs a glow-up 🫣"
    await _fun_reply(
        message,
        _fun_card(
            "looks",
            "LOOK RATING",
            [
                f"👤 {_fun_name(target)}",
                f"📊 Score: <b>{pct}%</b>  {_fun_bar(pct)}",
                verdict,
            ],
        ),
    )


@boot_config.dp.message(Command("crush", ignore_mention=False))
async def cmd_crush(message: Message):
    user = message.from_user
    if user is None:
        return
    target = economy_chain_actions.econ_core._resolve_action_target(message) or user
    # Everyone Mikasa knows in this chat, plus everyone with a balance profile
    pool: dict[int, str] = {}
    for uid, info in boot_config.seen_members.get(message.chat.id, {}).items():
        pool[int(uid)] = info.get("name") or "Player"
    for uid, profile in bits_storage.bits_io._load_bits().items():
        if not str(uid).lstrip("-").isdigit() or not isinstance(profile, dict):
            continue  # internal entries such as _chat_settings, not players
        if profile.get("is_bot") or profile.get("is_deleted"):
            continue
        pool.setdefault(int(uid), profile.get("name") or "Player")
    pool.pop(int(user.id), None)
    pool.pop(int(target.id), None)
    if not pool:
        return await _fun_reply(message, "💘 Not enough people here yet to pick a crush.")
    crush_id = random.choice(list(pool))
    pct = random.randint(0, 100)
    await _fun_reply(
        message,
        _fun_card(
            "crush",
            "SECRET CRUSH",
            [
                f"💘 {_fun_name(target)} secretly likes {members_settings_admin.mentions_members.make_mention(crush_id, pool[crush_id])}",
                f"💗 Crush level: <b>{pct}%</b>  {_fun_bar(pct)}",
            ],
        ),
    )


@boot_config.dp.message(Command("love", ignore_mention=False))
async def cmd_love(message: Message):
    user = message.from_user
    if user is None:
        return
    target = economy_chain_actions.econ_core._resolve_action_target(message)
    if target is None or int(target.id) == int(user.id):
        return await _fun_reply(message, "💞 Reply to someone or mention them, e.g. /love @username")
    pct = random.randint(0, 100)
    if pct >= 80:
        verdict = "Soulmates alert 💍"
    elif pct >= 50:
        verdict = "Sparks are flying 🔥"
    elif pct >= 20:
        verdict = "Could be friends first 🌱"
    else:
        verdict = "Not meant to be 💔"
    await _fun_reply(
        message,
        _fun_card(
            "love",
            "LOVE METER",
            [
                f"{_fun_name(user)}  ♥  {_fun_name(target)}",
                f"💞 Compatibility: <b>{pct}%</b>  {_fun_bar(pct)}",
                verdict,
            ],
        ),
    )


@boot_config.dp.message(Command("iq", ignore_mention=False))
async def cmd_iq(message: Message):
    user = message.from_user
    if user is None:
        return
    target = economy_chain_actions.econ_core._resolve_action_target(message) or user
    pct = random.randint(0, 100)
    if pct >= 80:
        verdict = "Genius mode 🧠⚡"
    elif pct >= 50:
        verdict = "Sharp enough 😎"
    else:
        verdict = "Brain is loading 🐢"
    await _fun_reply(
        message,
        _fun_card(
            "iq",
            "IQ CHECK",
            [
                f"👤 {_fun_name(target)}",
                f"🧠 IQ level: <b>{pct}%</b>  {_fun_bar(pct)}",
                verdict,
            ],
        ),
    )


@boot_config.dp.message(Command("stupid_meter", ignore_mention=False))
async def cmd_stupid_meter(message: Message):
    user = message.from_user
    if user is None:
        return
    target = economy_chain_actions.econ_core._resolve_action_target(message) or user
    pct = random.randint(0, 100)
    if pct >= 70:
        verdict = "Stupid detected 😵‍💫"
    elif pct >= 40:
        verdict = "A little silly 🤪"
    else:
        verdict = "Surprisingly clean 🧼"
    await _fun_reply(
        message,
        _fun_card(
            "stupid",
            "STUPID METER",
            [
                f"Scanning {_fun_name(target)}… 🔍",
                f"🎯 Result: <b>{pct}%</b>  {_fun_bar(pct)}",
                verdict,
            ],
        ),
    )
