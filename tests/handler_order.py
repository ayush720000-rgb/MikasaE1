"""Print every handler registration (decorator kind + function name) in import order.

Used by tests/test_import_smoke.py to check that refactors keep the same handlers in the same order.
Run from the repository root:  python tests/handler_order.py .
"""

import importlib
import json
import os
import sys
import tempfile

root = os.path.abspath(sys.argv[1])
sys.path.insert(0, root)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_import_smoke as smoke  # the stand-ins for third-party packages

REG = []


class _Deco(smoke._Anything):
    def __init__(self, kind):
        self.kind = kind

    def __call__(self, fn=None, *a, **k):
        if callable(fn) and not isinstance(fn, smoke._Anything):
            REG.append([self.kind, getattr(fn, "__name__", "?")])
            return fn
        return self


class _Chain(smoke._Anything):
    def __init__(self, kind):
        self.kind = kind

    def __call__(self, *args, **kwargs):
        if args and callable(args[0]) and not isinstance(args[0], smoke._Anything):
            REG.append([self.kind, getattr(args[0], "__name__", "?")])
            return args[0]
        return _Deco(self.kind)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Chain(f"{self.kind}.{name}")


def _getattr(self, name):
    if name.startswith("__"):
        raise AttributeError(name)
    return _Chain(name)


smoke._Anything.__getattr__ = _getattr
os.environ["BOT_TOKEN"] = "123456:TEST-TOKEN-NOT-REAL-AAAAAAAAAAAAAAAAAA"
tmp = tempfile.mkdtemp()
os.environ["DATA_DIR"] = tmp
os.environ["MONGODB_URI"] = ""
sys.meta_path.insert(0, smoke._StubFinder())
importlib.import_module("bot.mikasa_bot")
print(json.dumps(REG))
