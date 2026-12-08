"""Economy commands: /tr, /cleardb, /forget, /stats, leaderboard, shop and gifts.

Part of bot/mikasa_parts/economy_chain_actions/ (one of several parts)."""

from types import SimpleNamespace
import html
import logging
import re
import secrets
import time

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

from .. import boot_config
from .. import store
from .. import member_store
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start
from .. import callbacks_fun_meters
from ..lazy import LazyModule

couple_search_moderation = LazyModule("bot.mikasa_parts", "couple_search_moderation")
spaces_registry = LazyModule("bot.mikasa_parts", "spaces_registry")
panel_core = LazyModule("bot.mikasa_parts", "panel_core")
main_database = LazyModule("bot.mikasa_parts", "main_database")


# ════════════════════════════════════════════════════════════
#  /tr — translation with Groq. Reply to a message, or /tr <text>. Optional language: /tr hindi
# ════════════════════════════════════════════════════════════
TR_LANGUAGES = {
    "english": "English",
    "en": "English",
    "hindi": "Hindi",
    "hi": "Hindi",
    "urdu": "Urdu",
    "ur": "Urdu",
    "spanish": "Spanish",
    "es": "Spanish",
    "french": "French",
    "fr": "French",
    "german": "German",
    "de": "German",
    "arabic": "Arabic",
    "ar": "Arabic",
    "bengali": "Bengali",
    "bn": "Bengali",
    "tamil": "Tamil",
    "ta": "Tamil",
    "telugu": "Telugu",
    "te": "Telugu",
    "marathi": "Marathi",
    "mr": "Marathi",
    "gujarati": "Gujarati",
    "gu": "Gujarati",
    "punjabi": "Punjabi",
    "pa": "Punjabi",
    "nepali": "Nepali",
    "ne": "Nepali",
    "japanese": "Japanese",
    "ja": "Japanese",
    "korean": "Korean",
    "ko": "Korean",
    "chinese": "Chinese",
    "zh": "Chinese",
    "russian": "Russian",
    "ru": "Russian",
    "portuguese": "Portuguese",
    "pt": "Portuguese",
    "italian": "Italian",
    "it": "Italian",
    "turkish": "Turkish",
    "tr-lang": "Turkish",
    "indonesian": "Indonesian",
    "vietnamese": "Vietnamese",
    "thai": "Thai",
    "persian": "Persian",
    "malayalam": "Malayalam",
    "kannada": "Kannada",
}
TR_MAX_CHARS = 1500


@boot_config.dp.message(Command("tr", ignore_mention=False))
async def cmd_tr(message: Message):
    rest = (message.text or "").split(maxsplit=1)
    rest = rest[1] if len(rest) > 1 else ""
    first, _, tail = rest.strip().partition(" ")
    language = TR_LANGUAGES.get(first.casefold())
    if language:
        target, inline_text = language, tail.strip()
    else:
        target, inline_text = "English", rest.strip()

    reply = message.reply_to_message
    source = ""
    if reply is not None and (reply.text or reply.caption):
        source = reply.text or reply.caption
    elif inline_text:
        source = inline_text
    if not source:
        return await callbacks_fun_meters.fun_meters._fun_reply(
            message,
            callbacks_fun_meters.fun_meters._fun_card(
                "iq",
                "TRANSLATE",
                [
                    "Reply to a message with <code>/tr</code>, or type <code>/tr your text</code>.",
                    "Add a language: <code>/tr hindi</code> or <code>/tr spanish your text</code>.",
                ],
            ),
        )
    if len(source) > TR_MAX_CHARS:
        return await callbacks_fun_meters.fun_meters._fun_reply(
            message, f"🌐 That's too long to translate. Keep it under {TR_MAX_CHARS} characters."
        )

    try:
        res = await boot_config.groq_client.chat.completions.create(
            model=boot_config.GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are a precise translator. Translate the user's text into {target}. "
                        "Translate faithfully and word for word where the grammar allows, keeping the exact meaning, "
                        "tone, names, numbers and emojis. Output only the translation, with no notes, labels or quotes."
                    ),
                },
                {"role": "user", "content": source},
            ],
            temperature=0.2,
            max_tokens=700,
        )
        translated = (res.choices[0].message.content or "").strip()
    except Exception:
        logging.warning("Translation failed", exc_info=True)
        translated = ""
    if not translated:
        return await callbacks_fun_meters.fun_meters._fun_reply(
            message, "🌐 Translation isn't available right now. Try again in a moment."
        )
    await callbacks_fun_meters.fun_meters._fun_reply(
        message,
        (
            f"<blockquote>🌐 <b>{bits_storage.bits_config._small_caps('translation')}</b> · <b>{target}</b>\n\n"
            f"{html.escape(translated)}</blockquote>"
        ),
    )


