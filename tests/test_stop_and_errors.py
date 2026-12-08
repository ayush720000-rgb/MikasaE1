"""/stop covers the Hack game, and moderation failures show the real reason instead of the generic line."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from tests import support

support.install()

from bot.mikasa_parts import hack_game  # noqa: E402
from bot.mikasa_parts.bits_games_greetings_spam import spam_stop  # noqa: E402
from bot.mikasa_parts.members_settings_admin import admin_rights  # noqa: E402

CHAT = -1002
HOST = 11
OTHER = 22


def _msg(uid, chat_id=CHAT):
    user = SimpleNamespace(id=uid, full_name=f"user{uid}", first_name="x", is_bot=False, is_deleted=False)
    replies = []

    async def reply(text, **_):
        replies.append(text)

    return SimpleNamespace(
        from_user=user,
        chat=SimpleNamespace(id=chat_id, type="supergroup"),
        text="/stop",
        reply=reply,
        bot=None,
        replies=replies,
    )


class TelegramAPIError(Exception):
    """Stand-in with the same shape as aiogram's (name and .message)."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class TelegramRetryAfter(TelegramAPIError):
    def __init__(self, message, retry_after):
        super().__init__(message)
        self.retry_after = retry_after


class TelegramNetworkError(TelegramAPIError):
    pass


def _api(msg):
    return TelegramAPIError(msg)


class StopCoversHackTests(unittest.TestCase):
    def setUp(self):
        hack_game._games.clear()
        hack_game._games[CHAT] = {"host_id": HOST, "secret": 5, "length": 3, "reward": 1000}

    def _run_stop(self, uid, is_mod):
        msg = _msg(uid)
        with (
            mock.patch.object(spam_stop.members_settings_admin.admin_rights, "is_admin", mock.AsyncMock(return_value=is_mod)),
            mock.patch.object(spam_stop.boot_config, "OWNER_ID", -1),
        ):
            asyncio.run(spam_stop._cmd_stop(msg))
        return msg.replies[-1]

    def test_host_stops_hack(self):
        text = self._run_stop(HOST, is_mod=False)
        self.assertNotIn(CHAT, hack_game._games)
        self.assertIn("Hack", text)

    def test_other_member_cannot_stop_hack(self):
        text = self._run_stop(OTHER, is_mod=False)
        self.assertIn(CHAT, hack_game._games)
        self.assertIn("Hack", text)

    def test_admin_stops_hack(self):
        self._run_stop(OTHER, is_mod=True)
        self.assertNotIn(CHAT, hack_game._games)


class ModFailureTests(unittest.TestCase):
    def test_admin_target_gets_specific_reason(self):
        text = admin_rights._mod_fail(
            "Ban", _api("Bad Request: not enough rights to restrict/demote the chat administrator")
        )
        self.assertIn("🛡", text)  # admin-target note, not the generic line

    def test_missing_rights_gets_specific_reason(self):
        text = admin_rights._mod_fail("Ban", _api("Bad Request: not enough rights to restrict members"))
        self.assertNotIn("Something went wrong", text)

    def test_user_not_in_group(self):
        text = admin_rights._mod_fail("Ban", _api("Bad Request: user not found"))
        self.assertNotIn("Something went wrong", text)

    def test_rate_limit_and_network(self):
        text = admin_rights._mod_fail("Ban", TelegramRetryAfter("Flood", retry_after=5))
        self.assertNotIn("Something went wrong", text)
        text = admin_rights._mod_fail("Ban", TelegramNetworkError("conn reset"))
        self.assertNotIn("Something went wrong", text)

    def test_unknown_error_still_uses_generic_line(self):
        text = admin_rights._mod_fail("Ban", _api("Bad Request: something strange happened"))
        self.assertIn(
            text,
            [f"<blockquote>{admin_rights._sc_html(line)}</blockquote>" for line in admin_rights.OOPS_LINES],
        )


if __name__ == "__main__":
    unittest.main()
