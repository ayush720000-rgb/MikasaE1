"""Economy command helpers: amount parsing, the cooldown text, and Telegram text offsets."""

import unittest

from tests import support

support.install()

from bot.mikasa_parts.economy_chain_actions import econ_core, econ_menu  # noqa: E402


class AmountParsingTests(unittest.TestCase):
    def test_accepts_plain_positive_whole_numbers(self):
        self.assertEqual(econ_core._parse_positive_integer("12"), 12)
        self.assertEqual(econ_core._parse_positive_integer("007"), 7)

    def test_rejects_zero_negative_decimal_empty_and_huge(self):
        for bad in ("0", "-3", "1.5", "", "abc", "9" * 19):
            with self.subTest(value=bad):
                self.assertIsNone(econ_core._parse_positive_integer(bad))


class CooldownTextTests(unittest.TestCase):
    def test_rounds_up_to_whole_minutes(self):
        self.assertEqual(econ_menu._format_remaining(30), "1m")
        self.assertEqual(econ_menu._format_remaining(59), "1m")
        self.assertEqual(econ_menu._format_remaining(61), "2m")
        self.assertEqual(econ_menu._format_remaining(0), "1m")

    def test_hours_and_minutes(self):
        self.assertEqual(econ_menu._format_remaining(3600), "1h")
        self.assertEqual(econ_menu._format_remaining(3660), "1h 1m")


class TelegramOffsetTests(unittest.TestCase):
    """Telegram entity offsets count UTF-16 units; emoji take two of them."""

    def test_plain_text_offsets_match_indexes(self):
        self.assertEqual(econ_core._utf16_offset_to_index("abc", 0), 0)
        self.assertEqual(econ_core._utf16_offset_to_index("abc", 1), 1)

    def test_an_emoji_counts_as_two_units(self):
        self.assertEqual(econ_core._utf16_offset_to_index("😀a", 2), 1)
        self.assertEqual(econ_core._utf16_offset_to_index("😀a", 3), 2)

    def test_an_offset_past_the_end_returns_the_length(self):
        self.assertEqual(econ_core._utf16_offset_to_index("ab", 99), 2)


if __name__ == "__main__":
    unittest.main()
