import html
import logging
import re

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

from . import boot_config
from . import style
from . import store
from . import bits_storage
from . import members_settings_admin
from . import keyboards_assets_start
from . import couple_search_moderation
from . import spaces_registry
from .lazy import LazyModule

panel_groups = LazyModule(__package__, "panel_groups")
broadcast_massmod = LazyModule(__package__, "broadcast_massmod")
chat_party_games = LazyModule(__package__, "chat_party_games")


# ── Panel core: home, Spaces menu, stats, guide, mods and the panel guard ──
# ════════════════════════════════════════════════════════════
#  DM MODERATION CONTROL PANEL — /panel
#  Access = bot-owner list, managed only by the primary owner with /addid and /removeid.
#  Existing moderation handlers are reused through _PanelProxy, so all of their target
#  parsing, protections and result cards stay identical; results go to the DM, never the group.
# ════════════════════════════════════════════════════════════
PANEL_IMAGE = keyboards_assets_start.keyboards.SECTION_IMAGES / "panel.jpg"


def _fit_caption(text: str, limit: int = 1000) -> str:
    """Telegram captions hold 1024 characters. Cut at a line end and close any open tags."""
    strip = lambda t: len(re.sub(r"<[^>]+>", "", t))
    if strip(text) <= limit:
        return text
    kept: list[str] = []
    for line in text.split("\n"):
        if strip("\n".join(kept + [line])) > limit - 20:
            break
        kept.append(line)
    out = "\n".join(kept)
    stack: list[str] = []
    for closing, tag in re.findall(r"<(/?)(b|i|u|code|blockquote|a)\b[^>]*>", out):
        if not closing:
            stack.append(tag)
        elif stack and stack[-1] == tag:
            stack.pop()
    return out + "…" + "".join(f"</{t}>" for t in reversed(stack))


class _PanelEditable:
    """A panel message whose edit_text() edits the caption when the message is a photo."""

    def __init__(self, message):
        self._m = message

    def __getattr__(self, name):
        return getattr(self._m, name)

    async def edit_text(self, text, **kwargs):
        return await _pn_edit(self._m, text, **kwargs)


async def _pn_edit(message, text, **kwargs):
    """Edit a panel message in place: caption for the photo version, plain text otherwise."""
    if getattr(message, "photo", None):
        kwargs.pop("disable_web_page_preview", None)
        kwargs.pop("link_preview_options", None)
        result = await message.edit_caption(caption=_fit_caption(text), **kwargs)
        return _PanelEditable(result if hasattr(result, "message_id") else message)
    return await message.edit_text(text, **kwargs)


async def _panel_answer(message: Message, text: str, kb) -> None:
    """Send a panel screen with the panel image (plain text if the image can't be sent)."""
    try:
        await message.answer_photo(
            photo=FSInputFile(str(PANEL_IMAGE)), caption=_fit_caption(text), parse_mode="HTML", reply_markup=kb
        )
    except Exception:
        logging.warning("Panel image failed; sending text", exc_info=True)
        await members_settings_admin.admin_rights._reply_to(
            message, text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True
        )


async def _is_panel_staff(message: Message) -> bool:
    """Only bot owners get a reply to panel commands. Group admins and everyone else are ignored silently."""
    return _panel_allowed(message.from_user)


def _panel_allowed(user) -> bool:
    return user is not None and boot_config.is_bot_owner_id(user.id)


MOD_PERM_LABELS = {"groups": "Group management", "broadcast": "Broadcast & cast"}
# Moderation never runs from the DM panel. These callbacks are refused for everyone.
_DM_MODERATION_PREFIXES = ("pn:mm:", "pn:sg:m:", "pn:mc:", "pn:mx:")
mod_perms: dict[int, set[str]] = {}  # mod id -> allowed panel permissions; absent = all of them


def _load_mod_perms() -> None:
    global mod_perms
    try:
        raw = store.get("mod_perms")
        if raw is not None:
            mod_perms = {int(k): {x for x in v if x in MOD_PERM_LABELS} for k, v in raw.items()}
    except Exception as exc:
        logging.warning("Could not load mod permissions: %s", exc)


