"""Main menus, about, settings and the moderator help.

Part of bot/mikasa_parts/callbacks_fun_meters/ (one of several parts)."""

from pathlib import Path
import importlib.util
import logging
import shutil
import time

from aiogram import F

from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start
from ..lazy import LazyModule

economy_chain_actions = LazyModule("bot.mikasa_parts", "economy_chain_actions")
broadcast_massmod = LazyModule("bot.mikasa_parts", "broadcast_massmod")


# ════════════════════════════════════════════════════════════
#  /mod shortcut
# ════════════════════════════════════════════════════════════


_DISK_ANCHOR = Path(__file__).resolve().anchor or "/"


@boot_config.dp.message(Command("mod", "moderation", ignore_mention=False))
async def cmd_mod(message: Message):
    actor = message.from_user
    if actor is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type in ("group", "supergroup"):
        if not boot_config.is_bot_owner_id(actor.id) and not await members_settings_admin.admin_rights.is_admin(
            message.chat.id, actor.id
        ):
            return await message.reply(members_settings_admin.admin_rights.NOT_ADMIN_TEXT, parse_mode="HTML")
    elif not boot_config.is_bot_owner_id(actor.id):
        return await message.reply(
            "❌ Open the moderation panel in a group where you are an admin, or ask the bot owner."
        )
    sent = await message.reply_photo(
        photo=FSInputFile(str(keyboards_assets_start.keyboards.MODERATION_IMAGE)),
        caption=broadcast_massmod.mod_menu._mod_section_text(),
        parse_mode="HTML",
        reply_markup=keyboards_assets_start.keyboards._strip_home_back(
            broadcast_massmod.mod_menu._mod_cat_kb("back_home")
        ),
    )
    boot_config.register_command_menu(
        message,
        sent,
        "moderation",
        parent="home",
        root_parent="home",
        cmd_origin="moderation",
    )


# ════════════════════════════════════════════════════════════
#  CALLBACKS — navigation
# ════════════════════════════════════════════════════════════


@boot_config.dp.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery):
    await call.answer()


@boot_config.dp.callback_query(F.data == "back_home")
async def cb_back_home(call: CallbackQuery):
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        keyboards_assets_start.tts_say.HOME_CAPTION,
        keyboards_assets_start.keyboards.start_keyboard(),
        photo=keyboards_assets_start.assets_welcome.HELP_IMAGE,
    )
    await call.answer()


@boot_config.dp.callback_query(F.data == "open_help")
async def cb_open_help(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    await call.answer()
    await keyboards_assets_start.start_help.send_help_message(call.message, call.from_user.id)


@boot_config.dp.callback_query(F.data == "cat_mod")
async def cb_cat_mod(call: CallbackQuery):
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        broadcast_massmod.mod_menu._mod_section_text(),
        broadcast_massmod.mod_menu._mod_cat_kb(boot_config.navigation_back_callback(call, "back_home")),
        photo=keyboards_assets_start.keyboards.MODERATION_IMAGE,
    )
    await call.answer()


@boot_config.dp.callback_query(F.data == "cat_economy")
async def cb_cat_economy(call: CallbackQuery):
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        economy_chain_actions.econ_menu.ECON_MENU_TEXT,
        economy_chain_actions.econ_menu.economy_menu_keyboard(),
        photo=keyboards_assets_start.assets_welcome.ECONOMY_IMAGE,
    )
    await call.answer()


def entertainment_menu_text() -> str:
    return (
        "🎭 <b>Entertainment</b>\n\n"
        "Masti, puzzles, romance, and AI search~ 💕\n\n"
        "🎉 <b>Fun</b> — couple, search, spam\n"
        "🎮 <b>Games</b> — puzzle, ludo, chess, tic-tac-toe, 4 dots\n\n"
        "Choose a section~ 💕"
    )


@boot_config.dp.message(Command("entertainment", ignore_mention=False))
async def cmd_entertainment(message: Message):
    sent = await message.reply_photo(
        photo=FSInputFile(str(keyboards_assets_start.assets_welcome.ENTERTAINMENT_IMAGE)),
        caption=entertainment_menu_text(),
        parse_mode="HTML",
        reply_markup=keyboards_assets_start.keyboards._strip_home_back(
            keyboards_assets_start.keyboards.entertainment_keyboard()
        ),
    )
    boot_config.register_command_menu(
        message,
        sent,
        "entertainment",
        parent="home",
        root_parent="home",
        cmd_origin="entertainment",
    )


