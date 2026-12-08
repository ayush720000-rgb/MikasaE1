"""Game rules: hints, answer checks, the hush and wordseek games, and the content data."""

import unittest

from tests import support

support.install()

from bot.games import game_data, game_data_hush, local_games  # noqa: E402
from bot.games.emojiguess import emoji_puzzles  # noqa: E402
from bot.mikasa_parts.games_menu_hush import hush_game  # noqa: E402
from bot.mikasa_parts.scramble_wordseek import scramble_game  # noqa: E402


class EmojiGuessTests(unittest.TestCase):
    def test_hint_reveals_the_first_n_letters_only(self):
        hint = emoji_puzzles.make_hint("hello world", 2)
        self.assertTrue(hint.startswith("H E"))
        self.assertEqual(hint.count("＿"), 8)

    def test_hint_never_shows_the_whole_answer(self):
        self.assertEqual(emoji_puzzles.max_hints("hello"), 4)
        self.assertEqual(emoji_puzzles.max_hints("a"), 1)

    def test_single_word_answer_check(self):
        self.assertTrue(emoji_puzzles._is_single_word_answer("hello"))
        self.assertTrue(emoji_puzzles._is_single_word_answer("don't"))
        self.assertFalse(emoji_puzzles._is_single_word_answer("two words"))
        self.assertFalse(emoji_puzzles._is_single_word_answer("abc123"))
        self.assertFalse(emoji_puzzles._is_single_word_answer("a" * 25))

    def test_model_json_is_parsed_even_with_think_blocks_and_fences(self):
        raw = '<think>let me see</think>```json\n{"answer": "moon"}\n```'
        self.assertEqual(emoji_puzzles._parse_json_object(raw), {"answer": "moon"})

    def test_bad_model_output_gives_none(self):
        self.assertIsNone(emoji_puzzles._parse_json_object("no json here"))
        self.assertIsNone(emoji_puzzles._parse_json_object("[1, 2]"))
        self.assertIsNone(emoji_puzzles._parse_json_object(None))


class WordScrambleTests(unittest.TestCase):
    def test_hint_shows_the_first_letters(self):
        self.assertEqual(scramble_game._hint_text("tiger", 2), "T I ＿ ＿ ＿")

    def test_confirmation_is_valid_only_for_its_round_and_time(self):
        pending = {"round": 3, "expires_at": 100.0}
        self.assertTrue(scramble_game._hint_confirmation_valid(pending, 3, 50.0))
        self.assertFalse(scramble_game._hint_confirmation_valid(pending, 3, 150.0))
        self.assertFalse(scramble_game._hint_confirmation_valid(pending, 4, 50.0))
        self.assertFalse(scramble_game._hint_confirmation_valid(None, 3, 50.0))

    def test_generated_words_never_leak_into_their_own_hint(self):
        for word, hint in local_games.scramble_words("easy", 5):
            self.assertNotIn(word, hint.lower())

    def test_a_large_valid_list_restricts_the_words(self):
        pool = [word for word, _hint, _cat in local_games._scramble_pool("easy", None, None)]
        valid = set(pool[:60])
        self.assertGreaterEqual(len(valid), 40)
        for word, _hint in local_games.scramble_words("easy", 3, valid=valid):
            self.assertIn(word, valid)

    def test_a_small_valid_list_falls_back_to_the_full_pool(self):
        rows = local_games.scramble_words("easy", 3, valid=["tiger", "zebra"])
        self.assertTrue(rows)


class HushTests(unittest.TestCase):
    def test_mask_shows_only_revealed_positions(self):
        self.assertEqual(hush_game._hush_mask("moon", {0, 3}), "M ＿ ＿ N")

    def test_hush_never_reveals_the_whole_word(self):
        self.assertEqual(hush_game._hush_max_hints("moon"), 3)
        self.assertEqual(hush_game._hush_max_hints("a"), 1)


class WordSeekTests(unittest.TestCase):
    def test_hints_never_contain_the_answer(self):
        """Regression: some hint templates contained the answer ("first", "vowel", ...)."""
        for word in game_data.WORDSEEK_ANSWERS.split():
            for number in range(1, 13):
                with self.subTest(word=word, hint=number):
                    self.assertNotIn(word, local_games.wordseek_hint(word, number).lower())

    def test_hints_are_text(self):
        self.assertTrue(local_games.wordseek_hint("planet", 1))


class RapidTypingTests(unittest.TestCase):
    def test_easy_needs_three_to_nine_lowercase_words(self):
        self.assertTrue(local_games.validate_rapid("easy", "the cat sat on mat"))
        self.assertFalse(local_games.validate_rapid("easy", "The cat sat"))
        self.assertFalse(local_games.validate_rapid("easy", "the  cat sat"))

    def test_medium_needs_capital_and_full_stop(self):
        self.assertTrue(local_games.validate_rapid("medium", "The cat sat on the big warm mat."))
        self.assertFalse(local_games.validate_rapid("medium", "The cat sat on the mat"))

    def test_unknown_difficulty_is_rejected(self):
        self.assertFalse(local_games.validate_rapid("insane", "The cat sat on the mat."))

    def test_word_check_respects_length(self):
        self.assertTrue(local_games._is_word("owl", 3, 5))
        self.assertFalse(local_games._is_word("ow", 3, 5))
        self.assertFalse(local_games._is_word("ow1", 3, 5))

    def test_articles_are_corrected(self):
        self.assertEqual(local_games._fix_articles("a owl and an egg"), "an owl and an egg")

    def test_repetition_rate_counts_repeats_in_the_window(self):
        self.assertEqual(local_games.repetition_rate([], 3), 0.0)
        self.assertEqual(local_games.repetition_rate(["a", "b", "a", "c"], 3), 0.25)

    def test_near_duplicate_sentences_are_caught(self):
        self.assertTrue(local_games._near_dup("the cat sat on the mat", ["the cat sat on a mat"]))
        self.assertFalse(local_games._near_dup("the cat sat", ["a dog ran far"]))


class ContentDataTests(unittest.TestCase):
    def test_every_hush_entry_passes_its_own_rules(self):
        for difficulty, entries in game_data_hush.HUSH_ENTRIES.items():
            for entry in entries:
                with self.subTest(difficulty=difficulty, word=entry.get("word")):
                    self.assertTrue(local_games._hush_valid(entry))

    def test_scramble_words_are_lowercase_letters_with_hints(self):
        for name, (emoji, hints, words) in game_data.SCRAMBLE_CATEGORIES.items():
            self.assertTrue(emoji, name)
            self.assertTrue(hints, name)
            for word in words.split():
                with self.subTest(category=name, word=word):
                    self.assertTrue(word.isascii() and word.isalpha() and word.islower())

    def test_wordseek_answers_are_lowercase_letters(self):
        words = game_data.WORDSEEK_ANSWERS.split()
        self.assertGreater(len(words), 100)
        for word in words:
            self.assertTrue(word.isascii() and word.isalpha() and word.islower(), word)


if __name__ == "__main__":
    unittest.main()
