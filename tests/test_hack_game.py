"""Hack game rules: /hack <digits> with digit-based rewards, /g guesses with hot/cold feedback, payouts."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from tests import support

support.install()

from bot.mikasa_parts import hack_game  # noqa: E402
from bot.mikasa_parts import bits_storage  # noqa: E402

CHAT = -1001


class _Msg:
    """Just enough of an aiogram Message for the Hack handlers."""

    def __init__(self, user, text, chat_id=CHAT, chat_type="supergroup"):
        self.from_user = user
        self.text = text
        self.chat = SimpleNamespace(id=chat_id, type=chat_type)
        self.replies = []

    async def reply(self, text, parse_mode=None, **_):
        self.replies.append(text)
        return self


def _user(uid, name):
    return SimpleNamespace(id=uid, full_name=name, first_name=name, is_bot=False, is_deleted=False)


class RuleTests(unittest.TestCase):
    def test_rewards_go_up_with_digit_count(self):
        values = [hack_game.HACK_REWARDS[d] for d in sorted(hack_game.HACK_REWARDS)]
        self.assertEqual(values, sorted(values))
        self.assertEqual(sorted(hack_game.HACK_REWARDS), list(range(hack_game.MIN_LENGTH, hack_game.MAX_LENGTH + 1)))

    def test_range_for_length(self):
        self.assertEqual(hack_game._range_for(3), (100, 999))
        self.assertEqual(hack_game._range_for(6), (100000, 999999))

    def test_secret_has_the_requested_digit_count(self):
        for _ in range(200):
            self.assertTrue(1000 <= hack_game._secret_for(4) <= 9999)


class FlowTests(unittest.TestCase):
    """Balances and feedback from start to win, give-up and cancel. Storage is an in-memory dict."""

    def setUp(self):
        self.data = {}
        self.host = _user(1, "Host")
        self.alice = _user(2, "Alice")
        for u, bal in ((self.host, 0), (self.alice, 500)):
            self.data[str(u.id)] = {"name": u.full_name, "balance": bal}
        hack_game._games.clear()
        for p in [
            mock.patch.object(bits_storage.bits_io, "_load_bits", lambda: self.data),
            mock.patch.object(bits_storage.bits_io, "_save_bits", lambda d: None),
        ]:
            p.start()
            self.addCleanup(p.stop)

    def run_cmd(self, handler, user, text):
        msg = _Msg(user, text)
        asyncio.run(handler(msg))
        return msg.replies

    def bal(self, user):
        return self.data[str(user.id)]["balance"]

    def start(self, digits=3):
        return self.run_cmd(hack_game._cmd_hack, self.host, f"/hack {digits}")

    def test_host_pays_nothing_to_start(self):
        self.start(3)
        self.assertEqual(self.bal(self.host), 0)
        self.assertIn(CHAT, hack_game._games)

    def test_reward_is_set_by_digit_count(self):
        self.start(5)
        self.assertEqual(hack_game._games[CHAT]["reward"], hack_game.HACK_REWARDS[5])

    def test_no_join_is_needed_anyone_can_guess(self):
        self.start()
        reply = self.run_cmd(hack_game._cmd_hack_guess, self.alice, "/g 500")[0]
        self.assertIn(hack_game._sc("is too"), reply)

    def test_too_low_and_too_high_narrow_the_range(self):
        self.start()
        game = hack_game._games[CHAT]
        game["secret"] = 429

        low_reply = self.run_cmd(hack_game._cmd_hack_guess, self.alice, "/g 300")[0]
        self.assertIn(hack_game._sc("is too low"), low_reply)
        self.assertIn("[ 301 ──── 999 ]", low_reply)
        self.assertIn(hack_game._sc("guesses left"), low_reply)

        high_reply = self.run_cmd(hack_game._cmd_hack_guess, self.alice, "/g 450")[0]
        self.assertIn(hack_game._sc("is too high"), high_reply)
        self.assertIn("[ 301 ──── 449 ]", high_reply)

    def test_winning_guess_pays_the_reward_and_clears_the_game(self):
        self.start(3)
        hack_game._games[CHAT]["secret"] = 429
        reply = self.run_cmd(hack_game._cmd_hack_guess, self.alice, "/g 429")[0]
        reward = hack_game.HACK_REWARDS[3]
        self.assertIn(hack_game._sc("congratulations"), reply)
        self.assertIn(f"+{reward:,}", reply)
        self.assertEqual(self.bal(self.alice), 500 + reward)
        self.assertNotIn(CHAT, hack_game._games)

    def test_wrong_length_is_refused_and_not_counted(self):
        self.start(4)
        reply = self.run_cmd(hack_game._cmd_hack_guess, self.alice, "/g 123")[0]
        self.assertIn(hack_game._sc("enter exactly"), reply)
        self.assertEqual(hack_game._games[CHAT]["guesses"], 0)

    def test_out_of_guesses_ends_the_game_with_no_payout(self):
        self.start(3)
        hack_game._games[CHAT]["secret"] = 999
        for _ in range(hack_game.MAX_GUESSES):
            self.run_cmd(hack_game._cmd_hack_guess, self.alice, "/g 100")
        self.assertEqual(self.bal(self.alice), 500)
        self.assertNotIn(CHAT, hack_game._games)

    def test_only_the_host_can_end(self):
        self.start(3)
        refused = self.run_cmd(hack_game._cmd_hack_end, self.alice, "/end")[0]
        self.assertIn("Only the host", refused)
        self.assertIn(CHAT, hack_game._games)
        self.run_cmd(hack_game._cmd_hack_end, self.host, "/end")
        self.assertNotIn(CHAT, hack_game._games)

    def test_second_hack_in_the_same_chat_is_refused(self):
        self.start()
        reply = self.start(4)[0]
        self.assertIn(hack_game._sc("a hack is already running here"), reply)

    def test_old_reward_syntax_gets_the_new_usage(self):
        reply = self.run_cmd(hack_game._cmd_hack, self.host, "/hack 5000 5")[0]
        self.assertIn("/hack", reply)
        self.assertEqual(reply, hack_game._usage_start())
        self.assertNotIn(CHAT, hack_game._games)

    def test_digits_outside_3_to_6_are_refused_with_usage(self):
        for bad in ("2", "7", "abc"):
            reply = self.run_cmd(hack_game._cmd_hack, self.host, f"/hack {bad}")[0]
            self.assertEqual(reply, hack_game._usage_start())
        self.assertNotIn(CHAT, hack_game._games)

    def test_startup_clears_the_ram_game_and_refunds_legacy_escrow(self):
        self.start(3)
        self.data["_hack_escrow"] = {"old": {"host": {"id": 1, "name": "Host", "stake": 700}, "players": {}, "pot": 700}}
        asyncio.run(hack_game._refund_hack_escrows())
        self.assertEqual(self.bal(self.host), 700)
        self.assertEqual(self.data["_hack_escrow"], {})
        self.assertEqual(hack_game._games, {})

    def test_guess_and_end_pass_through_when_no_hack_game(self):
        class Skip(Exception):
            """Stands in for aiogram's SkipHandler, which the test stubs cannot provide."""

        with mock.patch.object(hack_game, "SkipHandler", Skip):
            with self.assertRaises(Skip):
                asyncio.run(hack_game._cmd_hack_guess(_Msg(self.alice, "/g 500")))
            with self.assertRaises(Skip):
                asyncio.run(hack_game._cmd_hack_end(_Msg(self.host, "/end")))


if __name__ == "__main__":
    unittest.main()