def _save_mod_perms() -> None:
    try:
        store.set("mod_perms", {str(k): sorted(v) for k, v in mod_perms.items()})
    except Exception:
        logging.warning("Could not save mod permissions", exc_info=True)


def _mod_has(user_id: int, perm: str) -> bool:
    if user_id == boot_config.OWNER_ID:
        return True
    perms = mod_perms.get(user_id)
    return True if perms is None else perm in perms


def _panel_perm_for(data: str) -> str | None:
    if data.startswith(("pn:gm:", "pn:sg:g:", "pn:sg:c:")):
        return "groups"
    if data.startswith(("bc:", "sm:")):
        return "broadcast"
    return None


async def _panel_guard(call: CallbackQuery) -> bool:
    msg = call.message
    if msg is None or msg.chat.type != "private" or not _panel_allowed(call.from_user):
        await call.answer()  # silent: unauthorised users get no message back
        return False
    if (call.data or "").startswith(_DM_MODERATION_PREFIXES):
        await call.answer(style.reply_line("groups_only"), show_alert=True)
        return False
    need = _panel_perm_for(call.data or "")
    if need and not _mod_has(call.from_user.id, need):
        await call.answer(style.replies.pick_fmt("perm_label", label=MOD_PERM_LABELS[need]), show_alert=True)
        return False
    return True


# right each command needs from Mikasa in the selected group
_PANEL_RIGHTS = {
    "ban": "can_restrict_members",
    "unban": "can_restrict_members",
    "kick": "can_restrict_members",
    "mute": "can_restrict_members",
    "unmute": "can_restrict_members",
    "tban": "can_restrict_members",
    "tmute": "can_restrict_members",
    "promote": "can_promote_members",
    "demote": "can_promote_members",
    "pin": "can_pin_messages",
    "unpin": "can_pin_messages",
    "unpinall": "can_pin_messages",
    "del": "can_delete_messages",
    "purge": "can_delete_messages",
}
_PANEL_COMMANDS = frozenset({"adminlist", "stop", "send", "react"})  # no moderation words in the DM
_PANEL_LINK_COMMANDS = frozenset({"send", "react"})  # take a message link
_PANEL_RIGHT_LABELS = (
    ("ban", "can_restrict_members"),
    ("delete", "can_delete_messages"),
    ("pin", "can_pin_messages"),
    ("promote", "can_promote_members"),
)
def _panel_home_text() -> str:
    return (
        f"🛡 <b>{bits_storage.bits_config._small_caps('moderation panel')}</b>\n━━━━━━━━━━━━━━\n\n"
        f"📊 <b>{bits_storage.bits_config._small_caps('stats')}</b>  ·  {members_settings_admin.admin_rights._sc_html('bot status and totals')}\n"
        f"🏘 <b>{bits_storage.bits_config._small_caps('spaces')}</b>  ·  {members_settings_admin.admin_rights._sc_html('groups, manage any of them')}\n"
        f"🛡 <b>{bits_storage.bits_config._small_caps('mods')}</b>  ·  {members_settings_admin.admin_rights._sc_html('who can use this panel')}\n"
        f"📘 <b>{bits_storage.bits_config._small_caps('guide')}</b>  ·  {members_settings_admin.admin_rights._sc_html('every panel command')}\n\n"
        f"🔒 <i>{members_settings_admin.admin_rights._sc_html(style.reply_line('owner_only'))}</i>"
    )


def _panel_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Stats", callback_data="pn:stats", style="primary"),
                InlineKeyboardButton(text="🏘 Spaces", callback_data="pn:sp", style="success"),
            ],
            [
                InlineKeyboardButton(text="🛡 Mods", callback_data="pn:mods", style="danger"),
                InlineKeyboardButton(text="📘 Guide", callback_data="pn:guide:0"),
            ],
        ]
    )


def _panel_spaces_text() -> str:
    return couple_search_moderation._mod_card(
        "🏘",
        "spaces",
        [("👥", "group", members_settings_admin.admin_rights._sc_html("groups I'm in"))],
        "Pick what you want to manage.",
    )