pending_cleardb: dict[str, float] = {}
CLEARDB_CONFIRM_TTL = 300


@boot_config.dp.message(Command("cleardb", ignore_mention=False))
async def cmd_cleardb(message: Message):
    """Owner only, in DM: empty the MongoDB collections after a confirmation."""
    if message.chat.type != "private":
        if await panel_core._is_panel_staff(message):
            return await message.reply(
                members_settings_admin.admin_rights._mod_note("🔒", "Use /cleardb in my DM."), parse_mode="HTML"
            )
        return
    if not panel_core._panel_allowed(message.from_user):
        return
    if not main_database.DB_ENABLED or store.db() is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", "No database is connected, so there is nothing to clear."
            ),
            parse_mode="HTML",
        )
    now = time.time()
    for key in [k for k, v in pending_cleardb.items() if now - v > CLEARDB_CONFIRM_TTL]:
        pending_cleardb.pop(key, None)
    token = secrets.token_hex(6)
    pending_cleardb[token] = now
    await message.reply(
        couple_search_moderation._mod_card(
            "🗑",
            "clear database",
            [
                ("🗄", "database", "MongoDB"),
                (
                    "⚠️",
                    "removes",
                    "all data in MongoDB: Bits, members, groups, DM users, settings, owners, mods, permissions, bans and chat memory",
                ),
                ("🔐", "kept", "the primary owner from the environment variable"),
            ],
            "This can't be undone. Restart the bot right after clearing.",
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Clear database", callback_data=f"cleardb:go:{token}", style="danger"),
                    InlineKeyboardButton(text="❌ Cancel", callback_data=f"cleardb:no:{token}", style="primary"),
                ]
            ]
        ),
    )


async def _clear_database() -> None:
    """Empty the database tables, then reset the RAM copies so nothing is written back."""
    async with bits_storage.bits_config.bits_lock:
        database = store.db()
        if database is not None:
            await database[store.BITS_COLLECTION].delete_many({})
        bits_storage.bits_io._BITS_ROWS.clear()
        bits_storage.bits_io._bits_dirty.clear()
        bits_storage.bits_io._bits_gone.clear()
        await store.wipe()  # the kv_store documents and the JSON files
        await member_store.wipe()  # the mikasa_members documents and their RAM copy
        spaces_registry._forget_all_ram()


@boot_config.dp.callback_query(F.data.startswith("cleardb:"))
async def cb_cleardb(call: CallbackQuery):
    if call.from_user is None or not panel_core._panel_allowed(call.from_user):
        return await call.answer("Owner only.", show_alert=True)
    try:
        _, action, token = call.data.split(":")
    except ValueError:
        return await call.answer("Invalid request.", show_alert=True)
    started = pending_cleardb.pop(token, None)
    if started is None or time.time() - started > CLEARDB_CONFIRM_TTL:
        return await call.answer("This request expired. Send /cleardb again.", show_alert=True)
    if action == "no":
        await call.answer("Cancelled.")
        return await panel_core._pn_edit(
            call.message,
            couple_search_moderation._mod_card("❌", "cancelled", [("✅", "status", "nothing was cleared")]),
            parse_mode="HTML",
        )
    if action != "go":
        return await call.answer("Invalid request.", show_alert=True)
    await call.answer("Clearing…")
    try:
        await _clear_database()
    except Exception:
        logging.exception("/cleardb failed")
        return await panel_core._pn_edit(
            call.message,
            couple_search_moderation._mod_card(
                "❌", "not cleared", [("⚠️", "status", "the database was not changed; see the logs")]
            ),
            parse_mode="HTML",
        )
    await panel_core._pn_edit(
        call.message,
        couple_search_moderation._mod_card(
            "🗑", "database cleared", [("✅", "status", "tables emptied")], "Restart the bot now so memory starts empty."
        ),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("forget", "forgot", ignore_mention=False))
