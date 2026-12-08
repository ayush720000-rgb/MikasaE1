from types import SimpleNamespace
import html
import logging
import re
import time

from aiogram import F
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message, InlineKeyboardMarkup, ReplyParameters, ReactionTypeEmoji

from . import boot_config
from . import style
from . import members_settings_admin
from . import couple_search_moderation
from . import spaces_registry
from . import panel_core
from . import panel_groups
from .lazy import LazyModule

broadcast_massmod = LazyModule(__package__, "broadcast_massmod")
mass_actions_members = LazyModule(__package__, "mass_actions_members")
chat_party_games = LazyModule(__package__, "chat_party_games")


# ── Panel commands: acting on the selected group from the DM (/send, /ban, /pin …) ──
# ── Group Management: existing handlers run against the selected group ──────


class _PanelProxy:
    """Looks like a message sent inside the selected group, but every reply goes to the DM."""

    def __init__(self, dm: Message, chat_id: int, title: str, replied_user=None):
        self._dm = dm
        self.chat = SimpleNamespace(id=chat_id, type="supergroup", title=title)
        self.from_user = dm.from_user
        self.text = dm.text
        self.entities = dm.entities
        self.message_id = dm.message_id
        self.reply_to_message = (
            SimpleNamespace(from_user=replied_user, message_id=0) if replied_user is not None else None
        )

    async def reply(self, text, **kwargs):
        return await self._dm.answer(text, **kwargs)

    answer = reply

    async def delete(self):
        return None


def _panel_forwarded_user(message: Message):
    """User behind a forwarded message the owner replied to (when Telegram exposes it)."""
    replied = message.reply_to_message
    if replied is None:
        return None
    origin = getattr(replied, "forward_origin", None)
    return getattr(origin, "sender_user", None) or getattr(replied, "forward_from", None)


_TME_LINK = re.compile(r"(?:https?://)?(?:www\.)?t\.me/(?:c/(\d+)|([A-Za-z0-9_]{4,}))/(?:\d+/)?(\d+)", re.IGNORECASE)


async def _panel_parse_link(arg: str) -> tuple[int, int]:
    """(group chat id, message id) named by a t.me message link. Forum-topic links are understood."""
    found = _TME_LINK.search(arg or "")
    if not found:
        raise ValueError(style.reply_line("bad_link"))
    internal, username, message_id = found.groups()
    if internal is not None:
        chat_id = int(f"-100{internal}")
    else:
        try:
            chat_id = (await boot_config.bot.get_chat("@" + username)).id
        except TelegramAPIError:
            raise ValueError(style.reply_line("link_unreachable")) from None
    return chat_id, int(message_id)


async def _panel_message_ref(arg: str, chat_id: int) -> int:
    """A message ID in the selected group, from a plain number or a t.me link to that same group."""
    if arg.isdigit() and int(arg) > 0:
        return int(arg)
    link_chat, message_id = await _panel_parse_link(arg)
    if link_chat != chat_id:
        raise ValueError("That link is from a different group.")
    return message_id


def _panel_api_note(action: str, e: Exception) -> str:
    """Telegram errors show a cute note to the user; the real error goes to the logs."""
    return members_settings_admin.admin_rights._oops_note(e, action)


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _slice_entities(text: str, entities, start: int):
    """text[start:] and the formatting entities that belong to it (Telegram counts offsets in UTF-16)."""
    start16 = _utf16_len(text[:start])
    out = []
    for entity in entities or []:
        end16 = entity.offset + entity.length
        if end16 <= start16:
            continue  # e.g. the /command itself
        if entity.offset >= start16:
            out.append(entity.model_copy(update={"offset": entity.offset - start16}))
        else:  # starts inside the removed part: keep what remains
            out.append(entity.model_copy(update={"offset": 0, "length": end16 - start16}))
    return text[start:], out


