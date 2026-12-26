"""RQ-01: requirements-core.txt (TP-3.3; O-9, Manager §4 item 7)."""

import re
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
FORBIDDEN = ("pygobject", "pycairo", "dbus-python")
FORBIDDEN_PREFIX = ("pyside6", "shiboken6", "winrt")


def _names(path):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(re.split(r"[\s<>=!~;\[]", line, maxsplit=1)[0].lower())
    return out


def test_rq01_requirements_core():
    """RQ-01 (REBIND TP-9.1a, D9-1): requirements-core.txt exists; its names ==
    requirements-windows.txt names minus PySide6_Essentials and shiboken6 (15); none of
    pygobject, pycairo, dbus-python, PySide6*, shiboken6, winrt*."""
    core = CLONE / "requirements-core.txt"
    assert core.is_file(), "requirements-core.txt missing"
    names = _names(core)
    expected = [n for n in _names(CLONE / "requirements-windows.txt")
                if n not in ("pyside6_essentials", "shiboken6")]
    assert sorted(names) == sorted(expected) and len(names) == 15, (names, expected)
    bad = [n for n in names if n in FORBIDDEN or n.startswith(FORBIDDEN_PREFIX)]
    assert bad == [], bad
