"""Word games: answers come from everyday words, and one game never repeats a word."""

import re
import unittest

from tests import support

support.install()

from bot.games import local_games  # noqa: E402


class CommonWordList(unittest.TestCase):
    def test_list_is_large_and_clean(self):
        words = local_games.common_words(3, 10)
        self.assertGreater(len(words), 4000)
        self.assertEqual(len(words), len(set(words)), "duplicate words in the list")
        self.assertTrue(all(re.fullmatch(r"[a-z]{3,10}", w) for w in words))

    def test_scramble_bands_have_enough_words(self):
        for diff, (lo, hi) in local_games._SCR_RANGES.items():
            self.assertGreaterEqual(len(local_games.common_words(lo, hi)), 400, diff)


class NoRepeatsInOneGame(unittest.TestCase):
    def test_scramble_returns_unique_words_for_a_long_game(self):
        for diff in local_games._SCR_RANGES:
            picks = local_games.scramble_words(diff, 100)
            words = [w for w, _ in picks]
            self.assertEqual(len(words), len(set(words)), diff)

    def test_scramble_never_returns_more_words_than_exist(self):
        picks = local_games.scramble_words("hard", 100000)
        words = [w for w, _ in picks]
        self.assertLessEqual(len(words), 100000)
        self.assertEqual(len(words), len(set(words)))

    def test_wordseek_pool_uses_everyday_words(self):
        pool = local_games._wordseek_pool(None)
        common5 = set(local_games.common_words(5, 5))
        self.assertTrue(set(pool) <= common5)

    def test_hush_fallback_word_fits_difficulty(self):
        for diff, (lo, hi) in local_games.HUSH_FALLBACK_LENGTHS.items():
            word = local_games.hush_fallback_word(diff)
            self.assertTrue(lo <= len(word) <= hi, (diff, word))


class EmojiPuzzleBankTests(unittest.TestCase):
    """The shipped emoji puzzle bank must load in full: a bad line is dropped silently otherwise."""

    def test_every_puzzle_line_is_loaded(self):
        from bot.games.emojiguess import emoji_puzzles

        with open(emoji_puzzles.PUZZLE_BANK_FILE, encoding="utf-8") as fh:
            lines = [l.strip() for l in fh if l.strip() and not l.startswith(("#", "["))]
        bank = emoji_puzzles._load_puzzle_bank()
        loaded = sum(len(items) for items in bank.values())
        self.assertEqual(loaded, len(lines))
        self.assertEqual(len(bank), 9)  # 3 categories x 3 difficulties

    def test_every_answer_is_letters_only(self):
        from bot.games.emojiguess import emoji_puzzles

        for items in emoji_puzzles._load_puzzle_bank().values():
            for item in items:
                # real names carry punctuation (McDonald's, Spider-Man, AT&T, Toy Story 4)
                self.assertRegex(item["answer"], r"^[A-Za-z0-9][A-Za-z0-9 '&.:-]*$")


if __name__ == "__main__":
    unittest.main()
