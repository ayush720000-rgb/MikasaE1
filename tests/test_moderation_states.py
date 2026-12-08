"""Moderation pre-checks: the reply must describe the target's real state, never a permission problem."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from bot.mikasa_parts import replies, style
from bot.mikasa_parts.members_settings_admin import mod_state


def _member(status, can_send=None):
    return SimpleNamespace(status=status, can_send_messages=can_send)


class VerdictTests(unittest.TestCase):
    def test_unmute_on_admin_says_not_muted_not_admin_error(self):
        emoji, line = mod_state._verdict("unmute", "administrator", None)
        self.assertIn(line, replies.POOLS["not_muted"])
        self.assertNotIn(line, replies.POOLS["admin_protected"])

    def test_unmute_on_plain_member_says_not_muted(self):
        self.assertIn(mod_state._verdict("unmute", "member", None)[1], replies.POOLS["not_muted"])

    def test_unmute_really_muted_member_goes_ahead(self):
        self.assertIsNone(mod_state._verdict("unmute", "restricted", False))

    def test_mute_already_muted_says_already_muted(self):
        self.assertIn(mod_state._verdict("mute", "restricted", False)[1], replies.POOLS["already_muted"])

    def test_mute_normal_member_goes_ahead(self):
        self.assertIsNone(mod_state._verdict("mute", "member", None))

    def test_mute_admin_is_admin_protected(self):
        self.assertIn(mod_state._verdict("mute", "administrator", None)[1], replies.POOLS["admin_mute"])

    def test_unban_member_says_not_banned(self):
        self.assertIn(mod_state._verdict("unban", "member", None)[1], replies.POOLS["not_banned"])

    def test_unban_banned_goes_ahead(self):
        self.assertIsNone(mod_state._verdict("unban", "kicked", None))

    def test_ban_already_banned(self):
        self.assertIn(mod_state._verdict("ban", "kicked", None)[1], replies.POOLS["already_banned"])

    def test_promote_owner_and_admin(self):
        self.assertIn(mod_state._verdict("promote", "creator", None)[1], replies.POOLS["already_owner"])
        self.assertIn(mod_state._verdict("promote", "administrator", None)[1], replies.POOLS["already_admin"])

    def test_demote_plain_member_not_admin(self):
        self.assertIn(mod_state._verdict("demote", "member", None)[1], replies.POOLS["not_admin_target"])

    def test_demote_owner_protected(self):
        self.assertIn(mod_state._verdict("demote", "creator", None)[1], replies.POOLS["owner_protected"])

    def test_left_member_not_in_group(self):
        self.assertIn(mod_state._verdict("kick", "left", None)[1], replies.POOLS["not_in_group"])

    def test_unknown_action_never_blocks(self):
        self.assertIsNone(mod_state._verdict("something_else", "creator", None))


class BlockedTests(unittest.TestCase):
    def test_blocked_uses_live_state(self):
        fake_bot = mock.Mock()
        fake_bot.get_chat_member = mock.AsyncMock(return_value=_member("administrator"))
        message = SimpleNamespace(chat=SimpleNamespace(id=-100))
        with mock.patch.object(mod_state.boot_config, "bot", fake_bot):
            html = asyncio.run(mod_state.blocked(message, "unmute", 42))
        self.assertIsNotNone(html)
        self.assertIn("blockquote", html)
        self.assertTrue(any(style.sc_html(line) in html for line in replies.POOLS["not_muted"]))

    def test_unreadable_state_lets_telegram_decide(self):
        fake_bot = mock.Mock()
        fake_bot.get_chat_member = mock.AsyncMock(side_effect=RuntimeError("boom"))
        message = SimpleNamespace(chat=SimpleNamespace(id=-100))
        with mock.patch.object(mod_state.boot_config, "bot", fake_bot):
            self.assertIsNone(asyncio.run(mod_state.blocked(message, "unmute", 42)))


class LineQualityTests(unittest.TestCase):
    def test_moderation_lines_are_short_and_technical_free(self):
        banned_words = ("telegram", "api", "quota", "exception", "bad request", "status", "groq", "gemini")
        for kind in ("admin_mute", "admin_ban", "admin_kick", "admin_protected", "already_muted", "not_muted",
                     "already_banned", "banned_here", "not_banned", "not_in_group", "already_owner",
                     "already_admin", "owner_protected", "not_admin_target", "not_pinned",
                     "pin_reply_needed", "no_target"):
            for line in replies.POOLS[kind]:
                self.assertLessEqual(len(line), 90, line)
                for word in banned_words:
                    self.assertNotIn(word, line.lower(), f"{kind}: {line}")

    def test_picker_never_repeats_back_to_back(self):
        seq = [replies.pick("not_muted") for _ in range(20)]
        self.assertTrue(all(a != b for a, b in zip(seq, seq[1:], strict=False)))


if __name__ == "__main__":
    unittest.main()
