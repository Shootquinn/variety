"""QB-01: the Qt shell boundary (TP-6.3a; S16r F-1 d, F-3 Qt half, F-6; W2-SE1 F-1, F-3, F-6).

AST only, no PySide6 import (CORE by the R-3 marker ruling). `scan(root)` walks
`<root>/**/*.py` and returns `(findings, members_read)`:
1. an attribute read, or a `getattr` with a constant name, on a value named `engine`, `_engine`,
   `facade`, `_facade` or `e` (a bare name or the last attribute of a chain, `self._facade.x`)
   whose name is no member of `typing.get_protocol_members(EngineFacade)`;
2. a name, import or call of `get_platform`; a call `Util.<delegate>()` of a `Util` platform
   delegate (`UTIL_DELEGATES`, `tests/core/test_engine_state.py`);
3. an `assert` statement (`python -O` removes it; the thread check raises from an `if`).
Each finding is `(file, line, text)`. `members_read` is the set of facade members read.
"""

import ast
import shutil
import typing
from pathlib import Path

import pytest

from tests.core.test_engine_state import UTIL_DELEGATES
from variety.core.facade import EngineFacade

CLONE = Path(__file__).resolve().parents[2]
QT = CLONE / "variety" / "qt"
ENGINE_NAMES = {"engine", "_engine", "facade", "_facade", "e"}
MEMBERS = set(typing.get_protocol_members(EngineFacade))
MIN_MEMBERS_READ = 25


def _named(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def scan(root):
    findings, read = [], set()
    for path in sorted(Path(root).rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                if _named(node.value) in ENGINE_NAMES and isinstance(node.ctx, ast.Load):
                    if node.attr in MEMBERS:
                        read.add(node.attr)
                    else:
                        findings.append((rel, node.lineno, "engine.%s" % node.attr))
                if node.attr == "get_platform":
                    findings.append((rel, node.lineno, "get_platform"))
            elif isinstance(node, ast.Name) and node.id == "get_platform":
                findings.append((rel, node.lineno, "get_platform"))
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for a in node.names:
                    if a.name.split(".")[-1] == "get_platform":
                        findings.append((rel, node.lineno, "import get_platform"))
            elif isinstance(node, ast.Assert):
                findings.append((rel, node.lineno, "assert"))
            if isinstance(node, ast.Call):
                f, a = node.func, node.args
                if (isinstance(f, ast.Name) and f.id == "getattr" and len(a) >= 2
                        and _named(a[0]) in ENGINE_NAMES and isinstance(a[1], ast.Constant)):
                    if a[1].value in MEMBERS:
                        read.add(a[1].value)
                    else:
                        findings.append((rel, node.lineno, "getattr(engine, %r)" % a[1].value))
                elif (isinstance(f, ast.Attribute) and _named(f.value) == "Util"
                      and f.attr in UTIL_DELEGATES):
                    findings.append((rel, node.lineno, "Util.%s()" % f.attr))
    return findings, read


PLANTS = {
    "engine_read": ("def f(engine):\n    return engine.platform\n", (2, "engine.platform")),
    "get_platform": ("from variety.platform import get_platform\n", (1, "import get_platform")),
    "assert": ("def f(x):\n    assert x\n", (2, "assert")),
}


@pytest.mark.parametrize("case", ["zero", "engine_read", "get_platform", "assert"])
def test_qb01_qt_boundary(case, tmp_path):
    """QB-01 [zero] `variety/qt/**`: 0 findings and at least 25 distinct facade members read (a
    renamed parameter that blinds the scanner fails); [engine_read], [get_platform], [assert]
    a copy of the tree with one planted module → that finding, with its file and line."""
    if case == "zero":
        findings, read = scan(QT)
        assert findings == [], findings
        assert len(read) >= MIN_MEMBERS_READ, sorted(read)
        return
    root = tmp_path / "qt"
    shutil.copytree(QT, root, ignore=shutil.ignore_patterns("__pycache__"))
    source, (line, text) = PLANTS[case]
    (root / "planted.py").write_text(source, encoding="utf-8")
    findings, _read = scan(root)
    assert ("planted.py", line, text) in findings, findings
