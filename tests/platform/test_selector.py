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

"""PS-01..PS-09: `get_platform()` selection, the session check, lazy and platform-free modules.

Selection: `VARIETY_PLATFORM=fake` → FakePlatform; `=windows` → WindowsPlatform;
unset on win32 → WindowsPlatform; unset elsewhere → `PlatformUnsupported`
("supports Windows only"); other values → ValueError. Cached; `reset_platform()`.
`tests/conftest.py` sets `VARIETY_PLATFORM=fake` at session start when it is
unset (a run started with another value keeps it, so PS-07 can fire), and an
autouse session check fails every item except `live_windows` unless
`type(get_platform()) is FakePlatform`; its message contains
`platform session check`; an autouse function fixture resets FakePlatform
with the test's `tmp_path` as root (PS-09).

Tests that change the selection use `reselect`, which clears the cached
platform before and after the test; monkeypatch restores env and `sys.platform`.
"""

import ast
import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.harness._support import CLONE, pytester_env

MEMBERS_21 = (
    "get_wallpaper", "set_wallpaper", "resolve_hook", "run_hook", "set_lock_screen",
    "acquire_instance", "ipc_serve", "ipc_send", "get_autostart", "set_autostart",
    "open_path", "open_url", "edit_file", "trash", "known_folders", "tool_path",
    "subprocess_kwargs", "display_geometry", "find_font_file", "text_scale", "capabilities",
)
# One argument tuple per member, for the skeleton loop (PS-03); profile-scoped members take a profile path.
ARGS = {
    "get_wallpaper": (),
    "set_wallpaper": ("C:/w.jpg", "zoom"),
    "resolve_hook": ("set_wallpaper",),
    "run_hook": ("C:/h.bat", []),
    "set_lock_screen": ("C:/w.jpg", "zoom"),
    "acquire_instance": ("C:/profiles/default",),
    "ipc_serve": ("C:/profiles/default", lambda argv: ""),
    "ipc_send": ("C:/profiles/default", ["--next"]),
    "get_autostart": ("C:/profiles/default",),
    "set_autostart": (True, "C:/profiles/default"),
    "open_path": ("C:/pics",),
    "open_url": ("https://example.invalid/",),
    "edit_file": ("C:/cfg/variety.conf",),
    "trash": ("C:/pics/x.jpg",),
    "known_folders": (),
    "tool_path": ("magick",),
    "subprocess_kwargs": (),
    "display_geometry": (),
    "find_font_file": ("Serif", "normal", "normal"),
    "text_scale": (),
    "capabilities": (),
}
FORBIDDEN = {"gi", "dbus", "cairo", "PySide6", "ctypes", "winreg", "winrt", "msvcrt", "_winapi"}
PLATFORM_FREE = ("variety/platform/__init__.py", "variety/platform/base.py",
                 "variety/platform/fake.py")


def _pkg():
    return importlib.import_module("variety.platform")


@pytest.fixture
def reselect(monkeypatch):
    """Clear the cached platform before and after the test.

    `reselect` requests `monkeypatch`, so its teardown runs first, while the
    test's env and `sys.platform` are still patched. That is safe only because
    `reset_platform()` clears the cache and never selects; the next
    `get_platform()` selects under the restored env.
    """
    pkg = _pkg()
    pkg.reset_platform()
    yield pkg
    pkg.reset_platform()


def test_ps01_session_selects_fake():
    """PS-01: under pytest, `get_platform()` is a FakePlatform."""
    from variety.platform.fake import FakePlatform
    assert type(_pkg().get_platform()) is FakePlatform


def test_ps02_cached_until_reset(reselect):
    """PS-02: two calls → the same object; after `reset_platform()` → a new one."""
    a = reselect.get_platform()
    assert reselect.get_platform() is a
    reselect.reset_platform()
    assert reselect.get_platform() is not a


# Members with a Windows body; any member outside this tuple must raise NotImplementedError.
WINDOWS_BODIES = ("known_folders", "get_wallpaper", "set_wallpaper", "resolve_hook",
                  "set_lock_screen", "display_geometry", "capabilities",  # desktop
                  "acquire_instance", "ipc_serve", "ipc_send",  # single instance, IPC
                  "get_autostart", "set_autostart",  # autostart
                  "open_path", "open_url", "edit_file", "trash",  # shell
                  "run_hook",  # hooks
                  "tool_path", "subprocess_kwargs", "find_font_file",  # tools, fonts
                  "text_scale")  # text size