async def _panel_send_command(proxy: "_PanelProxy") -> None:
    """/send <text> posts a normal message; /send <t.me link> <text> replies to that exact message."""
    raw = proxy.text or ""
    head = re.match(r"^/\w+(?:@\w+)?\s*", raw)
    start = head.end() if head else 0
    words = raw[start:].split()
    count = broadcast_massmod.shared_state._capture_count(words[0]) if words else None
    if count is not None and len(words) == 1:  # /send <n>
        return await broadcast_massmod.cast_capture._capture_start(
            proxy._dm, "send", count, html.escape(proxy.chat.title), chat_id=proxy.chat.id
        )
    if count is not None and len(words) == 2 and _TME_LINK.search(words[1]):  # /send <n> <link>
        try:
            reply_to = await _panel_message_ref(words[1], proxy.chat.id)
        except ValueError:
            return await proxy.reply(
                members_settings_admin.admin_rights._mod_note("ℹ️", style.reply_line("bad_input")), parse_mode="HTML"
            )
        return await broadcast_massmod.cast_capture._capture_start(
            proxy._dm, "send", count, html.escape(proxy.chat.title), chat_id=proxy.chat.id, reply_to=reply_to
        )
    first = raw[start:].split(maxsplit=1)[0] if raw[start:].strip() else ""
    reply_to = None
    try:
        if first and _TME_LINK.search(first):
            reply_to = await _panel_message_ref(first, proxy.chat.id)
            start += len(first)
            start += len(raw[start:]) - len(raw[start:].lstrip())
    except ValueError:
        return await proxy.reply(
            members_settings_admin.admin_rights._mod_note("ℹ️", style.reply_line("bad_input")), parse_mode="HTML"
        )
    body, entities = _slice_entities(raw, proxy.entities, start)
    body, buttons, entities = broadcast_massmod.shared_state._parse_buttons(body, entities)
    body, entities, _ = broadcast_massmod.send_mode.swap_emoji_ids(body, entities)  # [emoji_id] → premium emoji
    if not body.strip():
        return await proxy.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️",
                "Usage:\n• <code>/send &lt;text&gt;</code> sends a message\n• <code>/send &lt;message link&gt; &lt;text&gt;</code> replies to that message",
            ),
            parse_mode="HTML",
        )
    if len(body) > 4096:
        return await proxy.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", style.reply_line("too_long")
            ),
            parse_mode="HTML",
        )
    extra = {}
    if reply_to is not None:
        extra["reply_parameters"] = ReplyParameters(message_id=reply_to, allow_sending_without_reply=False)
    try:
        if buttons:
            extra["reply_markup"] = InlineKeyboardMarkup(inline_keyboard=buttons)
        sent_by_mikasa = await boot_config.bot.send_message(
            proxy.chat.id, body, entities=entities or None, parse_mode=None, **extra
        )
        chat_party_games.conversation_replies._remember_conversation_reply(
            proxy.chat.id, sent_by_mikasa.message_id
        )  # replies to it are conversation
    except TelegramAPIError as e:
        return await proxy.reply(_panel_api_note("Send", e), parse_mode="HTML")
    excerpt = html.escape(body.strip()[:80] + ("…" if len(body.strip()) > 80 else ""))
    rows = [("🏷", "group", html.escape(proxy.chat.title))]
    if reply_to is not None:
        rows.append(("📨", "reply to", f"<code>{reply_to}</code>"))
    rows.append(("💬", "text", excerpt))
    await proxy.reply(
        couple_search_moderation._mod_card(
            "↩️" if reply_to is not None else "📨", "reply sent" if reply_to is not None else "message sent", rows
        ),
        parse_mode="HTML",
    )


# emoji Telegram accepts as reactions (used to normalise e.g. ❤️ to ❤; anything else is still tried)
_REACTION_EMOJI = (
    "❤",
    "👍",
    "👎",
    "🔥",
    "🥰",
    "👏",
    "😁",
    "🤔",
    "🤯",
    "😱",
    "🤬",
    "😢",
    "🎉",
    "🤩",
    "🤮",
    "💩",
    "🙏",
    "👌",
    "🕊",
    "🤡",
    "🥱",
    "🥴",
    "😍",
    "🐳",
    "❤‍🔥",
    "🌚",
    "🌭",
    "💯",
    "🤣",
    "⚡",
    "🍌",
    "🏆",
    "💔",
    "🤨",
    "😐",
    "🍓",
    "🍾",
    "💋",
    "🖕",
    "😈",
    "😴",
    "😭",
    "🤓",
    "👻",
    "👨‍💻",
    "👀",
    "🎃",
    "🙈",
    "😇",
    "😨",
    "🤝",
    "✍",
    "🤗",
    "🫡",
    "🎅",
    "🎄",
    "☃",
    "💅",
    "🤪",
    "🗿",
    "🆒",
    "💘",
    "🙉",
    "🦄",
    "😘",
    "💊",
    "🙊",
    "😎",
    "👾",
    "🤷‍♂",
    "🤷",
    "🤷‍♀",
    "😡",
)


