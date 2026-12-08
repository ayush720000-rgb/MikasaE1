"""Keyboards, the mod-command middleware and message editing helpers.

Part of bot/mikasa_parts/keyboards_assets_start/ (one of several parts)."""

from pathlib import Path
import logging

from aiogram import F, BaseMiddleware
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto, FSInputFile
from aiogram.types import MessageEntity

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from ..lazy import LazyModule

broadcast_massmod = LazyModule("bot.mikasa_parts", "broadcast_massmod")


# ════════════════════════════════════════════════════════════
#  KEYBOARD BUILDERS
# ════════════════════════════════════════════════════════════


def start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"💰 {bits_storage.bits_config._small_caps('Economy')}",
                    callback_data="cat_economy",
                    style="success",
                ),
                InlineKeyboardButton(
                    text=f"🎭 {bits_storage.bits_config._small_caps('Entertainment')}",
                    callback_data="cat_entertainment",
                    style="primary",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"🛡 {bits_storage.bits_config._small_caps('Moderation')}",
                    callback_data="cat_mod",
                    style="danger",
                ),
                InlineKeyboardButton(
                    text=f"⚙️ {bits_storage.bits_config._small_caps('Settings')}",
                    callback_data="cat_settings",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"📚 {bits_storage.bits_config._small_caps('Help')}",
                    callback_data="open_help",
                    style="primary",
                ),
            ],
        ]
    )


_DOT_MOD_COMMANDS = {
    "ban",
    "unban",
    "kick",
    "mute",
    "unmute",
    "dban",
    "sban",
    "tban",
    "dmute",
    "smute",
    "tmute",
    "dkick",
    "skick",
    "purge",
    "spurge",
    "del",
    "delete",
    "pin",
    "unpin",
    "unpinall",
    "promote",
    "demote",
    "warn",
    "unwarn",
    "banall",
    "kickall",
    "delall",
    "unbanall",
    "lockall",
    "unlockall",
    "zombies",
    "promoteall",
    "demoteall",
}


class DotModCommandMiddleware(BaseMiddleware):
    """Lets moderation and mass commands also be run with a dot: .ban, .del, .kick, .banall ..."""

    async def __call__(self, handler, event, data):
        text = getattr(event, "text", None) or ""
        if text.startswith(".") and len(text) > 1:
            head = text[1:].split()[0].split("@")[0].lower()
            if head in _DOT_MOD_COMMANDS:
                event = event.model_copy(
                    update={
                        "text": "/" + text[1:],
                        "entities": [MessageEntity(type="bot_command", offset=0, length=len(head) + 1)],
                    }
                )
        return await handler(event, data)


boot_config.dp.message.outer_middleware(DotModCommandMiddleware())


@boot_config.dp.callback_query(F.data.in_({"mod_groups", "mod_cmds"}))
async def cb_mod_old_entry(call: CallbackQuery):
    await edit_msg(
        call,
        broadcast_massmod.mod_menu._mod_section_text(),
        broadcast_massmod.mod_menu._mod_cat_kb("back_home"),
        photo=MODERATION_IMAGE,
    )
    await call.answer()


def entertainment_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎉 Fun", callback_data="cat_ent_fun", style="success"),
                InlineKeyboardButton(text="🎮 Games", callback_data="cat_ent_games", style="danger"),
            ],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="back_home", style="primary")],
        ]
    )


def entertainment_fun_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔍 Search", callback_data="fun_search_info", style="success"),
                InlineKeyboardButton(text="🎙 Say", callback_data="fun_say_info", style="success"),
            ],
            [
                InlineKeyboardButton(text="💘 Couple", callback_data="fun_couple_info", style="danger"),
                InlineKeyboardButton(text="💢 Spam", callback_data="fun_spam_info", style="danger"),
            ],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="cat_entertainment", style="primary")],
        ]
    )


def entertainment_games_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🧩 Puzzle", callback_data="fun_puzzle_info", style="primary"),
                InlineKeyboardButton(text="🟢 Ludo", callback_data="fun_ludo_info", style="success"),
            ],
            [
                InlineKeyboardButton(text="🔵 Chess", callback_data="fun_chess_info", style="primary"),
                InlineKeyboardButton(text="⭕ Tic-Tac-Toe", callback_data="xo_help", style="success"),
            ],
            [InlineKeyboardButton(text="🔴 4 Dots", callback_data="four_help", style="danger")],
            [InlineKeyboardButton(text="🃏 UNO", callback_data="fun_uno_info", style="success")],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="cat_entertainment", style="primary")],
        ]
    )


def leaderboard_scope_keyboard(
    category: str = "money",
    scope: str = "global",
    back_callback: str = "lb:categories",
) -> InlineKeyboardMarkup:
    """Leaderboard detail: Group/Global side by side, with Back to category picker."""
    category = category if category in bits_storage.leaderboard.LB_METRICS else "money"
    scope = scope if scope in {"global", "group"} else "global"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👥 Group" + (" ✓" if scope == "group" else ""),
                    callback_data=f"lb:{category}:group",
                    style="danger",
                ),
                InlineKeyboardButton(
                    text="Global 🌍" + (" ✓" if scope == "global" else ""),
                    callback_data=f"lb:{category}:global",
                    style="success",
                ),
            ],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="lb:categories", style="primary")],
        ]
    )