async def cmd_forget(message: Message):
    """Owner only: clear everything in Render's RAM, after a confirmation. MongoDB is not touched."""
    if message.from_user is None or not panel_core._panel_allowed(message.from_user):
        return
    uid = int(message.from_user.id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Yes, forget", callback_data=f"forget:yes:{uid}", style="danger"),
                InlineKeyboardButton(text="❌ Cancel", callback_data=f"forget:no:{uid}", style="primary"),
            ]
        ]
    )
    await message.reply(
        "🧠 <b>Clear Render's RAM?</b>\n"
        "This empties everything Mikasa holds in memory across all groups and DMs. "
        "MongoDB keeps its data and it loads back on the next restart.",
        parse_mode="HTML",
        reply_markup=kb,
    )


@boot_config.dp.callback_query(F.data.startswith("forget:"))
async def cb_forget(call: CallbackQuery):
    parts = (call.data or "").split(":")
    try:
        if parts[1] == "no":
            if int(parts[2]) != int(call.from_user.id):
                return await call.answer("Only the person who asked can answer this.", show_alert=True)
            await call.message.edit_text("🧠 Okay, I'll remember everything 😌")
            return await call.answer()
        uid = int(parts[2])
    except (IndexError, ValueError):
        return await call.answer("Invalid request.", show_alert=True)
    if call.from_user is None or int(call.from_user.id) != uid or not panel_core._panel_allowed(call.from_user):
        return await call.answer("Only the owner can clear Render's RAM.", show_alert=True)
    spaces_registry._forget_all_ram()
    await call.message.edit_text("🧠 Done. Render's RAM is cleared. MongoDB data loads back on the next restart.")
    await call.answer("Forgotten ✓")


@boot_config.dp.message(Command("stats", ignore_mention=False))
async def cmd_stats(message: Message):
    target = message.reply_to_message.from_user if message.reply_to_message is not None else message.from_user
    if target is None or getattr(target, "is_bot", False):
        return await message.reply("Reply to a real player or use /stats for your own profile.")
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, target)
        bits_storage.bits_io._save_bits(data)
        profiles, ranks, overall = bits_storage.profiles_ids._overall_rankings(data)
    user_id = int(target.id)
    username = str(profile.get("username") or "").strip().lstrip("@")
    display_name = str(profile.get("name", target.full_name or "Player"))
    identity = f"{display_name} · @{username}" if username else display_name
    # Profile card: identity and leaderboard ranks only.
    safe_identity = html.escape(identity)
    body = [
        "<b>👤 ᴘʟᴀʏᴇʀ ᴘʀᴏꜰɪʟᴇ</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"{safe_identity}",
        f"🆔 {user_id}",
        "━━━━━━━━━━━━━━━━━━",
        "📊 <b>ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ ʀᴀɴᴋꜱ</b>",
    ]
    for metric in bits_storage.leaderboard.LB_METRICS:
        info = bits_storage.leaderboard._lb_rank(data, None, user_id, "global", metric)
        icon, title = bits_storage.leaderboard.LB_META[metric][2], bits_storage.leaderboard.LB_META[metric][3]
        earned = (
            metric == "money"
            or bits_storage.bits_config._safe_int(profile.get(bits_storage.leaderboard.LB_META[metric][0], 0)) > 0
        )
        body.append(
            f"{icon} {title}: <b>#{info['viewer_rank']}</b>"
            if info["viewer_rank"] is not None and earned
            else f"{icon} {title}: <b>—</b>"
        )
    body.extend(
        ["━━━━━━━━━━━━━━━━━━", f"⚔️ ᴋɪʟʟꜱ: <b>{bits_storage.bits_config._safe_int(profile.get('kills', 0)):,}</b>"]
    )
    await message.reply("<blockquote>" + "\n".join(body) + "</blockquote>", parse_mode="HTML")