def _panel_spaces_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👥 Group", callback_data="gl:0", style="success")],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="pn:home", style="primary")],
        ]
    )


def _panel_back_kb(callback: str = "pn:home", text: str = "⬅️ Back") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=text, callback_data=callback, style="primary")]]
    )


@boot_config.dp.message(Command("panel", ignore_mention=False))
async def cmd_panel(message: Message):
    if message.chat.type != "private":
        if await _is_panel_staff(message):
            return await message.reply(
                members_settings_admin.admin_rights._mod_note("🔒", "Open /panel in my DM."), parse_mode="HTML"
            )
        return
    if not _panel_allowed(message.from_user):
        return
    await _panel_answer(message, _panel_home_text(), _panel_home_kb())


@boot_config.dp.message(Command("guide", ignore_mention=False))
async def cmd_guide(message: Message):
    """Open the panel guide. DM only, same access rules as /panel."""
    if message.chat.type != "private":
        if await _is_panel_staff(message):
            return await message.reply(
                members_settings_admin.admin_rights._mod_note("🔒", "Open /guide in my DM."), parse_mode="HTML"
            )
        return
    if not _panel_allowed(message.from_user):
        return
    await _panel_answer(message, _panel_guide_page(0), _panel_guide_kb(0))


@boot_config.dp.callback_query(F.data == "pn:sp")
async def cb_panel_spaces(call: CallbackQuery):
    if not await _panel_guard(call):
        return
    await _pn_edit(call.message, _panel_spaces_text(), parse_mode="HTML", reply_markup=_panel_spaces_kb())
    await call.answer()


@boot_config.dp.callback_query(F.data == "pn:home")
async def cb_panel_home(call: CallbackQuery):
    if not await _panel_guard(call):
        return
    await _pn_edit(call.message, _panel_home_text(), parse_mode="HTML", reply_markup=_panel_home_kb())
    await call.answer()


@boot_config.dp.callback_query(F.data == "pn:stats")
async def cb_panel_stats(call: CallbackQuery):
    if not await _panel_guard(call):
        return
    text = await chat_party_games.ping_status._system_stats_text()  # the very same card /ping shows
    text += (
        f"\n<blockquote>👥 <b>{bits_storage.bits_config._small_caps('total users')}</b> : <b>{len(broadcast_massmod.shared_state.dm_users)}</b>\n"
        f"🏘 <b>{bits_storage.bits_config._small_caps('total groups')}</b> : <b>{len(spaces_registry.bot_groups)}</b></blockquote>"
    )
    try:
        await _pn_edit(
            call.message,
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(text="🏓 Ping", callback_data="pn:stats", style="success"),
                        InlineKeyboardButton(text="⬅️ Back", callback_data="pn:home", style="primary"),
                    ]
                ]
            ),
        )
    except Exception as exc:
        if "not modified" not in str(exc).lower():
            logging.warning("Could not refresh panel stats: %s", exc)
    await call.answer("System stats refreshed ✓")


_BROADCAST_GUIDE = (
    ("/allcast <text>", "every DM and every group"),
    ("/dmcast <text>", "everyone who started me in DM"),
    ("/gcast <text>", "every group I'm in"),
    ("/cast <id> <text>", "one person or one group"),
    ("reply + /allcast", "sends that message exactly"),
    ("/allcast <n>", "the next n messages you send"),
    ("/sendmode", "anonymous or visible"),
    ("/stop", "cancel a running send"),
    ("[Label](buttonurl:URL)", "link button"),
    ("[6262292106908278372]", "premium emoji"),
)
_OWNER_GUIDE = (
    ("/panel", "open this panel (DM)"),
    ("/addid <id>", "add a mod"),
    ("/removeid <id>", "remove a mod"),
    ("/cleardb", "clear stored data (asks first)"),
    ("/ping", "system status"),
    ("/logtest", "test card to the log channel"),
)
_GUIDE_TITLES = (("📢", "Broadcasts"), ("👑", "Owner"))


