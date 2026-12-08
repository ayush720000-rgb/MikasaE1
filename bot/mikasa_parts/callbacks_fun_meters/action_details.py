"""Action detail cards and feature info buttons.

Part of bot/mikasa_parts/callbacks_fun_meters/ (one of several parts)."""

from aiogram import F
from aiogram.types import CallbackQuery

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start


ACTION_DETAILS = {
    "mod_ban": (
        "🔨",
        "ban",
        "Reply with <code>/ban</code>.\n\nPermanently bans a user or bot. They cannot rejoin until unbanned.\n\n⚠️ Needs: Ban Users permission",
    ),
    "mod_unban": (
        "✅",
        "unban",
        "Reply with <code>/unban</code>, or use it with a user ID.\n\nLets a banned user or bot join again.\n\n⚠️ Needs: Ban Users permission",
    ),
    "mod_kick": (
        "👢",
        "kick",
        "Reply with <code>/kick</code>.\n\nRemoves them without a ban. They can return with an invite link.\n\n⚠️ Needs: Ban Users permission",
    ),
    "mod_mute": (
        "🔇",
        "mute",
        "Reply with <code>/mute</code>.\n\nThey stay in the group but cannot send messages.\n\n⚠️ Needs: Restrict Members permission",
    ),
    "mod_unmute": (
        "🔊",
        "unmute",
        "Reply with <code>/unmute</code>.\n\nRestores the group's default messaging rights.\n\n⚠️ Needs: Restrict Members permission",
    ),
    "mod_purge": (
        "🗑",
        "purge",
        "Reply to the first message with <code>/purge</code>.\n\nDeletes every message from there down to the command. Use <code>/del</code> for a single message.\n\n⚠️ Needs: Delete Messages permission",
    ),
    "mod_unbanall": (
        "🚫",
        "unban all",
        "<code>/unbanall</code>\n\nLifts every ban Mikasa knows about.\n\n⚠️ Needs: Ban Users permission",
    ),
    "mod_zombies": (
        "🧟",
        "zombies",
        "<code>/zombies</code>\n\nChecks known members and removes deleted accounts. Members Mikasa has never seen can't be discovered through the Bot API.\n\n⚠️ Needs: Ban Users permission",
    ),
    "mod_promote": (
        "👑",
        "promote",
        "Reply with <code>/promote</code>.\n\nMakes the user an admin with full powers.\n\n⚠️ Needs: Promote Members permission",
    ),
    "mod_demote": (
        "📍",
        "demote",
        "Reply with <code>/demote</code>.\n\nRemoves all admin powers.\n\n⚠️ Needs: Promote Members permission",
    ),
    "mod_warn": (
        "⚠️",
        "warn",
        "Reply with <code>/warn</code>.\n\nThree warnings means an automatic ban.\n\n💡 Only group admins can warn.",
    ),
    "mod_unwarn": (
        "✨",
        "unwarn",
        "Reply with <code>/unwarn</code>.\n\nRemoves one warning.\n\n💡 Only group admins can use this.",
    ),
    "mod_kickall": (
        "💥",
        "ban all",
        "<code>/banall</code> or <code>/kickall</code>\n\nBans (or removes) the non-admin members Mikasa has tracked. Admins are skipped; bots are included.\n\n⚠️ Only a group admin or the bot owner can use this.\n⚠️ The Bot API can't list silent members.",
    ),
}


