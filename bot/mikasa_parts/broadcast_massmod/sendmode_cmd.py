"""/sendmode: choose whether broadcasts go out anonymously or show the sender's name.

Part of bot/mikasa_parts/broadcast_massmod/ (one of several parts).
"""

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import couple_search_moderation
from .. import panel_core
from . import broadcast_send
from . import send_mode


_CALLBACKS = {"sm:anon": "anonymous", "sm:vis": "visible"}


def _card() -> str:
    mode = send_mode.current_mode()
    return couple_search_moderation._mod_card(
        "📨",
        "send mode",
        [("🎭", "current", f"<b>{send_mode.MODE_LABELS[mode]}</b>")],
        "Anonymous: no sender name.\nVisible: shows who sent it, as a forward or as ~ name.",
    )


def _keyboard() -> InlineKeyboardMarkup:
    current = send_mode.current_mode()

    def label(mode: str, text: str) -> str:
        return ("✅ " if mode == current else "") + text

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=label("anonymous", "🕶 Anonymous"), callback_data="sm:anon", style="primary"),
                InlineKeyboardButton(text=label("visible", "👤 Visible"), callback_data="sm:vis", style="success"),
            ]
        ]
    )


@boot_config.dp.message(Command("sendmode", ignore_mention=False))
async def cmd_sendmode(message: Message):
    if not await broadcast_send._broadcast_gate(message):
        return
    await message.reply(_card(), parse_mode="HTML", reply_markup=_keyboard())


@boot_config.dp.callback_query(F.data.in_(set(_CALLBACKS)))
async def cb_sendmode(call: CallbackQuery):
    if not await panel_core._panel_guard(call):
        return
    if not panel_core._mod_has(call.from_user.id, "broadcast"):
        return await call.answer("Broadcast permission needed.", show_alert=True)
    mode = _CALLBACKS[call.data]
    send_mode.set_mode(mode)
    await call.answer(f"{send_mode.MODE_LABELS[mode]} ✓")
    await panel_core._pn_edit(call.message, _card(), parse_mode="HTML", reply_markup=_keyboard())
