"""Zombie-account cleanup and the /members list (uses the MTProto session).

Part of bot/mikasa_parts/mass_actions_members/ (one of several parts)."""

from typing import Any
import asyncio
import html
import logging
import os
import time

from aiogram import F
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .. import boot_config
from .. import style
from .. import store
from .. import member_store
from .. import members_settings_admin
from .. import couple_search_moderation
from .. import broadcast_massmod
from . import mass_kick_ban


# ── /zombies: remove deleted accounts ───────────────────────────────────────


@boot_config.dp.message(Command("zombies", ignore_mention=False))
async def cmd_zombies(message: Message):
    if await broadcast_massmod.shared_state._mod_target_free(message, caller_right="can_restrict_members") is None:
        return
    if await couple_search_moderation._need_rights(message, "can_restrict_members"):
        return
    chat_id = message.chat.id
    if chat_id in mass_kick_ban._mass_running:
        return await message.reply(members_settings_admin.admin_rights.MASS_RUNNING_TEXT, parse_mode="HTML")
    mass_kick_ban._mass_running.add(chat_id)
    couple_search_moderation._MASS_T0[chat_id] = time.monotonic()
    try:
        status = await message.reply(
            couple_search_moderation._mod_card("🧟", "zombie scan", [("⏳", "status", "checking known members...")]),
            parse_mode="HTML",
        )
        removed = checked = failed = 0
        try:
            admin_ids = {a.user.id for a in await boot_config.bot.get_chat_administrators(chat_id)}
            await mass_kick_ban._bootstrap_members(chat_id)
            silent_scan = await members_settings_admin.member_sync._mtproto_sync(chat_id)
            zombie_ids = list(
                dict.fromkeys(
                    list(boot_config.seen_members.get(chat_id, {}).keys())
                    + list(members_settings_admin.member_sync._mt_deleted_ids.get(chat_id, set()))
                )
            )
            for index, user_id in enumerate(zombie_ids, start=1):
                if couple_search_moderation._mass_halted(chat_id):
                    break
                if user_id in admin_ids:
                    continue
                try:
                    member = await boot_config.bot.get_chat_member(chat_id, user_id)
                    checked += 1
                    if members_settings_admin.mod_target._is_deleted_account(member.user) and member.status in {
                        "member",
                        "restricted",
                    }:
                        if await couple_search_moderation._remove_member(chat_id, user_id, permanent=False):
                            removed += 1
                            boot_config.seen_members.get(chat_id, {}).pop(user_id, None)
                        else:
                            failed += 1
                    elif member.status in {"left", "kicked"}:
                        boot_config.seen_members.get(chat_id, {}).pop(user_id, None)
                except TelegramRetryAfter as e:
                    await asyncio.sleep(max(1, int(e.retry_after) + 1))
                    failed += 1
                except Exception as e:
                    failed += 1
                    logging.debug("Zombie check failed for %s: %s", user_id, e)
                if index % 50 == 0:
                    try:
                        await status.edit_text(
                            couple_search_moderation._mod_card(
                                "🧟",
                                "zombie scan",
                                [("🔎", "checked", f"<b>{checked}</b>"), ("🧹", "removed", f"<b>{removed}</b>")],
                            ),
                            parse_mode="HTML",
                        )
                    except Exception:
                        logging.warning("Unexpected error in %s", __name__, exc_info=True)
                await asyncio.sleep(0.05)
            await member_store.save_safe(chat_id, replace=_mt_is_user)
        except Exception as e:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            return await status.edit_text(
                members_settings_admin.admin_rights._oops_note(e, "zombie scan"), parse_mode="HTML"
            )
        await status.edit_text(
            couple_search_moderation._mod_card_timed(
                chat_id,
                "🧟",
                "zombie scan done",
                [
                    ("🧹", "deleted accounts removed", f"<b>{removed}</b>"),
                    ("🔎", "members checked", f"<b>{checked}</b>"),
                    ("⚠️", "check failures", f"<b>{failed}</b>"),
                ],
                "Removed accounts were only kicked, not banned. "
                + ("" if silent_scan else "⚠️ The silent-member scan did not run, so only known members were checked. ")
                + "If it keeps happening, let the owner know.",
            ),
            parse_mode="HTML",
        )
    finally:
        mass_kick_ban._mass_running.discard(chat_id)
        await member_store.release(chat_id)
        mass_kick_ban._mass_cancel.discard(chat_id)