async def _panel_react_command(proxy: "_PanelProxy") -> None:
    """/react <emoji> <t.me message link>: put a reaction on that exact message."""
    args = (proxy.text or "").split()[1:]
    link = next((a for a in args if _TME_LINK.search(a)), None)
    emoji = next((a for a in args if a is not link), None)
    if not link or not emoji:
        return await proxy.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", "Usage: <code>/react &lt;emoji&gt; &lt;message link&gt;</code>"
            ),
            parse_mode="HTML",
        )
    token = emoji.replace("\ufe0f", "")
    if token.isascii():
        return await proxy.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️", style.reply_line("bad_emoji")
            ),
            parse_mode="HTML",
        )
    try:
        mid = await _panel_message_ref(link, proxy.chat.id)
        await boot_config.bot.set_message_reaction(
            proxy.chat.id,
            mid,
            reaction=[ReactionTypeEmoji(emoji=token)],
        )
    except ValueError:
        return await proxy.reply(
            members_settings_admin.admin_rights._mod_note("ℹ️", style.reply_line("bad_input")), parse_mode="HTML"
        )
    except TelegramAPIError as e:
        return await proxy.reply(_panel_api_note("React", e), parse_mode="HTML")
    await proxy.reply(
        couple_search_moderation._mod_card(
            "💞",
            "reaction sent",
            [
                ("🏷", "group", html.escape(proxy.chat.title)),
                ("📨", "to message", f"<code>{mid}</code>"),
                ("😀", "emoji", token),
            ],
        ),
        parse_mode="HTML",
    )


async def _panel_delete_range(chat_id: int, start_id: int, end_id: int) -> None:
    ids = list(range(start_id, end_id + 1))
    for i in range(0, len(ids), 100):
        batch = ids[i : i + 100]
        if not await couple_search_moderation._api_retry(lambda b=batch: boot_config.bot.delete_messages(chat_id, b)):
            for msg_id in batch:
                try:
                    await boot_config.bot.delete_message(chat_id, msg_id)
                except Exception:
                    logging.warning("Unexpected error in %s", __name__, exc_info=True)


