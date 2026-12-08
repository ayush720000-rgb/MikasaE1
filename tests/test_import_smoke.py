"""Import smoke test: load the whole bot without its third-party packages installed.

Every module's top-level code runs (handler registration, configuration calls, constants,
path setup). That catches the most common breakage after a restructure: a wrong import, a
name that does not exist, or a module that cannot be found. Telegram, Groq, Telethon and the
other packages are replaced by stand-ins, so nothing is sent and no network is used.

Stand-ins are created only for the packages listed in STUBBED. The bot's own code is real.
"""

import importlib
import os
import tempfile
import importlib.abc
import importlib.machinery
import sys
import types
import unittest

STUBBED = {
    "aiogram",
    "aiohttp",
    "cmudict",
    "fontTools",
    "groq",
    "imageio_ffmpeg",
    "PIL",
    "psutil",
    "telethon",
}


class _Anything:
    """Stand-in for any class, function or object a third-party package provides."""

    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        return _Anything()

    def __getitem__(self, item):
        return _Anything()

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Anything()

    def __iter__(self):
        return iter(())

    def __or__(self, other):
        return _Anything()

    __ror__ = __or__
    __and__ = __or__
    __rand__ = __or__
    __invert__ = lambda self: _Anything()  # noqa: E731  (aiogram magic filters: ~F.text)

    def __bool__(self):
        return True


class _StubMeta(type):
    """Lets stand-in classes answer attribute lookups too, e.g. ParseMode.HTML."""

    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Anything()


class _Record(_Anything):
    """Stand-in for plain data classes such as BotCommand: keeps the keyword fields it was given."""

    def __init__(self, **fields):
        self.__dict__.update(fields)


class _StubModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in ("BotCommand",):
            return _Record
        return _StubMeta(name, (_Anything,), {})


class _StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in STUBBED:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        module = _StubModule(spec.name)
        module.__path__ = []
        return module

    def exec_module(self, module):
        pass


class ImportSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The bot refuses to start without a token; use a fake one. Keep all data writes out of the repo.
        cls._tmp = tempfile.TemporaryDirectory()
        cls._saved_env = {k: os.environ.get(k) for k in ("BOT_TOKEN", "DATA_DIR", "MONGODB_URI")}
        os.environ["BOT_TOKEN"] = "123456:TEST-TOKEN-NOT-REAL-AAAAAAAAAAAAAAAAAA"
        os.environ["DATA_DIR"] = cls._tmp.name
        os.environ["MONGODB_URI"] = ""
        cls._finder = _StubFinder()
        sys.meta_path.insert(0, cls._finder)

    @classmethod
    def tearDownClass(cls):
        if cls._finder in sys.meta_path:
            sys.meta_path.remove(cls._finder)
        for k, v in cls._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cls._tmp.cleanup()

    def test_entry_point_imports_and_exposes_main(self):
        entry = importlib.import_module("bot.mikasa_bot")
        self.assertTrue(callable(entry.main))

    def test_every_module_loads(self):
        """Every .py under bot/ imports on its own (features, parts of split features, games)."""
        import pathlib

        repo = pathlib.Path(__file__).resolve().parents[1]
        names = []
        for path in sorted((repo / "bot").rglob("*.py")):
            rel = path.relative_to(repo).with_suffix("")
            parts = list(rel.parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            names.append(".".join(parts))
        for name in sorted(set(names)):
            with self.subTest(module=name):
                importlib.import_module(name)


if __name__ == "__main__":
    unittest.main()


class HandlerOrderTest(unittest.TestCase):
    """Handlers must register in the same order as the recorded snapshot.

    Order decides which handler wins when two could match, so a refactor that reorders
    handlers is a behaviour change even when every module still imports.
    To accept an intentional change, rerun: python tests/handler_order.py . | tail -1 > tests/handler_order.json
    """

    def test_registration_order_matches_snapshot(self):
        import json
        import pathlib
        import subprocess

        repo = pathlib.Path(__file__).resolve().parents[1]
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(
            [sys.executable, str(repo / "tests" / "handler_order.py"), str(repo)],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        current = json.loads(result.stdout.strip().splitlines()[-1])
        expected = json.loads((repo / "tests" / "handler_order.json").read_text(encoding="utf-8"))
        self.assertEqual(current, expected)