@boot_config.dp.callback_query(F.data.in_({"cat_ent_fun", "cat_ent_games"}))
async def cb_cat_entertainment_sub(call: CallbackQuery):
    if call.data == "cat_ent_fun":
        text, kb = (
            "🎉 <b>Fun</b>\n\nTap a feature to open its guide~ 💕",
            keyboards_assets_start.keyboards.entertainment_fun_keyboard(),
        )
    else:
        text, kb = (
            "🎮 <b>Games</b>\n\nTap a game to open its guide~ 🎲",
            keyboards_assets_start.keyboards.entertainment_games_keyboard(),
        )
    await keyboards_assets_start.keyboards.edit_msg(
        call, text, kb, photo=keyboards_assets_start.assets_welcome.ENTERTAINMENT_IMAGE
    )
    await call.answer()


@boot_config.dp.callback_query(F.data.in_({"cat_fun", "cat_entertainment"}))
async def cb_cat_entertainment(call: CallbackQuery):
    text = entertainment_menu_text()
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        text,
        keyboards_assets_start.keyboards.entertainment_keyboard(),
        photo=keyboards_assets_start.assets_welcome.ENTERTAINMENT_IMAGE,
    )
    await call.answer()


def about_text() -> str:
    return (
        "🌸 <b>ＭＩＫＡＳＡ</b>\n"
        "<i>ᴄᴜᴛᴇ ᴀɪ · ɢʀᴏᴜᴘ ᴍᴀɴᴀɢᴇʀ</i>\n\n"
        "<blockquote>"
        "<b>✦ ᴡʜᴀᴛ ɪ ᴅᴏ</b>\n"
        "💞 Pick couples from real group members\n"
        "🌐 Chat in your preferred language\n"
        "🎭 Switch between Cute, Romantic, and Rude moods\n"
        "🛡 Help manage and moderate group chats"
        "</blockquote>\n\n"
        "<code>ᴀɪ</code>\n"
        "<i>ᴍᴀᴅᴇ ᴡɪᴛʜ ʟᴏᴠᴇ</i> 🌷"
    )


def about_keyboard(back_to_settings: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"👨‍💻 {bits_storage.bits_config._small_caps('Dev')}",
                url="https://t.me/Sexiest_Banda",
                style="danger",
            ),
            InlineKeyboardButton(
                text=f"🌐 {bits_storage.bits_config._small_caps('Website')}",
                url="https://knowaboutayush.netlify.app/",
                style="primary",
            ),
        ],
        [
            InlineKeyboardButton(
                text="🌐 Mikasa Website",
                url="https://mikasawebbot.netlify.app/",
                style="success",
            ),
        ],
    ]
    if back_to_settings:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⬅️ {bits_storage.bits_config._small_caps('Back to Settings')}",
                    callback_data="cat_settings",
                    style="primary",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


@boot_config.dp.message(Command("about", ignore_mention=False))
async def cmd_about(message: Message):
    sent = await message.reply(
        about_text(),
        parse_mode="HTML",
        reply_markup=about_keyboard(),
    )
    boot_config.register_command_menu(
        message,
        sent,
        "about",
        parent="settings",
        root_parent="home",
    )


@boot_config.dp.callback_query(F.data == "cat_about")
async def cb_about(call: CallbackQuery):
    await keyboards_assets_start.keyboards.edit_msg(call, about_text(), about_keyboard(back_to_settings=True))
    await call.answer()


# ════════════════════════════════════════════════════════════
#  CALLBACKS — settings
# ════════════════════════════════════════════════════════════


def settings_text(chat_id: int) -> str:
    s = members_settings_admin.persona_prompts.get_settings(chat_id)
    lang_label = "🇮🇳 Hinglish" if s["lang"] == "hinglish" else "🇬🇧 English"
    mode_label = members_settings_admin.persona_prompts.MODE_LABELS[s["mode"]]
    return (
        "⚙️ <b>ᴍɪᴋᴀꜱᴀ ꜱᴇᴛᴛɪɴɢꜱ</b>\n"
        "<i>ᴄʜᴏᴏꜱᴇ ʏᴏᴜʀ ᴄʜᴀᴛ ꜱᴛʏʟᴇ</i>\n\n"
        "<blockquote>"
        f"🌐 <b>ʟᴀɴɢᴜᴀɢᴇ</b>  {lang_label}\n"
        f"🎭 <b>ᴘᴇʀꜱᴏɴᴀʟɪᴛʏ</b>  {mode_label}"
        "</blockquote>\n"
        "<code>ᴘɪᴄᴋ ᴀ ꜱᴇᴛᴛɪɴɢ ᴛᴏ ᴄʜᴀɴɢᴇ ɪᴛ</code>"
    )


