"""/ping and the system status card.

Part of bot/mikasa_parts/chat_party_games/ (one of several parts)."""

import logging
import os

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import store
from .. import callbacks_fun_meters
from ..lazy import LazyModule

main_database = LazyModule("bot.mikasa_parts", "main_database")


def _ping_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🏓 Ping", callback_data="ping_refresh", style="success")]]
    )


MONGODB_STORAGE_LIMIT_MB = int(os.getenv("MONGODB_STORAGE_LIMIT_MB", "512").strip() or "512")


def _sans(word: str) -> str:
    """Sans-serif letters, the same style as the other /ping lines."""
    out = []
    for ch in word:
        if "A" <= ch <= "Z":
            out.append(chr(0x1D5A0 + ord(ch) - ord("A")))
        elif "a" <= ch <= "z":
            out.append(chr(0x1D5BA + ord(ch) - ord("a")))
        else:
            out.append(ch)
    return "".join(out)


async def _storage_line() -> str:
    """Database data size, as a share of the plan limit (MONGODB_STORAGE_LIMIT_MB)."""
    label = _sans("Storage")
    if not main_database.DB_ENABLED or store.db() is None:
        return f"↬ {label} : local files only"
    try:
        stats = await store.db().command("dbStats")
        size = stats.get("dataSize", 0)
    except Exception:
        logging.warning("Could not read database size", exc_info=True)
        return f"↬ {label} : unavailable"
    used_mb = (size or 0) / 1048576
    pct = min(100.0, used_mb / MONGODB_STORAGE_LIMIT_MB * 100)
    return f"↬ {label} : {used_mb:.1f} / {MONGODB_STORAGE_LIMIT_MB} MB ({pct:.1f}%)"


async def _system_stats_text() -> str:
    return (await callbacks_fun_meters.menus_help._system_stats_base()) + "\n" + await _storage_line()


@boot_config.dp.message(Command("ping", ignore_mention=False))
async def cmd_ping(message: Message):
    # Stand-alone status card (same data as the panel Stats screen) with a single refresh button.
    await message.reply(await _system_stats_text(), parse_mode="HTML", reply_markup=_ping_keyboard())


@boot_config.dp.callback_query(F.data == "ping_refresh")
async def cb_ping_refresh(call: CallbackQuery):
    if call.message is None:
        return await call.answer()
    text = await _system_stats_text()
    try:
        await call.message.edit_text(text, parse_mode="HTML", reply_markup=_ping_keyboard())
    except Exception as exc:
        if "not modified" not in str(exc).lower():
            logging.warning("Could not refresh /ping card: %s", exc)
            return await call.answer("Could not refresh right now.", show_alert=True)
    await call.answer("System stats refreshed ✓")
