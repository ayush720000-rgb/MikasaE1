"""One home for how Mikasa's messages look and how her errors are worded.

Everything here is pure text: no bot calls, no bot imports, so any module can use it without
circular imports. Other modules re-export these names under their old private names, so
existing call sites keep working.

Covers: small caps, HTML-safe small caps, one-line notices in blockquotes, compact usage
notices, the "something broke" lines, and turning known Telegram errors into honest notes.
"""

import html
import logging
import re

from . import replies

# ── Small caps ───────────────────────────────────────────────────────────────
SMALL_CAPS_MAP = str.maketrans(
    "abcdefghijklmnopqrstuvwxyz",
    "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ",
)


def small_caps(text: str) -> str:
    """Plain text in small caps. Use for every user-facing word."""
    return str(text).casefold().translate(SMALL_CAPS_MAP)


# Splits out HTML tags, entities and /commands so they are never small-capped (they must stay working).
_SC_SPLIT = re.compile(r"(<[^>]*>|&#?\w+;|/\w+)")


def sc_html(text: str) -> str:
    """Small caps for text that may contain HTML tags, entities and /commands; those stay untouched."""
    out = []
    for part in _SC_SPLIT.split(str(text)):
        if not part:
            continue
        out.append(part if _SC_SPLIT.fullmatch(part) else small_caps(part))
    return "".join(out)


# ── Notices ──────────────────────────────────────────────────────────────────
def blockquote(inner_html: str) -> str:
    """Wrap ready-made HTML in Mikasa's blockquote card."""
    return f"<blockquote>{inner_html}</blockquote>"


def note(emoji: str, text: str) -> str:
    """One-line notice: emoji plus small-capped text, inside a blockquote."""
    return blockquote(f"{emoji} {sc_html(text)}")


def usage_card(syntax: str, example: str) -> str:
    """Wrong-usage reply: the right syntax and one example, in Mikasa's blockquote style."""
    return blockquote(
        f"❌ <b>{sc_html('wrong usage')}</b>\n"
        f"┊ {sc_html('use')}: <code>{html.escape(syntax, quote=False)}</code>\n"
        f"┊ {sc_html('example')}: <code>{html.escape(example, quote=False)}</code>"
    )


def styled_usage(command: str, syntax: str, hint: str = "Usage") -> str:
    """Compact usage notice. The command syntax stays monospace and readable."""
    safe_command = html.escape(command, quote=False)
    safe_syntax = html.escape(syntax, quote=False)
    return blockquote(f"📌 <b>{sc_html(hint)}</b>\n<code>{safe_command} {safe_syntax}</code>")


# ── Something broke on our side ──────────────────────────────────────────────
# Users only ever see a human line from replies.py. The real error goes to the logs only.
OOPS_LINES = replies.POOLS["technical"]
reply_line = replies.pick


def oops_line() -> str:
    return replies.pick("technical")


def oops_log(e, where: str = "") -> None:
    logging.error(
        "Mikasa error%s: %r",
        f" during {where}" if where else "",
        e,
        exc_info=e if isinstance(e, BaseException) else None,
    )


def oops_note(e=None, where: str = "") -> str:
    """Cute blockquote for users. Logs the real error (if any) for us."""
    if e is not None:
        oops_log(e, where)
    return blockquote(sc_html(oops_line()))


def oops_plain(e, where: str = "") -> str:
    """Cute one-liner for alerts and card rows. Logs the real error."""
    oops_log(e, where)
    return oops_line()


# ── Telegram errors → honest notes ───────────────────────────────────────────
# Telegram error wording, lowercased. Checked in order: the admin-target wording also contains "rights".
ADMIN_TARGET_KEYS = ("chat owner", "chat creator", "chat administrator", "is an administrator")
RIGHTS_KEYS = (
    "not enough rights",
    "have no rights",
    "rights to ",
    "not enough right",
    "need to be administrator",
    "chat_admin_required",
)
MISSING_USER_KEYS = ("user not found", "participant_id_invalid", "user_not_participant", "user not participant", "peer_id_invalid")


def api_error_text(e: Exception) -> str:
    return html.escape(getattr(e, "message", None) or str(e))


def api_failure_note(e: Exception) -> str | None:
    """A human note for a known failure. None for anything unexpected."""
    kind = type(e).__name__  # by name, so it also works where aiogram is stubbed
    if kind == "TelegramRetryAfter":
        return note("⏳", replies.pick("retry"))
    if kind == "TelegramNetworkError":
        return note("📡", replies.pick("network"))
    low = api_error_text(e).casefold()
    if any(k in low for k in ADMIN_TARGET_KEYS):
        return note("🛡", replies.pick("admin_target"))
    if any(k in low for k in RIGHTS_KEYS):
        return note("❌", replies.pick("no_rights"))
    if any(k in low for k in MISSING_USER_KEYS):
        return note("ℹ️", replies.pick("not_found"))
    if any(k in low for k in ("no pinned message", "message to unpin not found", "pinned message not found")):
        return note("📍", replies.pick("not_pinned"))
    return None


def mod_fail(action: str, e: Exception) -> str:
    """Known Telegram failures get their real reason. Only unexpected errors get the generic line."""
    found = api_failure_note(e)
    if found is None:
        return oops_note(e, action)
    oops_log(e, action)  # keep the real error in the logs
    return found


# ── Game cards (guest mode, /chess, /ludo) ──────────────────────────────────
GAME_DIVIDER = "━━━━━━━━━━━━━━━━━━"
# One colour per launcher, used by /ludo, /chess, Guest Mode cards and the /games guide.
LUDO_BUTTON_STYLE = "danger"   # red
CHESS_BUTTON_STYLE = "primary"  # blue
CHESS_LINES = [
    "• ♔ ᴄʀᴇᴀᴛᴇ ᴏʀ ᴊᴏɪɴ ᴀ ʟᴏʙʙʏ",
    "• ♕ ᴘʟᴀʏ ᴀ ғʀɪᴇɴᴅ ᴏʀ ᴄʜᴇꜱꜱ ʙᴏᴛ",
    "• ♘ ᴛʜɪɴᴋ • ᴘʟᴀʏ • ᴄᴏɴǫᴜᴇʀ",
]


def game_card(title: str, lines: list[str], tagline: str) -> str:
    """The one card layout for every game launcher: bold title, divider, bullets, italic tagline.

    Returns the inner HTML. Wrap it with blockquote() or pass it to a Telegram rich message.
    """
    body = "\n".join(lines)
    return f"<b>{title}</b>\n{GAME_DIVIDER}\n{body}\n\n<i>{tagline}</i>"