def _guide_rows(rows) -> str:
    """Same layout on every tab: one blockquote per command, the command in code, then a short description."""
    return "\n".join(
        f"<blockquote>✧ <code>{html.escape(command)}</code>\n   ↳ {members_settings_admin.admin_rights._sc_html(desc)}</blockquote>"
        for command, desc in rows
    )


def _guide_title(emoji: str, title: str) -> str:
    return f"<blockquote>{emoji} <b>{bits_storage.bits_config._small_caps(title)}</b>\n━━━━━━━━━━━━━━</blockquote>\n"


def _panel_guide_page(index: int) -> str:
    if index == 0:
        return _guide_title("📢", "broadcasts") + "\n" + _guide_rows(_BROADCAST_GUIDE)
    return _guide_title("👑", "owner") + "\n" + _guide_rows(_OWNER_GUIDE)


def _panel_guide_kb(index: int) -> InlineKeyboardMarkup:
    tabs = [
        InlineKeyboardButton(
            text=("• " if i == index else "") + f"{e} {t}",
            callback_data=f"pn:guide:{i}",
            style="success" if i == index else None,
        )
        for i, (e, t) in enumerate(_GUIDE_TITLES)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[tabs, [InlineKeyboardButton(text="⬅️ Back", callback_data="pn:home")]])


@boot_config.dp.callback_query(F.data.startswith("pn:guide"))
async def cb_panel_guide(call: CallbackQuery):
    if not await _panel_guard(call):
        return
    try:
        index = max(0, min(int(call.data.split(":")[2]), len(_GUIDE_TITLES) - 1))
    except (IndexError, ValueError):
        index = 0
    try:
        await _pn_edit(call.message, _panel_guide_page(index), parse_mode="HTML", reply_markup=_panel_guide_kb(index))
    except Exception as exc:
        if "not modified" not in str(exc).lower():
            logging.warning("Could not show guide page: %s", exc)
    await call.answer()


async def _mod_display_name(user_id: int) -> str:
    info = broadcast_massmod.shared_state.dm_users.get(user_id)
    if info and info.get("name"):
        return info["name"]
    try:
        return (await boot_config.bot.get_chat(user_id)).full_name or f"User {user_id}"
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return f"User {user_id}"


def _mod_perm_rows(user_id: int) -> list:
    return [(label.split()[0], _mod_has(user_id, key)) for key, label in MOD_PERM_LABELS.items()]


async def _panel_mods_view(viewer_id: int) -> tuple[str, InlineKeyboardMarkup]:
    rows, buttons = [], []
    for uid in sorted(boot_config.BOT_OWNER_IDS, key=lambda u: (u != boot_config.OWNER_ID, u)):
        name = html.escape(await _mod_display_name(uid))
        if uid == boot_config.OWNER_ID:
            rows.append(
                f"👑 <b>{name}</b>  ·  <code>{uid}</code>\n<blockquote>{panel_groups._rights_tree(_mod_perm_rows(uid))}</blockquote>"
            )
        else:
            rows.append(
                f"◆ <b>{name}</b>  ·  <code>{uid}</code>\n<blockquote>{panel_groups._rights_tree(_mod_perm_rows(uid))}</blockquote>"
            )
            if viewer_id == boot_config.OWNER_ID:
                buttons.append(
                    [InlineKeyboardButton(text=f"⚙️ {name[:24]}", callback_data=f"pn:mod:{uid}", style="danger")]
                )
    note = (
        "Tap a mod to change their permissions or remove them."
        if viewer_id == boot_config.OWNER_ID
        else style.reply_line("owner_only")
    )
    text = (
        f"🛡 <b>{bits_storage.bits_config._small_caps('mods')}</b>\n━━━━━━━━━━━━━━\n\n"
        + "\n\n".join(rows)
        + f"\n\n💡 <i>{members_settings_admin.admin_rights._sc_html(note)}</i>"
    )
    buttons.append([InlineKeyboardButton(text="⬅️ Back", callback_data="pn:home", style="primary")])
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


@boot_config.dp.message(Command("mods", ignore_mention=False))
async def cmd_mods(message: Message):
    if message.chat.type != "private":
        if await _is_panel_staff(message):
            return await message.reply(
                members_settings_admin.admin_rights._mod_note("🔒", "Open /mods in my DM."), parse_mode="HTML"
            )
        return
    if not _panel_allowed(message.from_user):
        return
    text, kb = await _panel_mods_view(message.from_user.id)
    await message.reply(text, parse_mode="HTML", reply_markup=kb)


@boot_config.dp.callback_query(F.data == "pn:mods")
async def cb_panel_mods(call: CallbackQuery):
    if not await _panel_guard(call):
        return
    text, kb = await _panel_mods_view(call.from_user.id)
    await _pn_edit(call.message, text, parse_mode="HTML", reply_markup=kb)
    await call.answer()


async def _panel_mod_detail(uid: int) -> tuple[str, InlineKeyboardMarkup]:
    name = html.escape(await _mod_display_name(uid))
    rows = [
        [
            InlineKeyboardButton(
                text=f"{'✅' if _mod_has(uid, key) else '❌'} {label}",
                callback_data=f"pn:mp:{uid}:{key}",
                style="success" if _mod_has(uid, key) else "danger",
            )
        ]
        for key, label in MOD_PERM_LABELS.items()
    ]
    rows.append(
        [
            InlineKeyboardButton(text="🗑 Remove mod", callback_data=f"pn:mr:{uid}", style="danger"),
            InlineKeyboardButton(text="⬅️ Back", callback_data="pn:mods", style="primary"),
        ]
    )
    text = (
        f"⚙️ <b>{bits_storage.bits_config._small_caps('mod permissions')}</b>\n━━━━━━━━━━━━━━\n\n"
        f"◆ <b>{name}</b>  ·  <code>{uid}</code>\n\n💡 <i>{members_settings_admin.admin_rights._sc_html('Tap a permission to switch it on or off.')}</i>"
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@boot_config.dp.callback_query(F.data.startswith(("pn:mod:", "pn:mp:", "pn:mr:")))
async def cb_panel_mod_manage(call: CallbackQuery):
    if not await _panel_guard(call):
        return
    if call.from_user.id != boot_config.OWNER_ID:
        return await call.answer(style.reply_line("owner_only"), show_alert=True)
    parts = call.data.split(":")
    try:
        uid = int(parts[2])
    except (ValueError, IndexError):
        return await call.answer(style.reply_line("bad_input"), show_alert=True)
    if uid == boot_config.OWNER_ID or uid not in boot_config.BOT_OWNER_IDS:
        return await call.answer(style.reply_line("not_in_list"), show_alert=True)
    if parts[1] == "mp" and len(parts) == 4 and parts[3] in MOD_PERM_LABELS:
        current = set(mod_perms.get(uid, set(MOD_PERM_LABELS)))
        current ^= {parts[3]}
        mod_perms[uid] = current
        _save_mod_perms()
    elif parts[1] == "mr":
        boot_config.BOT_OWNER_IDS.discard(uid)
        boot_config._save_bot_owner_ids()
        mod_perms.pop(uid, None)
        _save_mod_perms()
        spaces_registry.panel_sessions.pop(uid, None)
        await call.answer("Mod removed.")
        text, kb = await _panel_mods_view(call.from_user.id)
        return await _pn_edit(call.message, text, parse_mode="HTML", reply_markup=kb)
    text, kb = await _panel_mod_detail(uid)
    await _pn_edit(call.message, text, parse_mode="HTML", reply_markup=kb)
    await call.answer()


@boot_config.dp.callback_query(F.data == "pn:end")
async def cb_panel_end(call: CallbackQuery):
    if not await _panel_guard(call):
        return
    spaces_registry.panel_sessions.pop(call.from_user.id, None)
    await _pn_edit(
        call.message,
        couple_search_moderation._mod_card("✅", "session ended", [("👥", "group", "no group selected")]),
        parse_mode="HTML",
        reply_markup=_panel_back_kb(),
    )
    await call.answer("Session ended.")