# ── /members: grouped member list ───────────────────────────────────────────
_members_cooldown: dict[int, float] = {}
MEMBERS_LIST_CAP = 10**9  # pagination handles long lists
_members_pages_cache: dict[tuple[int, int], list[str]] = {}


def _member_line(icon: str, name: str, uid: int, username: str | None = None, extra: str = "") -> str:
    """Clickable display-name mention (no @username) plus an ID line; extra is a custom title."""
    mention = f'<a href="tg://user?id={uid}">{html.escape(str(name) or "User")}</a>'
    title = f"{extra} · " if extra else ""
    return f"{icon} {mention}\n┊ {title}ɪᴅ: <code>{uid}</code>"


def _members_pages(summary: str, sections: list[tuple[str, str, list[str]]]) -> list[str]:
    """Pack the summary and every section (each in its own blockquote) into as few messages as fit."""
    limit = 3900
    blocks = [summary]
    for emoji, title, lines in sections:
        head = f"<b>{emoji} {title} ({len(lines)})</b>"
        if not lines:
            blocks.append(head + "\n\n<blockquote>—</blockquote>")
            continue
        shown = lines[:MEMBERS_LIST_CAP]
        chunks: list[list[str]] = []
        chunk: list[str] = []
        size = 0
        for line in shown:
            if size + len(line) + 2 > limit - 400 and chunk:
                chunks.append(chunk)
                chunk, size = [], 0
            chunk.append(line)
            size += len(line) + 2
        chunks.append(chunk)
        for i, part in enumerate(chunks):
            title_line = head if i == 0 else f"<b>{emoji} {title}</b> <i>(contd.)</i>"
            tag = "blockquote expandable" if len(part) > 6 else "blockquote"
            block = f"{title_line}\n\n<{tag}>" + "\n\n".join(part) + "</blockquote>"
            if i == len(chunks) - 1 and len(lines) > len(shown):
                block += f"\n<i>+{len(lines) - len(shown)} more</i>"
            blocks.append(block)
    pages: list[str] = []
    cur = ""
    for block in blocks:
        if cur and len(cur) + 2 + len(block) > limit:
            pages.append(cur)
            cur = block
        else:
            cur = f"{cur}\n\n{block}" if cur else block
    pages.append(cur)
    return pages


# ── Optional MTProto client: lists silent members the Bot API can't show ──
MTPROTO_SESSION = os.path.join(boot_config.DATA_DIR, "mikasa_mtproto")
# Text session (StringSession) so the login survives redeploys through the MongoDB sync.
# Optional: a Telethon StringSession of the OWNER's user account. Bots can't list their own groups, so
# this is the only way to find groups that were joined before the registry existed.
MTPROTO_USER_SESSION = os.getenv("MTPROTO_USER_SESSION", "").strip()
_mt_client = None
# True when the client is logged in as a user account. Only then does Telegram return the whole
# member list. A bot login sees admins and bots only, so its scans must never replace stored members.
_mt_is_user = False


MT_RETRY_AFTER = 600.0  # seconds to wait before trying MTProto login again after a failure
MT_LOGIN_TIMEOUT = 30.0  # bot login: longer counts as a failure, so mass commands never hang
MT_USER_LOGIN_TIMEOUT = 90.0  # user session: the first connection can be slow
_mt_login_failed_at = -1e9


def _short(e: BaseException) -> str:
    if isinstance(e, asyncio.TimeoutError):
        return "TimeoutError: Telegram did not answer in time"
    return f"{type(e).__name__}: {str(e)[:160]}"


async def _telethon_login(session_text: str, use_bot: bool):
    """One Telethon login attempt. Raises on failure (the half-open client is closed)."""
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    client = TelegramClient(StringSession(session_text), int(boot_config.API_ID), boot_config.API_HASH)
    try:
        if use_bot:
            await client.start(bot_token=boot_config.BOT_TOKEN)
        else:
            await client.connect()
            if not await client.is_user_authorized():
                raise RuntimeError("the user session is not logged in")
        return client
    except Exception:
        try:
            await client.disconnect()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            pass
        raise


