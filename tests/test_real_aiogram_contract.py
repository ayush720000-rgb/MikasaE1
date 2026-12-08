"""Checks the Telegram error contract against the REAL aiogram library.

The other tests stub aiogram. This one runs in a fresh Python process, so it imports the
genuine package. It guards the assumptions _api_failure_note() makes: the class names it
matches on, and the wording of the Telegram messages it looks for.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SNIPPET = r'''
import json
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter, TelegramNetworkError
from aiogram.methods import BanChatMember

m = BanChatMember(chat_id=1, user_id=2)
out = {
    "bad_request_name": type(TelegramBadRequest(method=m, message="x")).__name__,
    "retry_name": type(TelegramRetryAfter(method=m, message="x", retry_after=1)).__name__,
    "network_name": type(TelegramNetworkError(method=m, message="x")).__name__,
    "admin_msg": TelegramBadRequest(method=m, message="Bad Request: not enough rights to restrict/demote the chat administrator").message,
    "missing_msg": TelegramBadRequest(method=m, message="Bad Request: user not found").message,
}
print(json.dumps(out))
'''


class RealAiogramContract(unittest.TestCase):
    def test_error_contract_matches_real_library(self):
        probe = subprocess.run(
            [sys.executable, "-c", SNIPPET],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if probe.returncode != 0 and "No module named 'aiogram'" in probe.stderr:
            self.skipTest("aiogram is not installed in this environment")
        self.assertEqual(probe.returncode, 0, probe.stderr)
        real = json.loads(probe.stdout.strip().splitlines()[-1])

        # Class names the classifier matches on
        self.assertEqual(real["bad_request_name"], "TelegramBadRequest")
        self.assertEqual(real["retry_name"], "TelegramRetryAfter")
        self.assertEqual(real["network_name"], "TelegramNetworkError")

        # Wording the classifier searches for (lowercased, as in _api_failure_note)
        from tests import support

        support.install()
        from bot.mikasa_parts.members_settings_admin import admin_rights

        self.assertIn("chat administrator", real["admin_msg"].casefold())
        self.assertTrue(any(k in real["admin_msg"].casefold() for k in admin_rights._ADMIN_TARGET_KEYS))
        self.assertTrue(any(k in real["missing_msg"].casefold() for k in admin_rights._MISSING_USER_KEYS))


if __name__ == "__main__":
    unittest.main()
