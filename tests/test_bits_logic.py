"""Bits economy and WordChain rules: levels, points, the leaderboard, and chain timing."""

import unittest

from tests import support

support.install()

from bot.mikasa_parts.bits_storage import bits_config, bits_io, chain_text, leaderboard  # noqa: E402


class LevelsAndPointsTests(unittest.TestCase):
    def test_xp_under_one_level_does_not_level_up(self):
        profile = {}
        self.assertEqual(bits_io._award_xp(profile, 50), 0)
        self.assertEqual(profile["xp"], 50)
        self.assertEqual(profile["level"], 0)

    def test_every_100_xp_is_one_level(self):
        profile = {"xp": 50, "level": 0}
        self.assertEqual(bits_io._award_xp(profile, 50), 1)
        self.assertEqual(profile["level"], 1)

    def test_a_big_award_can_skip_several_levels(self):
        profile = {"xp": 0, "level": 0}
        self.assertEqual(bits_io._award_xp(profile, 250), 2)
        self.assertEqual(profile["level"], 2)

    def test_negative_and_junk_xp_never_reduce_progress(self):
        profile = {"xp": 120, "level": 1}
        self.assertEqual(bits_io._award_xp(profile, -500), 0)
        self.assertEqual(profile["xp"], 120)
        profile = {"xp": "junk"}
        self.assertEqual(bits_io._award_xp(profile, None), 0)
        self.assertEqual(profile["xp"], 0)

    def test_economy_action_xp_is_bounded(self):
        self.assertEqual(bits_io._xp_for_value(0), 0)
        self.assertEqual(bits_io._xp_for_value(-40), 0)
        self.assertEqual(bits_io._xp_for_value(1), 1)
        self.assertEqual(bits_io._xp_for_value(100), 10)
        self.assertEqual(bits_io._xp_for_value(10**9), 100)

    def test_game_points_add_up_and_never_go_negative(self):
        profile = {}
        bits_io._award_points(profile)
        self.assertEqual(profile["points"], bits_io.GAME_POINTS_PER_CORRECT)
        bits_io._award_points(profile, -10)
        self.assertEqual(profile["points"], bits_io.GAME_POINTS_PER_CORRECT)


class SafeIntTests(unittest.TestCase):
    def test_converts_numbers_and_numeric_text(self):
        self.assertEqual(bits_config._safe_int("12"), 12)
        self.assertEqual(bits_config._safe_int(3.9), 3)

    def test_bad_values_fall_back_to_the_default(self):
        self.assertEqual(bits_config._safe_int(None), 0)
        self.assertEqual(bits_config._safe_int("x"), 0)
        self.assertEqual(bits_config._safe_int("x", default=5), 5)


class LeaderboardTests(unittest.TestCase):
    def test_medals_for_the_top_three(self):
        self.assertEqual(leaderboard._leaderboard_medal(1), "🥇")
        self.assertEqual(leaderboard._leaderboard_medal(2), "🥈")
        self.assertEqual(leaderboard._leaderboard_medal(3), "🥉")

    def test_keycap_numbers_then_plain_rank(self):
        self.assertEqual(leaderboard._leaderboard_medal(4), "4️⃣")
        self.assertEqual(leaderboard._leaderboard_medal(10), "🔟")
        self.assertEqual(leaderboard._leaderboard_medal(11), "#11")

    def test_xp_row_shows_the_level_derived_from_xp(self):
        text = leaderboard._lb_value({"xp": 250}, "xp")
        self.assertIn("ʟᴠ 2", text)
        self.assertIn("250", text)


class FancyTextTests(unittest.TestCase):
    def test_small_caps_ignore_case(self):
        self.assertEqual(bits_config._small_caps("Mikasa"), bits_config._small_caps("MIKASA"))
        self.assertNotEqual(bits_config._small_caps("mikasa"), "mikasa")

    def test_bold_serif_maps_letters_to_the_math_bold_block(self):
        self.assertEqual(bits_config._bold_serif("A"), "\U0001d400")

    def test_bold_sans_changes_text(self):
        self.assertNotEqual(bits_config._bold_sans("Hi"), "Hi")


class ChainTimingTests(unittest.TestCase):
    def test_rounds_1_to_5_get_40_seconds(self):
        for rnd in (1, 5):
            self.assertEqual(chain_text._chain_turn_seconds({"round": rnd}), 40, rnd)

    def test_rounds_6_to_10_get_30_seconds(self):
        for rnd in (6, 10):
            self.assertEqual(chain_text._chain_turn_seconds({"round": rnd}), 30, rnd)

    def test_round_11_onwards_gets_the_15_second_floor(self):
        for rnd in (11, 20, 500):
            self.assertEqual(chain_text._chain_turn_seconds({"round": rnd}), 15, rnd)

    def test_missing_or_bad_round_counts_as_round_one(self):
        self.assertEqual(chain_text._chain_turn_seconds({}), 40)
        self.assertEqual(chain_text._chain_turn_seconds({"round": "junk"}), 40)


if __name__ == "__main__":
    unittest.main()
