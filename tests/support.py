"""Shared setup for tests that import bot modules.

Sets a fake token and a temporary data folder, and installs the stand-ins for the
third-party packages (aiogram, telethon, ...). Nothing is sent and no network is used.
"""

import os
import sys
import tempfile

from tests import test_import_smoke as smoke

_installed = False


def install():
    global _installed
    if _installed:
        return
    os.environ.setdefault("BOT_TOKEN", "123456:TEST-TOKEN-NOT-REAL-AAAAAAAAAAAAAAAAAA")
    os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="mikasa-test-")
    os.environ["MONGODB_URI"] = ""
    sys.meta_path.insert(0, smoke._StubFinder())
    _installed = True