@boot_config.dp.callback_query(F.data.in_(ACTION_DETAILS.keys()))
async def cb_action_detail(call: CallbackQuery):
    emoji, name, body = ACTION_DETAILS[call.data]
    text = (
        f"{emoji} <b>{bits_storage.bits_config._small_caps(name)}</b>\n\n"
        f"<blockquote expandable>{members_settings_admin.admin_rights._sc_html(body)}</blockquote>\n\n"
        f"<i>{members_settings_admin.admin_rights._sc_html('Type the command in the chat.')} 🌸</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, keyboards_assets_start.keyboards.back_mod_btn())
    await call.answer()


# ════════════════════════════════════════════════════════════
#  CALLBACK — fun info buttons
# ════════════════════════════════════════════════════════════


@boot_config.dp.callback_query(F.data == "fun_ludo_info")
async def cb_fun_ludo_info(call: CallbackQuery):
    text = (
        "🔴 <b>ＬＵＤＯ ɢᴜɪᴅᴇ</b>\n\n"
        "<blockquote>"
        "✦ <b>ᴏᴘᴇɴ ɢᴀᴍᴇ</b>\n"
        "<code>/ludo</code> — Open Mikasa’s Ludo mini-app.\n\n"
        "➜ Tap <b>ᴏᴘᴇɴ ʟᴜᴅᴏ</b> on the message.\n"
        "➜ Follow the options shown inside the mini-app to create or join a game.\n\n"
        "※ Lobby and multiplayer options depend on the version of the Ludo mini-app."
        "</blockquote>\n\n"
        "<i>ᴛᴀᴘ ᴛʜᴇ ᴄᴏᴍᴍᴀɴᴅ ɪɴ ᴛʜᴇ ᴄʜᴀᴛ ᴛᴏ ᴏᴘᴇɴ ʟᴜᴅᴏ.</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, keyboards_assets_start.keyboards.back_fun_btn())
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_chess_info")
async def cb_fun_chess_info(call: CallbackQuery):
    text = (
        "🔵 <b>ＣＨＥＳＳ ɢᴜɪᴅᴇ</b>\n\n"
        "<blockquote>"
        "✦ <b>ᴄᴏᴍᴍᴀɴᴅ</b>\n"
        "<code>/chess</code> — Show the chess guide.\n\n"
        "♟ <b>ʜᴏᴡ ᴛᴏ ᴘʟᴀʏ</b>\n"
        "• Chess is played by two sides, White and Black.\n"
        "• Take turns moving one piece according to its legal moves.\n"
        "• Protect your king and try to checkmate the opponent.\n\n"
        "⚠️ The current MikasaBot ZIP does not contain a chess game website or chess engine yet, "
        "so this command is a guide only until that integration is added."
        "</blockquote>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, keyboards_assets_start.keyboards.back_fun_btn())
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_couple_info")
async def cb_fun_couple_info(call: CallbackQuery):
    text = (
        "💘 <b>Couple Command</b>\n\n"
        "<blockquote expandable>"
        "📌 Usage: <code>/couple</code>\n\n"
        "📝 Randomly selects two valid users from the active group members Mikasa has observed.\n\n"
        "✦ Bots and users who have left the group are skipped\n"
        "✦ Silent or never-seen members may not be discoverable through the Bot API\n"
        "✦ Both users are tagged with clickable mentions\n"
        "✦ Announces the pair with a cute image 🌸"
        "</blockquote>\n\n"
        "<i>Use the command in chat to get started.</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, keyboards_assets_start.keyboards.back_fun_btn())
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_search_info")
async def cb_fun_search_info(call: CallbackQuery):
    text = (
        "🔍 <b>Search Command</b>\n\n"
        "<blockquote expandable>"
        "📌 Usage: <code>/search &lt;question&gt;</code>\n\n"
        "📝 AI-powered search\n"
        "Ask a question to get a concise answer.\n\n"
        "💡 Reply to a message with <code>/search</code>\n"
        "to analyse both messages together."
        "</blockquote>\n\n"
        "<i>Use the command in chat to get started.</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, keyboards_assets_start.keyboards.back_fun_btn())
    await call.answer()


@boot_config.dp.callback_query(F.data == "fun_spam_info")
async def cb_fun_spam_info(call: CallbackQuery):
    text = (
        "💢 <b>Spam Command</b>\n\n"
        "<blockquote expandable>"
        "📌 Usage:\n"
        "<code>/spam 20</code> — 20 random stickers\n"
        "<code>/spam 20 text</code> — text 20 baar\n"
        "<code>/spam 10 hi @user</code> — tag ke saath\n\n"
        "📝 Max: 1000 spams\n"
        "✋ Anyone in this chat can use <code>/stop</code> to stop active spam or WordChain."
        "</blockquote>\n\n"
        "<i>Use the command in chat to get started.</i>"
    )
    await keyboards_assets_start.keyboards.edit_msg(call, text, keyboards_assets_start.keyboards.back_fun_btn())
    await call.answer()
