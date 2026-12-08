"""Structure rules for split features (packages whose __init__ imports their parts).

These rules keep the code easy to change safely:
  1. Every reference of the form package.part.name must name a part that really defines name.
  2. A bare package.name must not be used: name the part that owns it.
  3. A part may import only parts that come before it in the package's __init__ order.
     That keeps handler registration order fixed and avoids import cycles.
"""

import ast
import pathlib
import re
import unittest

from tests import support  # noqa: F401  (keeps the import path and stubs consistent)

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOT = ROOT / "bot"


def split_packages():
    """{package_name: (directory, [part names in __init__ order])} for every split feature."""
    found = {}
    for init in list(BOT.rglob("__init__.py")):
        pkg_dir = init.parent
        if pkg_dir == BOT:
            continue
        tree = ast.parse(init.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module is None:
                parts = [a.name for a in node.names]
                if parts:
                    found[pkg_dir.name] = (pkg_dir, parts)
    return found


def top_level_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                for n in ast.walk(t):
                    if isinstance(n, ast.Name):
                        names.add(n.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                names.add((a.asname or a.name).split(".")[0])
    return names


class SplitPackageRulesTests(unittest.TestCase):
    def setUp(self):
        self.packages = split_packages()
        self.assertTrue(self.packages, "expected at least one split package")

    def test_qualified_references_name_a_part_that_defines_them(self):
        problems = []
        for pkg, (pkg_dir, parts) in self.packages.items():
            defined = {p: top_level_names(pkg_dir / f"{p}.py") for p in parts}
            qualified = re.compile(r"(?<![\w.])" + re.escape(pkg) + r"\.(\w+)\.(\w+)\b")
            bare = re.compile(r"(?<![\w.])" + re.escape(pkg) + r"\.(\w+)\b")
            for path in BOT.rglob("*.py"):
                text = path.read_text(encoding="utf-8")
                for part, name in qualified.findall(text):
                    if part not in defined:
                        problems.append(f"{path.relative_to(ROOT)}: {pkg}.{part} is not a part")
                    elif name not in defined[part]:
                        problems.append(f"{path.relative_to(ROOT)}: {pkg}.{part}.{name} is not defined there")
                for name in bare.findall(text):
                    if name not in parts:
                        problems.append(f"{path.relative_to(ROOT)}: bare {pkg}.{name}; name the owning part")
        self.assertEqual(problems, [])

    def test_parts_import_only_earlier_parts(self):
        problems = []
        for pkg, (pkg_dir, parts) in self.packages.items():
            order = {p: i for i, p in enumerate(parts)}
            for part in parts:
                tree = ast.parse((pkg_dir / f"{part}.py").read_text(encoding="utf-8"))
                for node in tree.body:
                    if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module is None:
                        for a in node.names:
                            if a.name in order and order[a.name] > order[part]:
                                problems.append(f"{pkg}.{part} imports later part {a.name}")
        self.assertEqual(problems, [])

    def test_every_part_is_listed_in_its_package(self):
        for pkg, (pkg_dir, parts) in self.packages.items():
            on_disk = {p.stem for p in pkg_dir.glob("*.py") if p.stem != "__init__"}
            with self.subTest(package=pkg):
                self.assertEqual(on_disk, set(parts))


if __name__ == "__main__":
    unittest.main()
