"""The shared style module: small caps, notices, and honest error notes."""

import unittest

from tests import support

support.install()

from bot.mikasa_parts import style  # noqa: E402
from bot.mikasa_parts.bits_storage import bits_config  # noqa: E402
from bot.mikasa_parts.members_settings_admin import admin_rights  # noqa: E402


class SmallCapsTests(unittest.TestCase):
    def test_letters_become_small_caps(self):
        self.assertEqual(style.small_caps("Hack"), "ʜᴀᴄᴋ")

    def test_old_names_still_point_at_the_shared_code(self):
        self.assertIs(bits_config._small_caps, style.small_caps)
        self.assertIs(admin_rights._sc_html, style.sc_html)
        self.assertIs(admin_rights._mod_note, style.note)

    def test_sc_html_keeps_tags_entities_and_commands(self):
        out = style.sc_html("<b>hi</b> &amp; /stop")
        self.assertIn("<b>", out)
        self.assertIn("</b>", out)
        self.assertIn("&amp;", out)
        self.assertIn("/stop", out)
        self.assertNotIn("stop", out.replace("/stop", ""))


class NoticeTests(unittest.TestCase):
    def test_note_is_a_blockquote_with_small_caps(self):
        out = style.note("🚫", "Only admins")
        self.assertTrue(out.startswith("<blockquote>🚫 "))
        self.assertTrue(out.endswith("</blockquote>"))
        self.assertIn("ᴏɴʟʏ", out)

    def test_styled_usage_escapes_syntax(self):
        out = style.styled_usage("/hack", "<digits>")
        self.assertIn("&lt;digits&gt;", out)
        self.assertNotIn("<digits>", out)


class GameCardTests(unittest.TestCase):
    def test_card_has_title_divider_one_bullet_per_line_and_tagline(self):
        out = style.game_card("🎲 ʟᴜᴅᴏ", ["• ᴘʟᴀʏ", "· ᴄʜɪʟʟ", "· ᴡɪɴ"], "tap below")
        self.assertTrue(out.startswith("<b>🎲 ʟᴜᴅᴏ</b>\n"))
        self.assertIn(style.GAME_DIVIDER, out)
        self.assertIn("\n• ᴘʟᴀʏ\n· ᴄʜɪʟʟ\n· ᴡɪɴ\n", out)
        self.assertTrue(out.endswith("<i>tap below</i>"))


class ErrorNoteTests(unittest.TestCase):
    def _err(self, msg, name="TelegramBadRequest"):
        return type(name, (Exception,), {})(msg)

    def test_known_failures_get_specific_notes(self):
        self.assertIn("🛡", style.mod_fail("Ban", self._err("not enough rights to restrict/demote the chat administrator")))
        self.assertIn("❌", style.mod_fail("Ban", self._err("not enough rights to restrict members")))

    def test_unexpected_errors_get_the_generic_line(self):
        out = style.mod_fail("Ban", self._err("something strange"))
        self.assertIn(out, [style.blockquote(style.sc_html(line)) for line in style.OOPS_LINES])


if __name__ == "__main__":
    unittest.main()