@boot_config.dp.callback_query(F.data == "cat_settings")
async def cb_cat_settings(call: CallbackQuery):
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        settings_text(call.message.chat.id),
        keyboards_assets_start.keyboards.settings_keyboard(call.message.chat.id),
        photo=keyboards_assets_start.assets_welcome.SETTINGS_IMAGE,
    )
    await call.answer()


async def _system_stats_base() -> str:
    # Gather each metric independently so unavailable system information never
    # prevents the rest of the status message from being shown.
    not_avl = "not avl."
    try:
        elapsed = max(0, int(time.monotonic() - boot_config.BOT_STARTED_AT))
        hours, remainder = divmod(elapsed, 3600)
        minutes, seconds = divmod(remainder, 60)
        uptime = f"{hours}ʜ:{minutes:02d}ᴍ:{seconds:02d}s"
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        uptime = not_avl

    ram = cpu = disk = not_avl
    try:
        import psutil

        ram = f"{psutil.virtual_memory().percent:.1f}%"
        cpu = f"{psutil.cpu_percent(interval=0.1):.1f}%"
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    if disk == not_avl:
        try:
            disk_usage = shutil.disk_usage(_DISK_ANCHOR)
            disk = f"{(disk_usage.used / disk_usage.total * 100):.1f}%" if disk_usage.total else not_avl
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)

    try:
        py_tgcalls = (
            "available"
            if any(importlib.util.find_spec(module) is not None for module in ("pytgcalls", "py_tgcalls"))
            else not_avl
        )
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        py_tgcalls = not_avl

    try:
        ping_started = time.perf_counter()
        await boot_config._bot_me()
        api_ping = f"{(time.perf_counter() - ping_started) * 1000:.3f}ᴍs"
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        api_ping = not_avl

    stats_text = (
        "@Ig_MikasaBot♪ <b>𝖲𝗒𝗌𝗍𝖾𝗆 𝖲𝗍𝖺𝗍𝗌 :</b>\n\n"
        f"↬ 𝖴𝗉𝖳𝗂𝗆𝖾 : {uptime}\n"
        f"↬ 𝖱𝖠𝖬 : {ram}\n"
        f"↬ 𝖢𝖯𝖴 : {cpu}\n"
        f"↬ 𝖣𝗂𝗌𝗄 : {disk}\n"
        f"↬ 𝖯𝗒-𝖳𝗀𝖼𝖺𝗅𝗅𝗌 : {py_tgcalls}\n"
        f"↬ 𝖳𝖾𝗅𝖾𝗀𝗋𝖺𝗆 𝖠𝖯𝖨 𝖯𝗂𝗇𝗀 : {api_ping}"
    )
    return stats_text


@boot_config.dp.message(Command("settings", ignore_mention=False))
async def cmd_settings(message: Message):
    sent = await message.reply_photo(
        photo=FSInputFile(str(keyboards_assets_start.assets_welcome.SETTINGS_IMAGE)),
        caption=settings_text(message.chat.id),
        parse_mode="HTML",
        reply_markup=keyboards_assets_start.keyboards._strip_home_back(
            keyboards_assets_start.keyboards.settings_keyboard(message.chat.id)
        ),
    )
    boot_config.register_command_menu(
        message,
        sent,
        "settings",
        parent="home",
        root_parent="home",
        cmd_origin="settings",
    )


@boot_config.dp.callback_query(F.data.startswith("set_lang_"))
async def cb_set_lang(call: CallbackQuery):
    lang = call.data.replace("set_lang_", "")
    members_settings_admin.persona_prompts.get_settings(call.message.chat.id)["lang"] = lang
    label = "🇮🇳 Hinglish" if lang == "hinglish" else "🇬🇧 English"
    await call.answer(f"Language → {label} ✓")
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        settings_text(call.message.chat.id),
        keyboards_assets_start.keyboards.settings_keyboard(call.message.chat.id),
    )


