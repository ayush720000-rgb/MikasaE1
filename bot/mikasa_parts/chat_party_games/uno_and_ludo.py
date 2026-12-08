"""UNO and Ludo commands.

Part of bot/mikasa_parts/chat_party_games/ (one of several parts)."""

from pathlib import Path
import time

from aiogram import F
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

from .. import boot_config
from .. import style
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start
from .. import games_menu_hush


# ── UNO (partner bot @UNO_MikasaBot) ─────────────────────────────────────────
UNO_BOT_USERNAME = "UNO_MikasaBot"
UNO_IMAGE = keyboards_assets_start.keyboards._BASE / "uno_mikasa.jpg"
_uno_status_cache: dict[int, tuple[float, bool]] = {}


async def _uno_in_chat(chat_id: int) -> bool:
    """Is @UNO_MikasaBot a member of this group right now? Checked live, cached for 60 seconds."""
    cached = _uno_status_cache.get(chat_id)
    if cached and time.time() - cached[0] < 60:
        return cached[1]
    uno_id = next(
        (
            int(uid)
            for uid, info in members_settings_admin.mod_target.seen_bots.get(chat_id, {}).items()
            if (info.get("username") or "").lower() == UNO_BOT_USERNAME.lower()
        ),
        None,
    )
    present = False
    if uno_id is not None:
        try:
            member = await boot_config.bot.get_chat_member(chat_id, uno_id)
            present = member.status in ("member", "administrator", "creator", "restricted")
            if not present:
                members_settings_admin.mod_target.seen_bots.get(chat_id, {}).pop(
                    uno_id, None
                )  # it was removed from the group
        except TelegramAPIError:
            present = False  # transient error: don't forget it
    _uno_status_cache[chat_id] = (time.time(), present)
    return present


def _uno_caption(present: bool) -> str:
    sc = bits_storage.bits_config._small_caps
    if present:
        return (
            "<blockquote>🃏 <b>"
            + sc("uno with mikasa")
            + "</b>\n"
            + "• "
            + sc("my sister is here and ready")
            + " @"
            + UNO_BOT_USERNAME
            + "\n"
            + "• "
            + sc("tap the button to start a game")
            + "</blockquote>"
        )
    return (
        "<blockquote>🃏 <b>"
        + sc("uno with mikasa")
        + "</b>\n"
        + "• "
        + sc("add my sister")
        + " @"
        + UNO_BOT_USERNAME
        + " "
        + sc("to play uno with friends")
        + "\n"
        + "• "
        + sc("then tap the button to start")
        + "</blockquote>"
    )


def _uno_keyboard(present: bool) -> InlineKeyboardMarkup:
    """One link button. The deep link adds @UNO_MikasaBot to the chosen group with the payload "new",
    which the UNO bot must read to start a game. No inline mode is needed, so guest mode stays on."""
    label = "🃏 ꜱᴛᴀʀᴛ ᴜɴᴏ" if present else "➕ ᴀᴅᴅ ᴜɴᴏ ʙᴏᴛ"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=label, url=f"https://t.me/{UNO_BOT_USERNAME}?startgroup=new", style="success"
                ),
            ]
        ]
    )


@boot_config.dp.message(Command("uno", ignore_mention=False))
async def cmd_uno(message: Message):
    if message.from_user is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note("🃏", "Use /uno in a group to play with friends."),
            parse_mode="HTML",
        )
    present = await _uno_in_chat(message.chat.id)
    kwargs = dict(caption=_uno_caption(present), parse_mode="HTML", reply_markup=_uno_keyboard(present))
    try:
        sent = await message.reply_photo(photo=keyboards_assets_start.keyboards._photo_source(UNO_IMAGE), **kwargs)
    except TelegramBadRequest:
        keyboards_assets_start.keyboards._PHOTO_IDS.pop(str(UNO_IMAGE), None)
        sent = await message.reply_photo(photo=FSInputFile(str(UNO_IMAGE)), **kwargs)
    keyboards_assets_start.keyboards._remember_photo(UNO_IMAGE, sent)


@boot_config.dp.callback_query(F.data == "fun_uno_info")
async def cb_fun_uno_info(call: CallbackQuery):
    chat = call.message.chat if call.message else None
    present = bool(chat and chat.type in ("group", "supergroup") and await _uno_in_chat(chat.id))
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            _uno_keyboard(present).inline_keyboard[0],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="cat_ent_games", style="primary")],
        ]
    )
    await keyboards_assets_start.keyboards.edit_msg(
        call, games_menu_hush.games_menu.game_guide_text("uno"), kb, photo=UNO_IMAGE
    )
    await call.answer()


@boot_config.dp.message(Command("ludo", "lodu", ignore_mention=False))
async def cmd_ludo(message: Message):
    url = "http://t.me/Ig_MikasaBot/ludo"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎲 ᴏᴘᴇɴ ʟᴜᴅᴏ", url=url, style=style.LUDO_BUTTON_STYLE)]])
    photo = FSInputFile(Path(boot_config.BOT_DIR) / "assets" / "ludo_mikasa.jpg")
    await message.reply_photo(
        photo=photo,
        caption=style.blockquote(
            style.game_card(
                "🎲 ʟᴜᴅᴏ × ᴍɪᴋᴀꜱᴀ",
                ["♟ ᴘʟᴀʏ ᴡɪᴛʜ ғʀɪᴇɴᴅs", "☁️ ᴄʜɪʟʟ ᴡɪᴛʜ ʏᴏᴜʀ ᴄʀᴇᴡ", "🎲 ᴏɴᴇ ʀᴏʟʟ ᴄᴀɴ ᴄʜᴀɴɢᴇ ᴛʜᴇ ɢᴀᴍᴇ"],
                "ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴏᴘᴇɴ ʟᴜᴅᴏ\nɪɴ ᴛᴇʟᴇɢʀᴀᴍ ᴀɴᴅ ᴊᴏɪɴ ᴛʜᴇ ғᴜɴ. ♡",
            )
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )
