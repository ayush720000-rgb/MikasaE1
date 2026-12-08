from types import SimpleNamespace
import asyncio
import html
import logging
import time

from aiogram import F
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramRetryAfter, TelegramServerError
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from . import boot_config
from . import style
from . import bits_storage
from . import members_settings_admin
from . import couple_search_moderation
from . import spaces_registry
from . import panel_core


# ── Panel groups: Group list, selecting one, validation, group screens ──


async def _panel_group_alive(chat_id: int) -> bool:
    try:
        me = await boot_config._bot_me()
        member = await boot_config.bot.get_chat_member(chat_id, me.id)
        return member.status not in ("left", "kicked")
    except (TelegramRetryAfter, TelegramNetworkError, TelegramServerError):
        return True  # transient problem: keep it listed
    except TelegramAPIError:
        return False  # chat not found / bot removed
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return True


async def _panel_live_groups(kind: str = "g") -> list[tuple[int, str]]:
    store = spaces_registry.bot_groups
    ids = list(store)
    alive = await asyncio.gather(*(_panel_group_alive(cid) for cid in ids))
    for cid, ok in zip(ids, alive, strict=True):
        if not ok:
            spaces_registry._forget_group(cid)
    return sorted(store.items(), key=lambda kv: kv[1].casefold())


def _panel_groups_kb(groups: list[tuple[int, str]], page: int, mode: str) -> tuple[InlineKeyboardMarkup, int, int]:
    pages = max(1, (len(groups) + spaces_registry.PANEL_PAGE_SIZE - 1) // spaces_registry.PANEL_PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    rows = [
        [InlineKeyboardButton(text=f"👥 {title[:28]}", callback_data=f"pn:sg:{mode}:{cid}")]
        for cid, title in groups[page * spaces_registry.PANEL_PAGE_SIZE : (page + 1) * spaces_registry.PANEL_PAGE_SIZE]
    ]
    base = "pn:gm" if mode == "g" else "pn:mm"
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀ PREV", callback_data=f"{base}:{page - 1}", style="primary"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="NEXT ▶", callback_data=f"{base}:{page + 1}", style="primary"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data="pn:home", style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows), page, pages


@boot_config.dp.callback_query(F.data.startswith(("pn:gm:", "pn:mm:")))
async def cb_panel_groups(call: CallbackQuery):
    if not await panel_core._panel_guard(call):
        return
    _, kind, raw_page = call.data.split(":")
    mode = "g" if kind == "gm" else "m"
    try:
        page = int(raw_page)
    except ValueError:
        page = 0
    await call.answer()
    groups = await _panel_live_groups()
    if not groups:
        return await panel_core._pn_edit(
            call.message,
            couple_search_moderation._mod_card(
                "ℹ️",
                "no groups yet",
                [("👥", "groups", "none found")],
                "Add me to a group and send any message there, then open the panel again.",
            ),
            parse_mode="HTML",
            reply_markup=panel_core._panel_back_kb(),
        )
    kb, page, pages = _panel_groups_kb(groups, page, mode)
    title = "group management" if mode == "g" else "mass moderation"
    await panel_core._pn_edit(
        call.message,
        couple_search_moderation._mod_card(
            "👥" if mode == "g" else "💣",
            title,
            [("🏘", "groups", f"<b>{len(groups)}</b>"), ("📄", "page", f"<b>{page + 1}/{pages}</b>")],
            "Pick the group you want to manage.",
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )


async def _panel_validate_group(
    chat_id: int,
    right: str | None = None,
    *,
    require_admin: bool = True,
    allow_unregistered: bool = False,
) -> SimpleNamespace:
    """Never trust a group id from a button: it must be a known group, Mikasa must still be an
    admin there, and she must hold the specific right the action needs."""

    def fail(text: str, title: str = "") -> SimpleNamespace:
        return SimpleNamespace(ok=False, error=text, title=title, member=None)

    if chat_id not in spaces_registry.bot_groups and not allow_unregistered:
        return fail("Unknown group. Open the group list again.")
    try:
        chat = await boot_config.bot.get_chat(chat_id)
        if getattr(chat, "type", "") not in ("group", "supergroup"):
            return fail("That chat is not a group.")
        me = await boot_config._bot_me()
        member = await boot_config.bot.get_chat_member(chat_id, me.id)
    except (TelegramRetryAfter, TelegramNetworkError, TelegramServerError):
        return fail(style.reply_line("retry"), spaces_registry.bot_groups.get(chat_id, ""))
    except TelegramAPIError:
        spaces_registry._forget_group(chat_id)
        return fail("I'm no longer in that group.")
    title = (chat.title or str(chat_id))[:64]
    if member.status in ("left", "kicked"):
        spaces_registry._forget_group(chat_id)
        return fail("I'm not in that group.")
    spaces_registry._note_group(chat)
    if not require_admin:
        if getattr(member, "can_send_messages", None) is False:
            return fail(style.reply_line("muted_here"), title)
        return SimpleNamespace(ok=True, error=None, title=title, member=member)
    if member.status not in ("administrator", "creator"):
        return fail(style.reply_line("need_admin_there"), title)
    if right and member.status != "creator" and getattr(member, right, None) is False:
        return fail(
            style.replies.pick_fmt("missing_right", right=right.replace("can_", "").replace("_", " ")), title
        )
    return SimpleNamespace(ok=True, error=None, title=title, member=member)


def _rights_tree(rows) -> str:
    """Tree list of (label, allowed) rows: ├─ for each, └─ for the last."""
    rows = list(rows)
    lines = []
    for i, (label, ok) in enumerate(rows):
        branch = "└─" if i == len(rows) - 1 else "├─"
        lines.append(f"{branch} {bits_storage.bits_config._small_caps(label)} {'✅' if ok else '❌'}")
    return "\n".join(lines)


def _panel_rights_flags(member) -> list:
    def has(flag: str) -> bool:
        return member.status == "creator" or getattr(member, flag, None) is not False

    return [(label, has(flag)) for label, flag in panel_core._PANEL_RIGHT_LABELS]


def _panel_group_text(title: str, member, kind: str = "g") -> str:
    icon, head, label = ("👥", "group management", "group")
    return (
        f"{icon} <b>{bits_storage.bits_config._small_caps(head)}</b>\n━━━━━━━━━━━━━━\n"
        f"🏷 {bits_storage.bits_config._small_caps(label)} : {html.escape(title)}\n\n"
        f"<blockquote>🤖 {bits_storage.bits_config._small_caps('my rights')}\n"
        f"{_rights_tree(_panel_rights_flags(member))}</blockquote>\n\n"
        f"⏳ {bits_storage.bits_config._small_caps('session')} : {members_settings_admin.admin_rights._sc_html(f'{spaces_registry.PANEL_SESSION_TTL // 60} min')}\n"
        "━━━━━━━━━━━━━━\n\n"
        "<blockquote>💡 Check command usage in the /guide section.</blockquote>"
    )


def _panel_group_kb(chat_id: int, kind: str = "g") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔄 Change group", callback_data="gl:0", style="primary"),
                InlineKeyboardButton(text="❌ End session", callback_data="pn:end"),
            ],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="gl:0")],
        ]
    )


GROUPS_PAGE_SIZE = 3


async def _groups_info_row(chat_id: int, title: str) -> str:
    """One group's basic info for the /groups list. No invite links."""
    try:
        chat = await boot_config.bot.get_chat(chat_id)
        count = await boot_config.bot.get_chat_member_count(chat_id)
        me = await boot_config._bot_me()
        member = await boot_config.bot.get_chat_member(chat_id, me.id)
    except TelegramAPIError:
        return (
            f"• <b>{html.escape(title)}</b>\n  {members_settings_admin.admin_rights._sc_html('unavailable right now')}"
        )
    role = "creator" if member.status == "creator" else ("admin" if member.status == "administrator" else member.status)
    username = f" · @{chat.username}" if getattr(chat, "username", None) else ""
    return (
        f"• <b>{html.escape(chat.title or title)}</b>{html.escape(username)}\n"
        f"  🆔 <code>{chat.id}</code> · 👥 {count} · 🤖 {role}"
    )


async def _groups_page_text(page: int, kind: str = "g") -> tuple[str, InlineKeyboardMarkup]:
    """The Group list: the groups Mikasa is in, with paging."""
    noun, icon, prefix = ("groups", "👥", "gl")
    groups = await _panel_live_groups(kind)
    if not groups:
        return couple_search_moderation._mod_card(
            "ℹ️",
            f"no {noun} yet",
            [(icon, noun, "none found")],
            "I list every group I'm in. Groups from before the registry need the owner session backfill.",
        ), panel_core._panel_back_kb("pn:sp")
    pages = (len(groups) + GROUPS_PAGE_SIZE - 1) // GROUPS_PAGE_SIZE
    page = max(0, min(page, pages - 1))
    rows = []
    for chat_id, title in groups[page * GROUPS_PAGE_SIZE : (page + 1) * GROUPS_PAGE_SIZE]:
        rows.append(await _groups_info_row(chat_id, title))
    body = "\n\n".join(rows)
    text = (
        f"<blockquote>{icon} <b>{bits_storage.bits_config._small_caps('my ' + noun)}</b>\n━━━━━━━━━━━━━━\n"
        f"• {icon} <b>total</b> : {len(groups)} · 📄 <b>page</b> : {page + 1}/{pages}</blockquote>\n"
        f"<blockquote expandable>{body}</blockquote>"
    )
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀ PREV", callback_data=f"{prefix}:{page - 1}", style="primary"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="NEXT ▶", callback_data=f"{prefix}:{page + 1}", style="primary"))
    kb = [
        [InlineKeyboardButton(text=f"⚙️ Manage {title[:20]}", callback_data=f"pn:sg:g:{cid}")]
        for cid, title in groups[page * GROUPS_PAGE_SIZE : (page + 1) * GROUPS_PAGE_SIZE]
    ]
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton(text="🔄 Refresh", callback_data=f"{prefix}:r:{page}", style="success")])
    kb.append([InlineKeyboardButton(text="⬅️ Back", callback_data="pn:sp", style="primary")])
    return text, InlineKeyboardMarkup(inline_keyboard=kb)


@boot_config.dp.message(Command("groups", "group", ignore_mention=False))
async def cmd_groups(message: Message):
    if message.chat.type != "private":
        if await panel_core._is_panel_staff(message):
            return await message.reply(
                members_settings_admin.admin_rights._mod_note("🔒", "Open /groups in my DM."), parse_mode="HTML"
            )
        return
    if not panel_core._panel_allowed(message.from_user):
        return
    text, kb = await _groups_page_text(0)
    await panel_core._panel_answer(message, text, kb)


@boot_config.dp.callback_query(F.data.startswith("gl:"))
async def cb_groups_page(call: CallbackQuery):
    if not await panel_core._panel_guard(call):
        return
    kind = "g"
    arg = call.data.split(":", 1)[1]
    refresh = arg == "sync" or arg.startswith("r:")  # "sync" kept for buttons sent before this change
    arg = "0" if arg == "sync" else arg[2:] if arg.startswith("r:") else arg
    answered = False
    report = None
    if refresh:
        # Answer right away: a check can take longer than Telegram keeps a button press open.
        await call.answer("Refreshing groups…")
        answered = True
        checked, renamed, removed = await spaces_registry._refresh_known_groups()
        lines = [
            f"🔄 <b>Groups refreshed</b>: {checked} checked, {renamed} renamed, "
            f"{removed} removed (Mikasa is no longer in them)."
        ]
        if spaces_registry._mtproto_missing():
            lines.append("ℹ️ {}".format(style.reply_line("group_older")))
        else:
            found, reason = await spaces_registry._seed_groups_from_user_session()
            lines.append(
                f"🔍 Account scan: {found} group(s) found."
                if not reason
                else f"⚠️ Account scan skipped: {html.escape(reason)}"
            )
        report = "\n".join(lines)
    try:
        page = int(arg)
    except ValueError:
        page = 0
    text, kb = await _groups_page_text(page, kind)
    try:
        await panel_core._pn_edit(call.message, text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
    except Exception as exc:
        if "not modified" not in str(exc).lower():
            logging.warning("Could not refresh /groups: %s", exc)
    if report:
        try:
            await call.message.answer(report, parse_mode="HTML")
        except Exception:
            logging.warning("Could not send /groups refresh report", exc_info=True)
    if not answered:
        await call.answer()


@boot_config.dp.callback_query(F.data.startswith("pn:sg:"))
async def cb_panel_select(call: CallbackQuery):
    if not await panel_core._panel_guard(call):
        return
    try:
        _, _, mode, raw = call.data.split(":")
        chat_id = int(raw)
    except ValueError:
        return await call.answer(style.reply_line("bad_input"), show_alert=True)
    if mode != "g":
        return await call.answer(style.reply_line("groups_only"), show_alert=True)
    # Selecting a group works without admin rights: the group screen shows what Mikasa can do,
    # and every action that needs a right still checks it when used.
    check = await _panel_validate_group(chat_id, require_admin=False)
    if not check.ok:
        return await call.answer(check.error, show_alert=True)
    await call.answer()
    if mode == "g":
        spaces_registry.panel_sessions[call.from_user.id] = {
            "chat_id": chat_id,
            "title": check.title,
            "at": time.time(),
        }
        await panel_core._pn_edit(
            call.message,
            _panel_group_text(check.title, check.member, mode),
            parse_mode="HTML",
            reply_markup=_panel_group_kb(chat_id, mode),
        )