async def _panel_message_command(proxy: _PanelProxy, word: str) -> None:
    chat_id = proxy.chat.id
    args = (proxy.text or "").split()[1:]
    try:
        if word == "unpinall":
            await boot_config.bot.unpin_all_chat_messages(chat_id)
            return await proxy.reply(
                couple_search_moderation._mod_card(
                    "📌", "all unpinned", [("🏷", "group", html.escape(proxy.chat.title))]
                ),
                parse_mode="HTML",
            )
        if word == "unpin" and not args:
            await boot_config.bot.unpin_chat_message(chat_id)
            return await proxy.reply(
                couple_search_moderation._mod_card(
                    "📍", "latest pin removed", [("🏷", "group", html.escape(proxy.chat.title))]
                ),
                parse_mode="HTML",
            )
        if not args:
            usage = {
                "pin": "/pin [msg id|link]",
                "unpin": "/unpin [msg id|link]",
                "del": "/del [msg id|link]",
                "purge": "/purge [msg id|link]",
            }[word]
            return await proxy.reply(
                members_settings_admin.admin_rights._mod_note("ℹ️", f"Usage: <code>{html.escape(usage)}</code>"),
                parse_mode="HTML",
            )
        mid = await _panel_message_ref(args[0], chat_id)
        if word == "pin":
            loud = any(a.lower() == "loud" for a in args[1:])
            await boot_config.bot.pin_chat_message(chat_id, mid, disable_notification=not loud)
            return await proxy.reply(
                couple_search_moderation._mod_card(
                    "📌",
                    "message pinned",
                    [("🏷", "group", html.escape(proxy.chat.title)), ("🔔", "notify", "everyone" if loud else "silent")],
                ),
                parse_mode="HTML",
            )
        if word == "unpin":
            await boot_config.bot.unpin_chat_message(chat_id, mid)
            return await proxy.reply(
                couple_search_moderation._mod_card(
                    "📍", "message unpinned", [("🏷", "group", html.escape(proxy.chat.title))]
                ),
                parse_mode="HTML",
            )
        if word == "del":
            if await couple_search_moderation._api_retry(lambda: boot_config.bot.delete_message(chat_id, mid)):
                return await proxy.reply(
                    couple_search_moderation._mod_card(
                        "🗑", "message deleted", [("🏷", "group", html.escape(proxy.chat.title))]
                    ),
                    parse_mode="HTML",
                )
            return await proxy.reply(
                members_settings_admin.admin_rights._mod_note(
                    "❌", style.reply_line("delete_failed")
                ),
                parse_mode="HTML",
            )
        # purge: Telegram can't tell us the newest id, so a throw-away silent message marks the end
        probe = await boot_config.bot.send_message(chat_id, "🧹", disable_notification=True)
        start_id = max(mid, probe.message_id - broadcast_massmod.shared_state.PURGE_MAX_MESSAGES + 1)
        preview = await spaces_registry._preview_messages(
            chat_id, list(range(start_id, probe.message_id))
        )  # read before deleting
        await _panel_delete_range(chat_id, start_id, probe.message_id)
        rows = [
            ("🏷", "group", html.escape(proxy.chat.title)),
            ("🗑", "deleted", f"<b>{len(range(start_id, probe.message_id))}</b> message ids"),
        ]
        body = ""
        if preview:
            body = "\n<blockquote expandable>" + "\n".join(preview) + "</blockquote>"
        elif preview is None:
            rows.append(
                (
                    "ℹ️",
                    "preview",
                    members_settings_admin.admin_rights._sc_html("set MTPROTO_USER_SESSION to see who wrote each one"),
                )
            )
        await proxy.reply(couple_search_moderation._mod_card("🧹", "purge done", rows) + body, parse_mode="HTML")
    except ValueError:
        await proxy.reply(members_settings_admin.admin_rights._mod_note("ℹ️", style.reply_line("bad_input")), parse_mode="HTML")
    except TelegramAPIError as e:
        await proxy.reply(_panel_api_note(word, e), parse_mode="HTML")


def _panel_session(user_id: int) -> dict | None:
    session = spaces_registry.panel_sessions.get(user_id)
    if session and time.time() - session["at"] > spaces_registry.PANEL_SESSION_TTL:
        spaces_registry.panel_sessions.pop(user_id, None)
        return None
    return session


async def _panel_dm_command_active(message: Message) -> bool:
    user = message.from_user
    if message.chat.type != "private" or user is None or not boot_config.is_bot_owner_id(user.id):
        return False
    word = broadcast_massmod.mod_menu._command_word(message)
    if word == "stop":
        return True
    if word not in panel_core._PANEL_COMMANDS:
        return False
    if word in ("send", "react") or _panel_session(user.id) is not None:
        return True
    return word in panel_core._PANEL_LINK_COMMANDS and bool(_TME_LINK.search(message.text or ""))