@boot_config.dp.callback_query(F.data.startswith("set_mode_"))
async def cb_set_mode(call: CallbackQuery):
    mode = call.data.replace("set_mode_", "")
    if mode == "cute":  # button from an older settings message
        mode = "normal"
    if mode not in members_settings_admin.persona_prompts.PERSONALITY_MODES:
        return await call.answer("Unknown mode.", show_alert=True)
    # Only the mode flag changes here; chat_history (her memory) is deliberately left untouched.
    members_settings_admin.persona_prompts.get_settings(call.message.chat.id)["mode"] = mode
    members_settings_admin.mentions_members._save_chat_mode(call.message.chat.id, mode)
    await call.answer(f"Mode → {members_settings_admin.persona_prompts.MODE_LABELS[mode]} ✓")
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        settings_text(call.message.chat.id),
        keyboards_assets_start.keyboards.settings_keyboard(call.message.chat.id),
    )


# ════════════════════════════════════════════════════════════
#  CALLBACK — mod help + action details
# ════════════════════════════════════════════════════════════


def _mod_help_item(emoji: str, name: str, body: str) -> str:
    return (
        f"{emoji} <b>{bits_storage.bits_config._small_caps(name)}</b>\n"
        f"<blockquote expandable>{members_settings_admin.admin_rights._sc_html(body)}</blockquote>"
    )


@boot_config.dp.callback_query(F.data.startswith("mod_cat:"))
async def cb_mod_category(call: CallbackQuery):
    try:
        index = int(call.data.split(":", 1)[1])
        if not 0 <= index < len(broadcast_massmod.mod_menu.MOD_COMMAND_CATEGORIES):
            raise ValueError
    except ValueError:
        return await call.answer("Unknown category.", show_alert=True)
    await keyboards_assets_start.keyboards.edit_msg(
        call,
        broadcast_massmod.mod_menu._mod_cat_html(index),
        broadcast_massmod.mod_menu._mod_cat_kb("cat_mod"),
        photo=keyboards_assets_start.keyboards.MODERATION_IMAGE,
    )
    await call.answer()


@boot_config.dp.callback_query(F.data == "mod_help")
async def cb_mod_help(call: CallbackQuery):
    items = (
        ("🔨", "ban", "Reply to a user or bot with <code>/ban</code>. Permanent ban until you unban them."),
        (
            "✅",
            "unban",
            "Reply with <code>/unban</code>, or use <code>/unban</code> with a user ID or known @username.",
        ),
        ("👢", "kick", "Reply with <code>/kick</code>. Removes them, but they can rejoin."),
        ("🔇", "mute", "Reply with <code>/mute</code>. They stay in the group but cannot send messages."),
        ("🔊", "unmute", "Reply with <code>/unmute</code>. Restores their messaging rights."),
        (
            "🗑",
            "delete",
            "Reply with <code>/del</code> to delete one message, or <code>/purge</code> on the first message to delete everything below it.",
        ),
        ("🚫", "unban all", "<code>/unbanall</code> lifts every ban Mikasa knows about."),
        ("🧟", "zombies", "<code>/zombies</code> finds and removes deleted accounts among known members."),
        ("👑", "promote", "Reply with <code>/promote</code> to make someone an admin."),
        ("📍", "demote", "Reply with <code>/demote</code> to remove admin powers."),
        ("⚠️", "warn", "Reply with <code>/warn</code>. Three warnings means an automatic ban."),
        ("✨", "unwarn", "Reply with <code>/unwarn</code> to remove one warning."),
    )
    text = (
        f"📖 <b>{bits_storage.bits_config._small_caps('moderation guide')}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n" + "\n\n".join(_mod_help_item(*item) for item in items) + "\n\n━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>🤖 {members_settings_admin.admin_rights._sc_html('Every command also works on bots and deleted accounts, by reply, user ID or @username.')}</i>\n"
        f"<i>💡 {members_settings_admin.admin_rights._sc_html('I need to be an admin with the matching rights to take action.')}</i>"
    )
    await broadcast_massmod.mod_menu._mod_photo_view(call, text, broadcast_massmod.mod_menu._mod_cat_kb("cat_mod"))
    await call.answer()