async def _mtproto_start(force: bool = False) -> bool:
    """Start the Telethon client (needs API_ID, API_HASH and `pip install telethon`).

    Prefers MTPROTO_USER_SESSION (a user account that is admin in the group: full member list).
    Falls back to the bot login (partial list). If a saved bot session is stale, a fresh login is tried.
    A failure is one short warning and is not retried for MT_RETRY_AFTER seconds.
    """
    global _mt_client, _mt_is_user, _mt_login_failed_at
    if _mt_client is not None:
        return True
    if not (boot_config.API_ID.isdigit() and boot_config.API_HASH):
        return False
    if not force and time.monotonic() - _mt_login_failed_at < MT_RETRY_AFTER:
        return False  # a recent failure pauses background retries; a user's /members command tries again
    try:
        import telethon  # noqa: F401
    except ImportError:
        logging.warning("API_ID/API_HASH are set but telethon is not installed (pip install telethon)")
        return False

    if MTPROTO_USER_SESSION:
        try:
            _mt_client, _mt_is_user = (
                await asyncio.wait_for(_telethon_login(MTPROTO_USER_SESSION, use_bot=False), MT_USER_LOGIN_TIMEOUT),
                True,
            )
            logging.info("MTProto client ready as the user account: /members can list every member")
            return True
        except (Exception, asyncio.TimeoutError) as e:
            logging.warning("MTPROTO_USER_SESSION could not log in (%s); using the bot login instead", _short(e))

    saved = str(store.get("mtproto_session", "") or "").strip()
    client, last_error = None, None
    for session_text in dict.fromkeys([saved, ""]):  # the saved session first, then a fresh login
        try:
            client = await asyncio.wait_for(_telethon_login(session_text, use_bot=True), MT_LOGIN_TIMEOUT)
            break
        except (Exception, asyncio.TimeoutError) as e:
            last_error = e
            logging.warning(
                "MTProto login with %s session failed (%s)",
                "the saved" if session_text else "a fresh",
                _short(e),
            )
    if client is None:
        _mt_login_failed_at = time.monotonic()
        logging.warning(
            "MTProto could not log in (%s). Silent-member scans are paused for %d minutes; the Bot API still works.",
            _short(last_error) if last_error else "unknown",
            int(MT_RETRY_AFTER // 60),
        )
        return False
    store.set("mtproto_session", client.session.save())
    _mt_client, _mt_is_user = client, False
    logging.warning(
        "MTProto is using the bot login: Telegram only lists admins and bots, not silent members. "
        "Set MTPROTO_USER_SESSION for the full list."
    )
    return True


async def _mtproto_members(chat_id: int, username: str | None = None, force: bool = False):
    """Every member of the chat as Telethon users, or None when unavailable."""
    if not await _mtproto_start(force=force):
        return None
    if username is None:  # a public group can be found by its @username even when the bot has never seen it
        try:
            chat = await boot_config.bot.get_chat(chat_id)
            username = getattr(chat, "username", None)
        except Exception:
            logging.debug("Could not read the group's username", exc_info=True)
    targets = [chat_id] + ([f"@{username}"] if username else [])
    last_error = None
    for _attempt in range(2):
        for target in targets:
            users = []
            try:

                async def collect(target=target, users=users):
                    async for u in _mt_client.iter_participants(target):
                        users.append(u)

                await asyncio.wait_for(collect(), timeout=600)  # big groups can take minutes
                if not _mt_is_user:  # keep the group details Telethon learned for the next restart
                    store.set("mtproto_session", _mt_client.session.save())
                return users
            except ValueError as e:  # entity not cached yet: load the account's dialogs, then retry
                last_error = e
                try:
                    async for _ in _mt_client.iter_dialogs(limit=500):
                        pass
                except Exception:
                    logging.debug("Could not load dialogs for MTProto", exc_info=True)
            except Exception:
                logging.exception("MTProto member fetch failed for chat %s", chat_id)
                return None
        await asyncio.sleep(2)
    logging.warning(
        "MTProto cannot see chat %s with the bot login (%s). Set MTPROTO_USER_SESSION to a user account "
        "that is a member of this group, or make the group public.",
        chat_id,
        _short(last_error) if last_error else "unknown",
    )
    return None


async def _resolve_known(chat_id: int, ids: list[int]) -> dict[int, Any]:
    """get_chat_member for many ids, 20 at a time. Failed lookups are skipped."""
    found: dict[int, Any] = {}
    for i in range(0, len(ids), 20):
        part = ids[i : i + 20]
        results = await asyncio.gather(
            *(boot_config.bot.get_chat_member(chat_id, uid) for uid in part), return_exceptions=True
        )
        for uid, res in zip(part, results, strict=True):
            if not isinstance(res, Exception):
                found[uid] = res
        await asyncio.sleep(0.05)
    return found


@boot_config.dp.message(Command("members", ignore_mention=False))
async def cmd_members(message: Message):
    if message.from_user is None:
        return await message.reply(members_settings_admin.admin_rights.USER_ACCOUNT_ONLY_TEXT, parse_mode="HTML")
    if message.chat.type not in ("group", "supergroup"):
        return await message.reply(members_settings_admin.admin_rights.GROUPS_ONLY_TEXT, parse_mode="HTML")
    chat_id = message.chat.id
    # Authorise first: a member scan uses the account's API_ID/API_HASH, so only admins may start one.
    if not boot_config.is_bot_owner_id(message.from_user.id) and not await members_settings_admin.admin_rights.is_admin(
        chat_id, message.from_user.id
    ):
        return await message.reply(members_settings_admin.admin_rights.NOT_ADMIN_TEXT, parse_mode="HTML")
    now = time.monotonic()
    if now - _members_cooldown.get(chat_id, 0) < 30:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "⏳", style.reply_line("cooldown")
            ),
            parse_mode="HTML",
        )
    _members_cooldown[chat_id] = now
    status = await message.reply(
        couple_search_moderation._mod_card("👥", "members", [("⏳", "status", "building the list...")]),
        parse_mode="HTML",
    )
    try:
        admins = await boot_config.bot.get_chat_administrators(chat_id)
    except Exception as e:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return await status.edit_text(
            members_settings_admin.admin_rights._oops_note(e, "admin list"),
            parse_mode="HTML",
        )
    total = None
    try:
        total = await boot_config.bot.get_chat_member_count(chat_id)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    for a in admins:
        members_settings_admin.mentions_members.record_member(chat_id, a.user)

    admin_lines, bot_lines, member_lines, deleted_lines = [], [], [], []
    admin_ids = set()
    admin_bot_ids = set()
    for a in sorted(admins, key=lambda x: x.status != "creator"):
        u = a.user
        admin_ids.add(u.id)
        if u.is_bot:
            admin_bot_ids.add(u.id)
            continue
        icon = "👑" if a.status == "creator" else "🛡"
        title = getattr(a, "custom_title", None)
        admin_lines.append(_member_line(icon, u.full_name, u.id, u.username, html.escape(title) if title else ""))

    full_users = await _mtproto_members(chat_id, getattr(message.chat, "username", None), force=True)
    if full_users is not None:
        bot_pool = {a.user.id: a.user for a in admins if a.user.is_bot}
        for a in admins:
            if a.user.is_bot:
                admin_bot_ids.add(a.user.id)
        for uid, u in bot_pool.items():
            bot_lines.append(_member_line("🛡🤖", u.full_name, uid, u.username))
        pool: dict[int, dict] = {}
        bots_pool: dict[int, dict] = {
            uid: members_settings_admin.mod_target.seen_bots.get(chat_id, {}).get(uid)
            or {"id": uid, "name": u.full_name, "username": u.username}
            for uid, u in bot_pool.items()
        }
        for u in full_users:
            name = " ".join(x for x in (u.first_name, u.last_name) if x) or "Deleted Account"
            info = {"id": u.id, "name": name, "username": u.username}
            if u.bot:
                bots_pool[u.id] = info
                if u.id not in bot_pool:
                    bot_lines.append(_member_line("🤖", name, u.id, u.username))
                continue
            pool[u.id] = info
            if u.id in admin_ids:
                continue
            if u.deleted:
                deleted_lines.append(_member_line("🧟", name, u.id))
            else:
                member_lines.append(_member_line("👤", name, u.id, u.username))
        boot_config.seen_members[chat_id] = {**boot_config.seen_members.get(chat_id, {}), **pool}
        members_settings_admin.mod_target.seen_bots[chat_id] = bots_pool
        if _mt_is_user:
            member_store.mark_loaded(chat_id)  # the whole list was just fetched
        await member_store.save_safe(chat_id, replace=_mt_is_user)
    else:
        # known bots (admin bots first, then others Mikasa has seen)
        bot_pool = {a.user.id: a.user for a in admins if a.user.is_bot}
        bot_extra = [uid for uid in members_settings_admin.mod_target.seen_bots.get(chat_id, {}) if uid not in bot_pool]
        for uid, member in (await _resolve_known(chat_id, bot_extra)).items():
            if member.status in {"member", "restricted", "administrator", "creator"}:
                bot_pool[uid] = member.user
        for uid, u in bot_pool.items():
            bot_lines.append(_member_line("🛡🤖" if uid in admin_bot_ids else "🤖", u.full_name, uid, u.username))

        pool_ids = [uid for uid in boot_config.seen_members.get(chat_id, {}) if uid not in admin_ids]
        resolved = await _resolve_known(chat_id, pool_ids)
        gone = 0
        for uid, member in resolved.items():
            u = member.user
            present = member.status in {"member", "restricted", "administrator", "creator"} and (
                member.status != "restricted" or getattr(member, "is_member", True)
            )
            if not present:
                gone += 1
                boot_config.seen_members.get(chat_id, {}).pop(uid, None)
                continue
            if members_settings_admin.mod_target._is_deleted_account(u):
                deleted_lines.append(_member_line("🧟", u.full_name, uid))
            elif member.status == "administrator":
                admin_lines.append(_member_line("🛡", u.full_name, uid, u.username))
            else:
                member_lines.append(_member_line("👤", u.full_name, uid, u.username))
        if gone:
            members_settings_admin.persona_prompts._save_members()

    tracked = len(admin_lines) + len(member_lines) + len(deleted_lines) + len(bot_lines)
    title = html.escape(getattr(message.chat, "title", None) or "group")
    bar = "━━━━━━━━━━━━━━━━━━"
    if full_users is not None and not _mt_is_user:
        note = "I can only see admins and bots here, so regular members may be missing."
    elif full_users is not None:
        note = "Full member list fetched."
    elif not (boot_config.API_ID and boot_config.API_HASH):
        note = "Only the members I've seen so far are listed."
    else:
        note = ""  # the fetch failed; the reason is in the logs, not in the group
    footer = f"<i>{note}</i>" if note else ""
    summary = (
        "👥 <b>ɢʀᴏᴜᴘ ᴍᴇᴍʙᴇʀs</b>\n"
        f"🏷 <b>{title}</b>\n\n"
        f"{bar}\n"
        f"👥 ᴛᴏᴛᴀʟ ᴍᴇᴍʙᴇʀs : <b>{total if total is not None else '?'}</b>\n"
        f"📡 ᴛʀᴀᴄᴋᴇᴅ : <b>{tracked}</b>\n"
        f"👑 ᴀᴅᴍɪɴs : <b>{len(admin_lines)}</b>\n"
        f"🤖 ʙᴏᴛs : <b>{len(bot_lines)}</b>\n"
        f"👤 ᴍᴇᴍʙᴇʀs : <b>{len(member_lines)}</b>\n"
        f"🧟 ᴅᴇʟᴇᴛᴇᴅ : <b>{len(deleted_lines)}</b>\n"
        f"{bar}\n"
        f"{footer}"
    )
    pages = _members_pages(
        summary,
        [
            ("👑", "ᴀᴅᴍɪɴs", admin_lines),
            ("🤖", "ʙᴏᴛs", bot_lines),
            ("👤", "ᴍᴇᴍʙᴇʀs", member_lines),
            ("🧟", "ᴅᴇʟᴇᴛᴇᴅ ᴀᴄᴄᴏᴜɴᴛs", deleted_lines),
        ],
    )
    kb = _members_nav(0, len(pages))
    try:
        sent = await status.edit_text(pages[0], parse_mode="HTML", reply_markup=kb)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        sent = await message.reply(pages[0], parse_mode="HTML", reply_markup=kb)
    if len(pages) > 1:
        _members_pages_cache[(chat_id, sent.message_id)] = pages
        while len(_members_pages_cache) > 30:
            _members_pages_cache.pop(next(iter(_members_pages_cache)))