@boot_config.dp.message(F.chat.type == "private", F.text.startswith("/"), _panel_dm_command_active)
async def cmd_panel_action(message: Message):
    user = message.from_user
    if not boot_config.is_bot_owner_id(user.id):
        return
    session = _panel_session(user.id)
    word = broadcast_massmod.mod_menu._command_word(message)
    cancelled_capture = (
        word == "stop" and broadcast_massmod.shared_state.capture_sessions.pop(user.id, None) is not None
    )
    if word != "stop" and not panel_core._mod_has(user.id, "groups"):
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "🔒", style.replies.pick_fmt("perm_label", label="group management")
            ),
            parse_mode="HTML",
        )
    if word == "stop" and session is None:
        stopped = []
        for cid in list(mass_actions_members.mass_kick_ban._mass_running):
            mass_actions_members.mass_kick_ban._mass_cancel.add(cid)
            stopped.append(f"mass action in {cid}")
        for cid, task in list(mass_actions_members.mass_delall.delall_tasks.items()):
            if task is not None and not task.done():
                task.cancel()
                stopped.append(f"delete-all in {cid}")
        if broadcast_massmod.broadcast_send._broadcast_running:
            broadcast_massmod.broadcast_send._broadcast_cancel = True
            stopped.append("broadcast")
        if cancelled_capture:
            stopped.append("multi-send")
        return await message.reply(
            couple_search_moderation._mod_card(
                "⛔", "stopped", [("✅", "stopped", ", ".join(stopped) or "nothing was running")]
            ),
            parse_mode="HTML",
        )
    chat_id = session["chat_id"] if session else None
    link_only = False
    if word in panel_core._PANEL_LINK_COMMANDS:
        args = (message.text or "").split()[1:]
        if word == "react":
            link_arg = next((a for a in args if _TME_LINK.search(a)), None)
        elif word == "send":
            if args and _TME_LINK.search(args[0]):
                link_arg = args[0]
            elif len(args) == 2 and args[0].isdigit() and _TME_LINK.search(args[1]):
                link_arg = args[1]  # /send <n> <link>
            else:
                link_arg = None
        else:
            link_arg = args[0] if args and not args[0].isdigit() else None
        if link_arg:  # a message link was given
            try:
                link_chat, _ = await _panel_parse_link(link_arg)
            except ValueError:
                return await message.reply(
                    members_settings_admin.admin_rights._mod_note("ℹ️", style.reply_line("bad_input")), parse_mode="HTML"
                )
            if chat_id is not None and link_chat != chat_id:
                return await message.reply(
                    members_settings_admin.admin_rights._mod_note(
                        "⚠️",
                        style.reply_line("link_other_group"),
                    ),
                    parse_mode="HTML",
                )
            if chat_id is None:
                chat_id, link_only = link_chat, True
    if chat_id is None:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note(
                "ℹ️",
                "Pick a group in /panel first, or include a message link:\n<code>/send &lt;message link&gt; &lt;text&gt;</code> replies to that message.\n<code>/react &lt;emoji&gt; &lt;message link&gt;</code> reacts to it.",
            ),
            parse_mode="HTML",
        )
    check = await panel_groups._panel_validate_group(
        chat_id,
        panel_core._PANEL_RIGHTS.get(word),
        require_admin=(word not in ("send", "react")),
        allow_unregistered=link_only,
    )
    if not check.ok:
        return await message.reply(
            members_settings_admin.admin_rights._mod_note("⚠️", html.escape(check.error)), parse_mode="HTML"
        )
    if session:
        session["at"] = time.time()
        session["title"] = check.title
    proxy = _PanelProxy(message, chat_id, check.title, _panel_forwarded_user(message))
    if word == "stop":
        stopped = ["multi-send"] if cancelled_capture else []
        if chat_id in mass_actions_members.mass_kick_ban._mass_running:
            mass_actions_members.mass_kick_ban._mass_cancel.add(chat_id)
            stopped.append("mass action")
        task = mass_actions_members.mass_delall.delall_tasks.get(chat_id)
        if task is not None and not task.done():
            task.cancel()
            stopped.append("delete all")
        return await proxy.reply(
            couple_search_moderation._mod_card(
                "⛔",
                "stop",
                [
                    ("🏷", "group", html.escape(check.title)),
                    ("✅", "stopped", ", ".join(stopped) or "nothing was running"),
                ],
            ),
            parse_mode="HTML",
        )
    if word == "send":
        return await _panel_send_command(proxy)
    if word == "react":
        return await _panel_react_command(proxy)
    if word in ("pin", "unpin", "unpinall", "del", "purge"):
        return await _panel_message_command(proxy, word)
    handlers = {
        "ban": broadcast_massmod.mod_actions.cmd_ban,
        "unban": broadcast_massmod.mod_actions.cmd_unban,
        "kick": broadcast_massmod.mod_actions.cmd_kick,
        "mute": broadcast_massmod.mod_actions.cmd_mute,
        "unmute": broadcast_massmod.mod_actions.cmd_unmute,
        "promote": mass_actions_members.promote_warn.cmd_promote,
        "demote": mass_actions_members.promote_warn.cmd_demote,
        "adminlist": broadcast_massmod.admin_tools.cmd_adminlist,
        "tban": broadcast_massmod.mod_menu.cmd_tban,
        "tmute": broadcast_massmod.mod_menu.cmd_tmute,
    }
    await handlers[word](proxy)