@boot_config.dp.message(Command("leaderboard", ignore_mention=False))
async def cmd_bits_leaderboard(message: Message):
    if message.from_user is None:
        return
    boot_config._spawn(keyboards_assets_start.start_help._big_reaction(message, "🎉"))
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        bits_storage.bits_io._bits_profile(data, message.from_user)
        bits_storage.bits_io._save_bits(data)
    sent = await keyboards_assets_start.leaderboard_card._send_leaderboard_photo(
        message.chat.id,
        keyboards_assets_start.keyboards.leaderboard_category_text(),
        keyboards_assets_start.keyboards.leaderboard_category_keyboard(),
        reply_to_message_id=message.message_id,
    )
    keyboards_assets_start.leaderboard_card._lb_remember(sent, message.message_id)
    boot_config.register_command_menu(
        message,
        sent,
        "leaderboard_categories",
        parent="economy",
        root_parent="economy",
        cmd_origin="leaderboard",
    )


@boot_config.dp.message(Command("shop", ignore_mention=False))
async def cmd_bits_shop(message: Message):
    await message.reply_photo(
        photo=FSInputFile(str(keyboards_assets_start.assets_welcome.SHOP_IMAGE)),
        caption=bits_storage.leaderboard._shop_text(),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("buy", ignore_mention=False))
async def cmd_bits_buy(message: Message):
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 2:
        return await message.reply("Usage: <code>/buy teddy</code>", parse_mode="HTML")
    item_key = parts[1].lower()
    item = bits_storage.bits_config.SHOP_ITEMS.get(item_key)
    if item is None:
        return await message.reply("⚠️ That item isn't in the shop. Use /shop.")
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, message.from_user)
        if profile["balance"] < item["price"]:
            return await message.reply(
                f"⚠️ You need <code>{item['price']} $Bits</code>; you have <code>{profile['balance']}</code>.",
                parse_mode="HTML",
            )
        profile["balance"] -= item["price"]
        bits_storage.bits_io._award_xp(profile, bits_storage.bits_io._xp_for_value(item["price"]))
        profile["inventory"][item_key] = int(profile["inventory"].get(item_key, 0)) + 1
        bits_storage.bits_io._save_bits(data)
        balance = profile["balance"]
    await message.reply(
        f"<b>✅ Purchased {item['emoji']} {item_key.capitalize()}!</b>\n"
        f"<blockquote>Remaining: <code>{balance} $Bits</code></blockquote>",
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("inventory", ignore_mention=False))
async def cmd_bits_inventory(message: Message):
    if message.from_user is None:
        return
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, message.from_user)
        bits_storage.bits_io._save_bits(data)
        inventory = dict(profile["inventory"])
        balance = max(0, bits_storage.bits_config._safe_int(profile.get("balance", 0)))
    name = _player_label(message.from_user, profile)
    lines = [
        f"🎒 {name}'s ɪɴᴠᴇɴᴛᴏʀʏ",
        f"💰 ʙᴀʟᴀɴᴄᴇ ┊ ${balance}",
    ]
    if not inventory:
        lines.append("📦 ʏᴏᴜʀ ɪɴᴠᴇɴᴛᴏʀʏ ɪs ᴇᴍᴘᴛʏ!")
    else:
        lines.append("📦 ɪᴛᴇᴍs:")
        for item_key, count in sorted(inventory.items()):
            if bits_storage.bits_config._safe_int(count) > 0:
                item_name = html.escape(bits_storage.bits_config._small_caps(str(item_key).replace("_", " ")))
                lines.append(f"{item_name} ┊ x{bits_storage.bits_config._safe_int(count)}")
    await message.reply("\n".join(lines), parse_mode="HTML")


