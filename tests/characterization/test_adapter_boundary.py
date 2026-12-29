### BEGIN LICENSE
# Copyright (c) 2026, Variety for Windows contributors
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License version 3, as published
# by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranties of
# MERCHANTABILITY, SATISFACTORY QUALITY, or FITNESS FOR A PARTICULAR
# PURPOSE.  See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program.  If not, see <http://www.gnu.org/licenses/>.
### END LICENSE

"""B-01, B-02: characterization tests reach upstream only through _subject.

AST scan of tests/characterization/*.py except _subject.py (fixtures/ is not
scanned as suite code). Rules:

1. no import of `variety.VarietyWindow`, `variety.core.*`, `variety.platform.*`
   in any form (`import a.b`, `from a import b`, `from a.b import c`);
2. no string constant passed to a call that names an importable module or
   attribute under `variety`/`jumble` (a patch target such as
   "variety.Util.subprocess"); resolved with importlib.util.find_spec
   on the longest module prefix, so "variety.desktop" (no such module) is not
   a hit;
3. no `*.setattr(X, ...)`, `setattr(X, ...)` or `patch.object(X, ...)` where X
   is rooted in a name imported from `variety`/`jumble`, or in `_subject`
   (patching the adapter's own module bindings, e.g. `_subject.Util`);
4. no `expect_violation("gi")`: a characterization case that expects a gi
   call freezes toolkit behavior that the Qt port removes.
"""

import ast
import importlib.util
import re
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
BOUNDARY_FIXTURES = HERE / "fixtures" / "boundary"
EXEMPT = {"_subject.py"}

_FORBIDDEN = ("variety.VarietyWindow", "variety.core", "variety.platform")
_ROOTS = ("variety", "jumble")
_ADAPTER = "_subject"
_DOTTED = re.compile(r"^(variety|jumble)(\.[A-Za-z_]\w*)+$")


def _forbidden(mod):
    return any(mod == m or mod.startswith(m + ".") for m in _FORBIDDEN)


def _root(mod):
    return mod.split(".")[0]


def _resolves(text):
    """True if some prefix (2+ parts) of a dotted variety/jumble string is an importable module."""
    if not _DOTTED.match(text):
        return False
    parts = text.split(".")
    for k in range(len(parts), 1, -1):
        try:
            if importlib.util.find_spec(".".join(parts[:k])) is not None:
                return True
        except (ImportError, ValueError, AttributeError):
            continue
    return False


def _root_name(node):
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else None


def _call_name(func):
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _is_setattr_like(func):
    if isinstance(func, ast.Name):
        return func.id == "setattr"
    if isinstance(func, ast.Attribute):
        if func.attr == "setattr":
            return True
        if func.attr == "object":
            owner = func.value
            name = owner.attr if isinstance(owner, ast.Attribute) else getattr(owner, "id", None)
            return name == "patch"
    return False


def scan(path):
    """Return findings [(line, rule, detail)] for one file."""
    tree = ast.parse(Path(path).read_text(encoding="utf8"), filename=str(path))
    findings, imported = [], {_ADAPTER}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if _forbidden(a.name):
                    findings.append((node.lineno, "import", a.name))
                if _root(a.name) in _ROOTS:
                    imported.add(a.asname or _root(a.name))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for a in node.names:
                full = node.module + "." + a.name
                if _forbidden(node.module) or _forbidden(full):
                    findings.append((node.lineno, "import", full))
                if _root(node.module) in _ROOTS:
                    imported.add(a.asname or a.name)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for arg in list(node.args) + [k.value for k in node.keywords]:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and _resolves(arg.value):
                findings.append((node.lineno, "patch-string", arg.value))
        if _is_setattr_like(node.func) and node.args and _root_name(node.args[0]) in imported:
            findings.append((node.lineno, "patch-object", _root_name(node.args[0])))
        if (_call_name(node.func) == "expect_violation" and node.args
                and isinstance(node.args[0], ast.Constant) and node.args[0].value == "gi"):
            findings.append((node.lineno, "expect-gi", "gi"))
    return sorted(findings)


def suite_files():
    return sorted(p for p in HERE.glob("*.py") if p.name not in EXEMPT)


def test_b01_suite_has_no_boundary_findings():
    """B-01 zero: every characterization file except _subject.py → 0 findings."""
    files = suite_files()
    assert HERE / "test_window_queues.py" in files and HERE / "conftest.py" in files
    found = {p.name: scan(p) for p in files}
    assert {k: v for k, v in found.items() if v} == {}
    # resolution rule: a dotted name with no importable prefix is not a target
    assert _resolves("variety.desktop") is False
    assert _resolves("variety." + "Util.subprocess") is True  # split: not a literal hit


_KNOWN_BAD = {
    "bad_import_window.py": [("import", "variety.VarietyWindow")],
    "bad_from_import_window.py": [("import", "variety.VarietyWindow")],
    "bad_import_core.py": [("import", "variety.core.engine")],
    "bad_patch_string.py": [("patch-string", "variety.Util.subprocess")],
    "bad_patch_object.py": [("patch-object", "Util"), ("patch-object", "Util"),
                            ("patch-object", "_subject")],
    "bad_expect_gi.py": [("expect-gi", "gi")],
}


@pytest.mark.parametrize("name", sorted(_KNOWN_BAD))
def test_b02_known_bad_fixture_flagged(name):
    """B-02: each planted fixture in fixtures/boundary/ is flagged with its rule."""
    findings = scan(BOUNDARY_FIXTURES / name)
    assert [(r, d) for _, r, d in findings] == _KNOWN_BAD[name]
