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

"""A-01: the strict characterization subject; A-02: patch layering (adapter core);
B-04: the adapter imports no gi, VarietyWindow or QuoteWriter.

Lives under tests/harness/, outside CHAR's frozen tree: it tests the
adapter, which changes at each rebind.
"""

import ast
import re
from pathlib import Path

import pytest

from tests.harness._support import PLUGIN, pytester_env

CLONE = Path(__file__).resolve().parents[2]

_INNER_SUBJECT = """
import pytest

from tests.characterization import _subject


@pytest.fixture(autouse=True)
def _bound(tmp_path):
    _subject.begin_test(tmp_path)
    yield
    _subject.undo_patches()


class _NoPlugins:
    def get_plugins(self, *args, **kwargs):
        return []


def test_unset_field_in_except():
    s = _subject.make_engine_subject()
    del s.config_folder
    s.load_banned()  # VarietyWindow.py:648-656 reads config_folder inside `except Exception`
    assert s.banned == set()  # the fallback a permissive subject would freeze


def test_allowlisted_miss():
    s = _subject.make_engine_subject(jumble=_NoPlugins())
    assert s.get_display_modes() == []  # hasattr(self, "display_modes_cache") at :1427
"""


def _line(out, outcome, name):
    return re.search(r"^%s test_inner\.py::%s\b.*$" % (outcome, name), out, re.M)


@pytest.mark.parametrize("case", ["unset_field_fails", "allowlisted_miss_passes"])
def test_strict_subject(pytester, monkeypatch, case):
    """A-01: an unset field read inside upstream's `except Exception` fails the test;
    the allowlisted `display_modes_cache` miss does not."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_SUBJECT)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", "-vv")
    out = r.stdout.str()
    if case == "unset_field_fails":
        line = _line(out, "FAILED", "test_unset_field_in_except")
        assert line and "SubjectFieldMissing" in line.group(0), out
        assert "_Subject.config_folder read before it was set" in line.group(0), out
    else:
        assert _line(out, "PASSED", "test_allowlisted_miss"), out


_INNER_LAYERING = r'''
import sys
import time

import pytest

from tests.characterization import _subject
from variety.platform import get_platform

HOOK = r"C:\hooks\set_wallpaper"
MAGICK = r"C:\im\magick.exe"


@pytest.fixture(autouse=True)
def _bound(tmp_path):
    _subject.begin_test(tmp_path)
    yield
    _subject.undo_patches()


def _timed():
    # patch_time targets: variety.core.engine and variety.core.imaging.
    return [sys.modules["variety.core.engine"], sys.modules["variety.core.imaging"]]


def _earlier():
    # Overrides another helper (or a later author) put on the same module objects first.
    # patch_executable sets a FakePlatform `resolve_hook` stand-in and replaces no module
    # object, so no `os` override is made here.
    for m in _timed():
        _subject._patch(m, "time", _subject._Proxy(m.time, monotonic=lambda: 7.0))


def test_earlier_overrides_kept():
    _earlier()
    _subject.patch_executable([HOOK])
    _subject.patch_magick(MAGICK)
    _subject.patch_time(1.8e9)
    # patch_executable sets the FakePlatform resolve_hook stand-in.
    assert get_platform().resolve_hook("set_wallpaper", script=HOOK) == HOOK
    assert get_platform().resolve_hook("set_wallpaper", script=r"C:\hooks\other") is None
    # patch_magick sets FakePlatform tool_path; it replaces no module object.
    assert get_platform().tool_path("magick") == MAGICK
    for m in _timed():
        assert m.time.monotonic() == 7.0
        assert m.time.time() == 1.8e9
        assert m.time.localtime() == time.localtime(1.8e9)


def test_stacked_twice_keeps_earlier():
    _earlier()
    _subject.patch_time(1.0e9)
    _subject.patch_executable([r"C:\hooks\a"])
    _subject.patch_time(1.8e9)
    _subject.patch_executable([HOOK])
    for m in _timed():
        assert m.time.monotonic() == 7.0
        assert m.time.time() == 1.8e9
        assert m.time.localtime() == time.localtime(1.8e9)
    assert get_platform().resolve_hook("set_wallpaper", script=HOOK) == HOOK
    assert get_platform().resolve_hook("set_wallpaper", script=r"C:\hooks\a") is None
'''


@pytest.mark.parametrize("case", ["earlier_overrides_kept", "stacked_twice_keeps_earlier"])
def test_patch_layering(pytester, monkeypatch, case):
    """A-02: a helper that replaces a
    module object in the VarietyWindow module wraps the one already there, so an
    override made earlier in the same test stays in force."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_LAYERING)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", "-vv")
    out = r.stdout.str()
    assert _line(out, "PASSED", "test_" + case), out


def test_b04_adapter_imports_no_toolkit():
    """B-04: the AST of
    tests/characterization/_subject.py imports none of `gi`, `variety.VarietyWindow`,
    `variety.QuoteWriter` (IG-01's checker forms: `import <m>`, `from <m> import ...`,
    `from <parent> import <leaf>`; bodies included). `_GRAFTED` resolves names on
    VarietyWindow, so no import means an empty graft list. Also: no string constant
    equal to `variety.VarietyWindow` / `variety.QuoteWriter` (an `importlib` or
    `sys.modules` route), and a `_GRAFTED` assignment, if present, is `()`."""
    from tests.core.test_import_guard import _module_hit

    path = CLONE / "tests" / "characterization" / "_subject.py"
    banned_roots = ("gi",)
    banned_modules = ("variety.VarietyWindow", "variety.QuoteWriter")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and node.value in banned_modules:
            hits.append((node.lineno, "string %r" % node.value))
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == "_GRAFTED" for t in targets) and not (
                    isinstance(node.value, ast.Tuple) and not node.value.elts):
                hits.append((node.lineno, "_GRAFTED is not ()"))
            continue
        if isinstance(node, ast.Import):
            names, leaves = [a.name for a in node.names], []
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
            leaves = [node.module + "." + a.name for a in node.names]
        else:
            continue
        found = [n for n in names
                 if n.split(".")[0] in banned_roots or _module_hit(n, banned_modules)]
        if not found:
            found = [n for n in leaves if _module_hit(n, banned_modules)]
        hits += [(node.lineno, n) for n in found]
    assert hits == [], hits