def test_ps03_windows_skeleton(reselect, monkeypatch):
    """PS-03: VARIETY_PLATFORM=windows → WindowsPlatform; each of the 21 members outside
    WINDOWS_BODIES raises NotImplementedError when called; each name in WINDOWS_BODIES resolves
    to a function with a body (the MR-02 rule, `tests/_harness/member_body.py`) and is not
    called: a real `set_wallpaper("C:/w.jpg", "zoom")` reaches `winreg.SetValueEx` and the
    desktop guard; the bodies have their own tests."""
    from tests._harness.member_body import has_body

    assert set(ARGS) == set(MEMBERS_21) and len(MEMBERS_21) == 21
    assert set(WINDOWS_BODIES) <= set(MEMBERS_21)
    monkeypatch.setenv("VARIETY_PLATFORM", "windows")
    reselect.reset_platform()
    p = reselect.get_platform()
    assert type(p).__name__ == "WindowsPlatform"
    assert type(p).__module__.startswith("variety.platform.windows")
    not_raising, no_body = [], []
    for name in MEMBERS_21:
        if name in WINDOWS_BODIES:
            fn = getattr(type(p), name, None)
            if fn is None or not has_body(fn):
                no_body.append(name)
            continue
        try:
            getattr(p, name)(*ARGS[name])
        except NotImplementedError:
            continue
        not_raising.append(name)
    assert (not_raising, no_body) == ([], []), (not_raising, no_body)


def test_ps04_non_windows_host(reselect, monkeypatch):
    """PS-04 (known-bad): sys.platform linux, VARIETY_PLATFORM unset → PlatformUnsupported ("supports Windows only")."""
    monkeypatch.delenv("VARIETY_PLATFORM", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    reselect.reset_platform()
    with pytest.raises(reselect.PlatformUnsupported, match="supports Windows only"):
        reselect.get_platform()


def test_ps05_bad_value(reselect, monkeypatch):
    """PS-05: VARIETY_PLATFORM=bogus → ValueError."""
    monkeypatch.setenv("VARIETY_PLATFORM", "bogus")
    reselect.reset_platform()
    with pytest.raises(ValueError):
        reselect.get_platform()


def test_ps06_backend_loaded_lazily():
    """PS-06: `py -I`, no conftest: `import variety.platform` leaves `variety.platform.windows` unloaded."""
    prog = ("import sys, json\nsys.path.insert(0, %r)\nimport variety.platform\n"
            "print(json.dumps({'windows': 'variety.platform.windows' in sys.modules}))" % str(CLONE))
    r = subprocess.run([sys.executable, "-I", "-c", prog], cwd=str(CLONE), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    assert lines and json.loads(lines[-1]) == {"windows": False}, r.stdout


_INNER_PLAIN = """
def test_plain():
    pass
"""


def test_ps07_session_check_fires(pytester, monkeypatch):
    """PS-07 (known-bad): an inner session started with VARIETY_PLATFORM=windows, no live_windows marker,
    errors with the session check's message (the inner run sees the env before the check)."""
    pytester_env(monkeypatch)
    monkeypatch.setenv("VARIETY_PLATFORM", "windows")
    pytester.makeconftest((CLONE / "tests" / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(test_inner=_INNER_PLAIN)
    r = pytester.runpytest_subprocess("-rA", "-vv")
    out = r.stdout.str() + r.stderr.str()
    assert re.search(r"^ERROR test_inner\.py::test_plain\b", out, re.M), out
    assert "platform session check" in out, out
    assert "WindowsPlatform" in out, out


def _imported_roots(path):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_ps08_platform_free_modules():
    """PS-08: `platform/__init__.py`, `base.py`, `fake.py` import none of gi, dbus, cairo, PySide6,
    ctypes, winreg, winrt, msvcrt, _winapi (AST, any depth)."""
    bad = {}
    for rel in PLATFORM_FREE:
        f = CLONE / rel
        assert f.is_file(), "missing: %s" % rel
        hit = _imported_roots(f) & FORBIDDEN
        if hit:
            bad[rel] = sorted(hit)
    assert bad == {}


def test_ps09_per_test_fake_reset(tmp_path):
    """PS-09: at test start the session FakePlatform is rooted in this test's tmp_path and its call log is empty."""
    p = _pkg().get_platform()
    config = Path(p.known_folders()["config"]).resolve()
    assert config.is_relative_to(tmp_path.resolve()), (config, tmp_path)
    assert p.calls == []
