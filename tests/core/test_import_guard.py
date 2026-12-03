"""IG-01, IG-02: the static import guard over variety/core (TP-2.1; SE N-5).

First half of the Phase 1 guard; 3.3 extends the banned list (ctypes, winreg,
winrt, msvcrt, _winapi) and the scanned tree. The scan is static (AST), so a
deferred import inside a function body is found even though the gi stub is
installed for every session through 3.2.
"""

import ast
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CORE = CLONE / "variety" / "core"
BANNED = ("gi", "dbus", "cairo", "PySide6", "shiboken6")


def scan(root, banned=BANNED):
    """Return (modules scanned, [(relative path, line, imported name)])."""
    hits = []
    modules = sorted(Path(root).rglob("*.py"))
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                if name.split(".")[0] in banned:
                    hits.append((path.relative_to(CLONE).as_posix(), node.lineno, name))
    return len(modules), hits


def test_ig01_core_imports_no_toolkit():
    """IG-01: no gi, dbus, cairo, PySide6, shiboken6 import anywhere in variety/core (bodies included)."""
    n, hits = scan(CORE)
    assert n >= 1, "0 modules scanned under %s" % CORE
    assert hits == []


def test_ig02_planted_deferred_import_reported():
    """IG-02 (known-bad): a planted `def f(): import PySide6` is reported by IG-01's checker."""
    if not CORE.is_dir():
        pytest.fail("variety/core missing: nothing to plant into")
    bad = CORE / "_bad_guard.py"
    assert not bad.exists(), "%s left over from an earlier run" % bad
    try:
        bad.write_text("def f():\n    import PySide6\n", encoding="utf-8")
        n, hits = scan(CORE)
    finally:
        bad.unlink(missing_ok=True)
    assert ("variety/core/_bad_guard.py", 2, "PySide6") in hits, hits
    assert not bad.exists()