def leaderboard_category_keyboard(back_callback: str = "cat_economy") -> InlineKeyboardMarkup:
    """Category picker with one vertically stacked button per leaderboard."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💰 Money", callback_data="lb:money:global", style="success")],
            [InlineKeyboardButton(text="🔫 Kills", callback_data="lb:kills:global", style="danger")],
            [InlineKeyboardButton(text="✴️ Points", callback_data="lb:points:global", style="success")],
            [InlineKeyboardButton(text="⭐ XP", callback_data="lb:xp:global", style="danger")],
        ]
    )


def leaderboard_category_text() -> str:
    return "<blockquote>👑 <b>ᴍɪᴋᴀꜱᴀ ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ</b>\n━━━━━━━━━━━━━━━━━━\nChoose a ranking category:</blockquote>"


def settings_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    s = members_settings_admin.persona_prompts.get_settings(chat_id)
    mode = s["mode"]

    def mbtn(key, label):
        return InlineKeyboardButton(text=label + (" ✓" if mode == key else ""), callback_data=f"set_mode_{key}")

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"ℹ️ {bits_storage.bits_config._small_caps('About Mikasa')}",
                    callback_data="cat_about",
                    style="danger",
                )
            ],
            [InlineKeyboardButton(text="── 🎭 ᴘᴇʀꜱᴏɴᴀʟɪᴛʏ ──", callback_data="noop")],
            [
                mbtn("normal", f"🌸 {bits_storage.bits_config._small_caps('Normal')}"),
                mbtn("romantic", f"💘 {bits_storage.bits_config._small_caps('Romantic')}"),
                mbtn("rude", f"😈 {bits_storage.bits_config._small_caps('Rude')}"),
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Back",
                    callback_data="back_home",
                    style="primary",
                )
            ],
        ]
    )


def back_mod_btn() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ Back to Mod",
                    callback_data="cat_mod",
                    style="primary",
                )
            ]
        ]
    )


def back_fun_btn() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ Back to Entertainment",
                    callback_data="cat_entertainment",
                    style="primary",
                )
            ]
        ]
    )


# ════════════════════════════════════════════════════════════
#  SHARED CAPTION EDITOR (edit caption OR text gracefully)
# ════════════════════════════════════════════════════════════


def _strip_home_back(keyboard: InlineKeyboardMarkup) -> InlineKeyboardMarkup:
    """Drop the 'back to start menu' button (used on menus opened by a /command)."""
    rows = []
    for row in keyboard.inline_keyboard:
        kept = [b for b in row if b.callback_data != "back_home"]
        if kept:
            rows.append(kept)
    return InlineKeyboardMarkup(inline_keyboard=rows)


_PHOTO_IDS: dict[str, str] = {}  # local image path -> Telegram file_id, filled on first upload


def _photo_source(photo: Path):
    return _PHOTO_IDS.get(str(photo)) or FSInputFile(str(photo))


def _remember_photo(photo: Path, msg) -> None:
    if msg is not None and getattr(msg, "photo", None):
        _PHOTO_IDS.setdefault(str(photo), msg.photo[-1].file_id)


async def edit_msg(
    call: CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup,
    photo: Path | None = None,
):
    msg = call.message
    state = boot_config.navigation_message_context.get((msg.chat.id, msg.message_id), {}) if msg else {}
    if state.get("cmd_origin"):
        keyboard = boot_config._command_back_fix(keyboard, state)
    if photo is not None and msg is not None:
        if msg.photo:
            try:
                edited = await msg.edit_media(
                    media=InputMediaPhoto(
                        media=_photo_source(photo),
                        caption=text,
                        parse_mode="HTML",
                    ),
                    reply_markup=keyboard,
                )
            except TelegramBadRequest as exc:
                if "message is not modified" in str(exc).lower():
                    return msg
                logging.debug("Could not edit section image in place: %s", exc)
            else:
                _remember_photo(photo, edited)
                if call.from_user is not None:
                    boot_config.register_navigation_message(
                        msg,
                        call.from_user.id,
                        state.get("section") or "home",
                        parent=state.get("parent"),
                        root_parent=state.get("root_parent"),
                        cmd_origin=state.get("cmd_origin"),
                    )
                return msg
        try:
            sent = await boot_config.bot.send_photo(
                chat_id=msg.chat.id,
                photo=_photo_source(photo),
                caption=text,
                parse_mode="HTML",
                reply_markup=keyboard,
                message_thread_id=msg.message_thread_id,
            )
        except TelegramBadRequest:
            _PHOTO_IDS.pop(str(photo), None)  # cached id refused: upload the file once more
            sent = await boot_config.bot.send_photo(
                chat_id=msg.chat.id,
                photo=FSInputFile(str(photo)),
                caption=text,
                parse_mode="HTML",
                reply_markup=keyboard,
                message_thread_id=msg.message_thread_id,
            )
        _remember_photo(photo, sent)
        if call.from_user is not None:
            boot_config.register_navigation_message(
                sent,
                call.from_user.id,
                state.get("section") or "home",
                parent=state.get("parent"),
                root_parent=state.get("root_parent"),
                cmd_origin=state.get("cmd_origin"),
            )
        try:
            await msg.delete()
        except TelegramAPIError as exc:
            logging.debug("Could not replace old menu message: %s", exc)
        return sent
    try:
        await call.message.edit_caption(caption=text, parse_mode="HTML", reply_markup=keyboard)
    except TelegramBadRequest:
        await call.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)


# ════════════════════════════════════════════════════════════
#  ASSET PATHS — local files
# ════════════════════════════════════════════════════════════

# Resolve paths relative to this script's location
_BASE = Path(boot_config.BOT_DIR) / "assets"
SECTION_IMAGES = _BASE / "sections"
MODERATION_IMAGE = SECTION_IMAGES / "moderation.jpg"