def _members_nav(page: int, total: int) -> InlineKeyboardMarkup | None:
    if total <= 1:
        return None
    row = []
    if page > 0:
        row.append(InlineKeyboardButton(text="⬅️ Prev", callback_data=f"mem_pg:{page - 1}", style="primary"))
    row.append(InlineKeyboardButton(text=f"{page + 1}/{total}", callback_data="mem_pg:noop", style="primary"))
    if page < total - 1:
        row.append(InlineKeyboardButton(text="Next ➡️", callback_data=f"mem_pg:{page + 1}", style="primary"))
    return InlineKeyboardMarkup(inline_keyboard=[row])


@boot_config.dp.callback_query(F.data.startswith("mem_pg:"))
async def cb_members_page(call: CallbackQuery):
    arg = (call.data or "").split(":", 1)[-1]
    if call.message is None or not arg.isdigit():
        return await call.answer()
    pages = _members_pages_cache.get((call.message.chat.id, call.message.message_id))
    page = int(arg)
    if not pages or page >= len(pages):
        return await call.answer(style.reply_line("expired"), show_alert=True)
    try:
        await call.message.edit_text(pages[page], parse_mode="HTML", reply_markup=_members_nav(page, len(pages)))
    except TelegramBadRequest:
        pass
    await call.answer()
