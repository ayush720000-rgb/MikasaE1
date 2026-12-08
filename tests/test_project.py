"""Static checks on the project layout. They read the source; they do not run the bot.

They catch the mistakes that break a deploy without any Telegram call: a syntax error,
a feature module that is never registered, an import of a file that does not exist,
a third-party package that is used but missing from requirements.txt, or a Render start
command that points at nothing.
"""

import ast
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOT = ROOT / "bot"
PARTS = BOT / "mikasa_parts"

# Import name -> pip package name, for every third-party package the bot uses.
PIP_NAME = {
    "aiogram": "aiogram",
    "groq": "groq",
    "cmudict": "cmudict",
    "telethon": "telethon",
    "aiohttp": "aiohttp",
    "psutil": "psutil",
    "PIL": "pillow",
    "fontTools": "fonttools",
    "imageio_ffmpeg": "imageio-ffmpeg",
    "pymongo": "pymongo",
}

KNOWN_RELATIVE_FALLBACKS = set()


def _py_files(folder):
    return sorted(p for p in folder.rglob("*.py"))


class SyntaxTests(unittest.TestCase):
    def test_every_python_file_compiles(self):
        for path in _py_files(ROOT):
            with self.subTest(file=str(path.relative_to(ROOT))):
                # compile() in memory: checks syntax without writing any __pycache__ files.
                compile(path.read_text(encoding="utf-8"), str(path), "exec")


class RegistrationTests(unittest.TestCase):
    def test_every_feature_module_is_imported_by_the_entry_point(self):
        entry = (BOT / "mikasa_bot.py").read_text(encoding="utf-8")
        feature_modules = [p.stem for p in PARTS.glob("*.py") if p.stem not in ("__init__", "lazy", "store")]
        for name in feature_modules:
            with self.subTest(module=name):
                self.assertIn(name, entry, f"{name} is never imported in mikasa_bot.py")

    def test_health_endpoint_is_registered(self):
        src = (PARTS / "main_database.py").read_text(encoding="utf-8")
        self.assertIn('add_get("/health"', src)


class ImportTests(unittest.TestCase):
    def test_relative_imports_point_at_real_files(self):
        problems = []
        for path in _py_files(BOT):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (isinstance(node, ast.ImportFrom) and node.level >= 1):
                    continue
                base = path.parent
                for _ in range(node.level - 1):
                    base = base.parent
                for alias in node.names if not node.module else [None]:
                    if node.module:
                        target = base / (node.module.replace(".", "/") + ".py")
                        ok = target.exists() or (base / node.module.replace(".", "/")).is_dir()
                        name = node.module
                    else:
                        name = alias.name
                        ok = (base / (name + ".py")).exists() or (base / name).is_dir()
                    if not ok and (path.name, name) not in KNOWN_RELATIVE_FALLBACKS:
                        problems.append(f"{path.relative_to(ROOT)}:{node.lineno} -> {name}")
        self.assertEqual(problems, [])

    def test_third_party_packages_are_in_requirements(self):
        req = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        local = {p.stem for p in BOT.rglob("*.py")} | {"mikasa_parts", "bot"}
        used = set()
        for path in _py_files(BOT):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module]
                for n in names:
                    top = n.split(".")[0]
                    if top in PIP_NAME:
                        used.add(top)
                    elif top not in local and top not in _stdlib():
                        self.fail(f"{path.name} imports unknown package '{top}'")
        for top in used:
            with self.subTest(package=top):
                self.assertIn(PIP_NAME[top].lower(), req)


def _stdlib():
    import sys

    return set(sys.stdlib_module_names)


class DeployConfigTests(unittest.TestCase):
    def test_render_start_command_points_at_entry_point(self):
        yaml_text = (ROOT / "render.yaml").read_text(encoding="utf-8")
        match = re.search(r"startCommand:\s*python\s+-u\s+-m\s+(\S+)", yaml_text)
        self.assertIsNotNone(match, "startCommand not found in render.yaml")
        module_path = ROOT / (match.group(1).replace(".", "/") + ".py")
        self.assertTrue(module_path.is_file(), f"{module_path} does not exist")

    def test_python_version_file_is_set(self):
        self.assertRegex((ROOT / ".python-version").read_text().strip(), r"^3\.\d+\.\d+$")

    def test_no_secret_looking_literals_in_source(self):
        patterns = [
            r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b",  # Telegram bot token
            r"\bgsk_[A-Za-z0-9]{20,}\b",  # Groq key
            r"\bAIza[0-9A-Za-z_-]{30,}\b",  # Google API key
        ]
        for path in _py_files(ROOT / "bot"):
            text = path.read_text(encoding="utf-8")
            for pat in patterns:
                with self.subTest(file=path.name, pattern=pat):
                    self.assertIsNone(re.search(pat, text))


if __name__ == "__main__":
    unittest.main()