@boot_config.dp.message(Command("gift", ignore_mention=False))
async def cmd_bits_gift(message: Message):
    sender = message.from_user
    if sender is None:
        return
    receiver = _resolve_action_target(message)
    if receiver is None:
        return await message.reply(MISSING_ACTION_TARGET)
    if getattr(receiver, "is_bot", False):
        return await message.reply("🤖 ʏᴏᴜ ᴄᴀɴ'ᴛ ɢɪꜰᴛ ɪᴛᴇᴍs ᴛᴏ ᴀ ʙᴏᴛ!")
    if _is_unavailable_player(receiver):
        return await message.reply("⚠️ ᴘʟᴇᴀsᴇ ᴄʜᴏᴏsᴇ ᴀ ᴠᴀʟɪᴅ ᴘʟᴀʏᴇʀ!")
    if receiver.id == message.from_user.id:
        return await message.reply("❌ ʏᴏᴜ ᴄᴀɴ'ᴛ ɢɪꜰᴛ ɪᴛᴇᴍs ᴛᴏ ʏᴏᴜʀsᴇʟꜰ!")
    tokens = _command_argument_tokens(message)
    if len(tokens) not in {1, 2}:
        return await message.reply(INVALID_ITEM)
    item_key = tokens[0].casefold()
    item = bits_storage.bits_config.SHOP_ITEMS.get(item_key)
    if item is None:
        return await message.reply(INVALID_ITEM)
    quantity = 1 if len(tokens) == 1 else _parse_positive_integer(tokens[1])
    if quantity is None:
        return await message.reply("❌ ᴇɴᴛᴇʀ ᴀ ᴠᴀʟɪᴅ ɪᴛᴇᴍ ǫᴜᴀɴᴛɪᴛʏ!")

    response = None
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        if _economy_action_seen(data, message, "gift"):
            return
        sender_profile = bits_storage.bits_io._bits_profile(data, sender)
        receiver_profile = bits_storage.bits_io._bits_profile(data, receiver)
        owned = max(0, bits_storage.bits_config._safe_int(sender_profile["inventory"].get(item_key, 0)))
        item_name = bits_storage.bits_config._small_caps(item_key.replace("_", " "))
        if owned <= 0:
            response = f"📦 ʏᴏᴜ ᴅᴏɴ'ᴛ ᴏᴡɴ {item_name}!"
        elif owned < quantity:
            response = f"📦 ʏᴏᴜ ᴏɴʟʏ ʜᴀᴠᴇ x{owned} {item_name}!"
        else:
            if not _record_economy_action(data, message, "gift"):
                return
            remaining = owned - quantity
            if remaining:
                sender_profile["inventory"][item_key] = remaining
            else:
                sender_profile["inventory"].pop(item_key, None)
            receiver_profile["inventory"][item_key] = (
                max(0, bits_storage.bits_config._safe_int(receiver_profile["inventory"].get(item_key, 0))) + quantity
            )
            sender_name = _player_label(sender, sender_profile)
            receiver_name = _player_label(receiver, receiver_profile)
            quantity_text = f"x{quantity} " if quantity > 1 else ""
            response = f"🎁 {sender_name} ɢᴀᴠᴇ {quantity_text}{item_name} ᴛᴏ {receiver_name}!"
        bits_storage.bits_io._save_bits(data)
    if response is not None:
        await message.reply(response, parse_mode="HTML")


def _is_unavailable_player(user) -> bool:
    return user is None or bool(
        getattr(user, "is_bot", False) or members_settings_admin.mod_target._is_deleted_account(user)
    )


MISSING_ACTION_TARGET = "⚠️ ᴘʟᴇᴀsᴇ ʀᴇᴘʟʏ ᴛᴏ ᴛʜᴇ ᴜsᴇʀ's ᴍᴇssᴀɢᴇ ᴏʀ ᴍᴇɴᴛɪᴏɴ ᴛʜᴇᴍ ᴛᴏ ᴜsᴇ ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ! 💬"
INVALID_ITEM = "❌ ɪɴᴠᴀʟɪᴅ ɪᴛᴇᴍ! ᴘʟᴇᴀsᴇ ᴄʜᴇᴄᴋ ᴛʜᴇ ɪᴛᴇᴍ ɴᴀᴍᴇ."


def _utf16_offset_to_index(text: str, offset: int) -> int:
    consumed = 0
    for index, character in enumerate(text):
        if consumed >= offset:
            return index
        consumed += len(character.encode("utf-16-le")) // 2
    return len(text)


def _message_entity_span(text: str, entity) -> tuple[int, int]:
    start = bits_storage.bits_config._safe_int(getattr(entity, "offset", 0))
    end = start + bits_storage.bits_config._safe_int(getattr(entity, "length", 0))
    return (
        _utf16_offset_to_index(text, start),
        _utf16_offset_to_index(text, end),
    )


def _message_entity_type(entity) -> str:
    value = getattr(entity, "type", "")
    return str(getattr(value, "value", value)).casefold()


