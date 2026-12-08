"""Every reply pool line is human: short, no technical or config words, and placeholders fill cleanly."""

import unittest

from bot.mikasa_parts import replies

LEAK_WORDS = ("telegram", "groq", "gemini", "quota", "api_id", "api_hash", "mtproto", "render", "exception",
              "traceback", "bad request", "error code", "status code", "env", "bot token", "mongodb", "retry_after")


class PoolTests(unittest.TestCase):
    def test_every_line_is_short_and_free_of_technical_words(self):
        for kind, pool in replies.POOLS.items():
            for line in pool:
                self.assertLessEqual(len(line), 120, f"{kind}: too long: {line}")
                for word in LEAK_WORDS:
                    self.assertNotIn(word, line.casefold(), f"{kind} leaks {word!r}: {line}")

    def test_placeholders_fill_for_every_line_that_has_them(self):
        values = {"label": "Broadcast", "right": "Delete Messages"}
        for kind, pool in replies.POOLS.items():
            for line in pool:
                if "{" in line:
                    filled = line.format(**values)
                    self.assertNotIn("{", filled, f"{kind}: {line}")

    def test_pick_fmt_fills_the_right_name(self):
        line = replies.pick_fmt("missing_right", right="Post Messages")
        self.assertIn("Post Messages", line)
        self.assertNotIn("{right}", line)


if __name__ == "__main__":
    unittest.main()
