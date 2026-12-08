"""Last-resort error handler: log every unhandled error and reply with a specific, friendly message.

Part of bot/mikasa_parts/ (one of several parts).

The reply depends on what went wrong:
  * the bot lacks a right in the chat            -> says which kind of admin right is missing
  * Telegram rejects the bot outright            -> says the bot is not allowed to act there
  * a user, chat or message cannot be found       -> asks for a reply or a valid @username / ID
  * the input is rejected (too long, bad format)  -> says how to fix it
  * Telegram rate-limits the bot                  -> says how long to wait
  * the network drops                             -> asks to retry
  * anything else                                 -> reports an internal error and that it was logged
Wrong command usage is handled by usage_text(), which handlers call with the right syntax.
"""

import logging
import re

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.types import ErrorEvent

from . import boot_config
from . import style

# Telegram errors that are harmless noise (e.g. double-clicking a button). Logged, never shown.
_BENIGN = (
    "message is not modified",
    "query is too old",
    "message to delete not found",
    "message can't be deleted",
)
_RIGHTS = (
    "not enough rights",
    "need administrator rights",
    "chat_admin_required",
    "not an administrator",
    "have no rights",
    "can't restrict",
    "rights to",
)
_NOT_FOUND = (
    "user not found",
    "user_id_invalid",
    "participant_id_invalid",
    "peer_id_invalid",
    "chat not found",
    "message to reply not found",
    "message to edit not found",
    "message to delete not found",
)
_BAD_INPUT = (
    "can't parse entities",
    "message is too long",
    "message text is empty",
    "button_data_invalid",
    "wrong file identifier",
    "wrong http url",
)


def usage_text(syntax: str, example: str) -> str:
    """Reply for a command used wrongly. Handlers send it with parse_mode='HTML'."""
    return style.usage_card(syntax, example)


def friendly_error(exc: BaseException) -> tuple[str, str]:
    """Return (emoji, human line) for an error. The line never contains the real error text."""
    text = str(exc).casefold()  # used only to choose the line; never shown
    if isinstance(exc, TelegramForbiddenError):
        return ("🔒", style.reply_line("forbidden"))
    if isinstance(exc, TelegramRetryAfter):
        return ("⏳", style.reply_line("retry"))
    if isinstance(exc, TelegramNetworkError):
        return ("📡", style.reply_line("network"))
    if isinstance(exc, TelegramBadRequest):
        if any(b in text for b in _RIGHTS):
            return ("🔒", style.reply_line("no_rights"))
        if any(b in text for b in _NOT_FOUND):
            return ("🔎", style.reply_line("not_found"))
        if any(b in text for b in _BAD_INPUT):
            return ("✏️", style.reply_line("bad_input"))
    return ("🥀", style.reply_line("technical"))


def _plain(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


@boot_config.dp.errors()
async def on_unhandled_error(event: ErrorEvent):
    exc = event.exception
    update = event.update
    if isinstance(exc, TelegramBadRequest) and any(b in str(exc).casefold() for b in _BENIGN):
        logging.debug("Ignored benign Telegram error: %s", exc)
        return True
    logging.error("Unhandled error on update %s", getattr(update, "update_id", "?"), exc_info=exc)
    title, detail = friendly_error(exc)
    try:
        if update.message is not None:
            await update.message.reply(style.note(title, detail), parse_mode="HTML")
        elif update.callback_query is not None:
            await update.callback_query.answer(_plain(detail)[:190], show_alert=False)
    except Exception:
        logging.warning("Could not send the friendly error line", exc_info=True)
    return True