def _command_argument_tokens(message: Message) -> list[str]:
    """Return command arguments while excluding Telegram mention entities."""
    text = getattr(message, "text", None) or ""
    if not text:
        return []
    mention_spans = [
        _message_entity_span(text, entity)
        for entity in (getattr(message, "entities", None) or [])
        if _message_entity_type(entity) in {"mention", "text_mention"}
    ]
    tokens = list(re.finditer(r"\S+", text))
    arguments = []
    for match in tokens[1:]:
        token = match.group()
        if token.startswith("@"):
            continue
        if any(start < match.end() and end > match.start() for start, end in mention_spans):
            continue
        arguments.append(token)
    return arguments


def _resolve_action_target(message: Message):
    """Resolve a replied-to player, a Telegram text mention, or a known @username."""
    replied = getattr(message, "reply_to_message", None)
    if replied is not None:
        user = getattr(replied, "from_user", None)
        if user is not None:
            return user

    text = getattr(message, "text", None) or ""
    usernames = []
    for entity in getattr(message, "entities", None) or []:
        entity_type = _message_entity_type(entity)
        if entity_type == "text_mention":
            user = getattr(entity, "user", None)
            if user is not None:
                return user
        elif entity_type == "mention":
            start, end = _message_entity_span(text, entity)
            usernames.append(text[start:end].strip().lstrip("@").casefold())

    usernames.extend(match.group(1).casefold() for match in re.finditer(r"(?<![\w])@([A-Za-z0-9_]{1,32})", text))
    wanted = {username for username in usernames if username}
    chat_id = getattr(getattr(message, "chat", None), "id", None)
    if wanted and chat_id is not None:
        for raw_id, info in boot_config.seen_members.get(chat_id, {}).items():
            if not isinstance(info, dict):
                continue
            username = str(info.get("username") or "").lstrip("@").casefold()
            if username not in wanted:
                continue
            try:
                user_id = int(info.get("id", raw_id))
            except (TypeError, ValueError, OverflowError):
                continue
            name = str(info.get("name") or "Player")
            return SimpleNamespace(
                id=user_id,
                full_name=name,
                first_name=name,
                username=info.get("username"),
                is_bot=bool(info.get("is_bot", False)),
                is_deleted=bool(info.get("is_deleted", False)),
            )
    return None


def _player_label(user, profile: dict | None = None) -> str:
    """Return a clickable Telegram mention using the person's display name, never @username."""
    profile = profile or {}
    user_id = getattr(user, "id", None)
    # Prefer Telegram's current display name (first + last); stored profile names are fallbacks.
    label = getattr(user, "full_name", None) or getattr(user, "first_name", None) or profile.get("name") or "Player"
    if user_id is not None:
        return members_settings_admin.mentions_members.make_mention(int(user_id), str(label))
    # Some older call sites only have a stored profile and no Telegram user object.
    stored_id = profile.get("user_id") or profile.get("id")
    if stored_id is not None:
        return members_settings_admin.mentions_members.make_mention(int(stored_id), str(profile.get("name") or label))
    return html.escape(str(label), quote=False)


def _parse_positive_integer(value: str) -> int | None:
    if len(value) > 18 or re.fullmatch(r"[0-9]+", value) is None:
        return None
    try:
        amount = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return amount if amount > 0 else None


def _economy_action_key(message: Message, action: str) -> str:
    chat_id = getattr(getattr(message, "chat", None), "id", 0)
    message_id = getattr(message, "message_id", 0)
    return f"{chat_id}:{message_id}:{action}"


def _economy_action_seen(data: dict, message: Message, action: str) -> bool:
    ledger = data.get(bits_storage.bits_config.ECONOMY_ACTIONS_KEY, [])
    return isinstance(ledger, list) and _economy_action_key(message, action) in ledger


def _record_economy_action(data: dict, message: Message, action: str) -> bool:
    ledger = data.get(bits_storage.bits_config.ECONOMY_ACTIONS_KEY)
    if not isinstance(ledger, list):
        ledger = []
        data[bits_storage.bits_config.ECONOMY_ACTIONS_KEY] = ledger
    key = _economy_action_key(message, action)
    if key in ledger:
        return False
    ledger.append(key)
    if len(ledger) > bits_storage.bits_config.ECONOMY_ACTION_HISTORY_LIMIT:
        del ledger[: -bits_storage.bits_config.ECONOMY_ACTION_HISTORY_LIMIT]
    return True
