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

r"""WM-01..WM-08, BO-01, BO-02: Windows wallpaper backend, mocked.

Interface under test (`variety/platform/windows/wallpaper.py`, `_win32.py`,
`backend.py`):
- `WindowsPlatform()._apply_wallpaper(path, mode)`: `p = normpath(abspath(path))`; mode `os`
  writes no registry value; other modes open `HKEY_CURRENT_USER\Control Panel\Desktop`
  through `winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Control Panel\\Desktop", 0,
  winreg.KEY_SET_VALUE)` and write `WallpaperStyle` then `TileWallpaper` with
  `winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)`; then
  `_win32.user32().SystemParametersInfoW(0x0014, 0, p, 0x03)`. A return of 0 raises OSError
  with `winerror` = `ctypes.get_last_error()` and the path in its text.
- `WindowsPlatform()._read_wallpaper()`: `SystemParametersInfoW(0x0073, 260, buf, 0)` with
  `buf` a 260-wide `ctypes.c_wchar` array; the string, or None when empty or on a 0 return
  (one WARNING under `variety`).
- `winreg` and `_win32.user32` are read by attribute at call time; the
  fakes here replace them with monkeypatch, which also replaces the desktop guard's patch.

Expected registry values come from `tests/fixtures/win_style_values.json` (WM-08 checks the
table; sources: Learn "Theme File Format" and the Settings > Background > Span reading).
"""

import ast
import ctypes
import json
import logging
import winreg
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[3]
STYLE_JSON = CLONE / "tests" / "fixtures" / "win_style_values.json"
BACKEND_PY = CLONE / "variety" / "platform" / "windows" / "backend.py"

SPI_SETDESKWALLPAPER = 0x0014
SPI_GETDESKWALLPAPER = 0x0073
SPIF_UPDATEINIFILE_SENDCHANGE = 0x03
MAX_PATH = 260
STYLE_MODES = ("zoom", "scaled", "stretched", "centered", "wallpaper", "spanned")


def _platform():
    from variety.platform.windows import WindowsPlatform
    return WindowsPlatform()


def _styles():
    assert STYLE_JSON.is_file(), "fixture missing: %s" % STYLE_JSON
    return json.loads(STYLE_JSON.read_text(encoding="utf-8"))


def _value(x):
    return getattr(x, "value", x)


class FakeKey:
    def __init__(self, rec, args):
        self.rec, self.args = rec, args

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.rec.append(("CloseKey",))
        return False

    def Close(self):
        self.rec.append(("CloseKey",))


class FakeUser32:
    """SystemParametersInfoW recorder. `set_ret`/`get_ret` are the return values; `get_value`
    is written into the buffer; `last_error` is set before a 0 return."""

    def __init__(self, rec, set_ret=1, get_ret=1, get_value="", last_error=0):
        self.rec = rec
        self.set_ret, self.get_ret, self.get_value, self.last_error = (
            set_ret, get_ret, get_value, last_error)

    def SystemParametersInfoW(self, action, param, pv, flags):
        action, param, flags = _value(action), _value(param), _value(flags)
        if action == SPI_GETDESKWALLPAPER:
            self.rec.append(("SPI", action, param, pv, flags))
            if self.get_value:
                pv.value = self.get_value
            ret = self.get_ret
        else:
            self.rec.append(("SPI", action, param, _value(pv), flags))
            ret = self.set_ret
        if ret == 0:
            ctypes.set_last_error(self.last_error)
        return ret


@pytest.fixture
def fakes(monkeypatch):
    """winreg OpenKey/OpenKeyEx/CreateKey/CreateKeyEx/SetValueEx/CloseKey and
    `_win32.user32` replaced by recorders; returns (record, user32)."""
    from variety.platform.windows import _win32

    rec = []

    def open_key(name):
        def f(*args, **kwargs):
            rec.append((name,) + tuple(_value(a) for a in args))
            return FakeKey(rec, args)
        return f

    for name in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx"):
        monkeypatch.setattr(winreg, name, open_key(name))
    monkeypatch.setattr(winreg, "SetValueEx",
                        lambda key, name, reserved, typ, value: rec.append(
                            ("SetValueEx", name, reserved, typ, value)))
    monkeypatch.setattr(winreg, "CloseKey", lambda key: rec.append(("CloseKey",)))
    user32 = FakeUser32(rec)
    monkeypatch.setattr(_win32, "user32", lambda: user32, raising=False)
    return rec, user32


def _writes(rec):
    return [r for r in rec if r[0] in ("SetValueEx", "SPI")]


# ---------------------------------------------------------------- WM-01, WM-02


@pytest.mark.parametrize("mode", STYLE_MODES)
def test_wm01_mapping_per_mode(mode, fakes):
    """WM-01: style then tile as REG_SZ from the
    JSON table under HKCU\\Control Panel\\Desktop opened for KEY_SET_VALUE, then one SPI set
    with the normalized absolute path and SPIF_UPDATEINIFILE | SPIF_SENDCHANGE; one CloseKey
    after the TileWallpaper write (without it each change leaks an HKCU handle)."""
    rec, _ = fakes
    entry = _styles()[mode]
    _platform()._apply_wallpaper("C:/wp/a.jpg", mode)
    opens = [r for r in rec if r[0] in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx")]
    assert opens and all(r[0] in ("OpenKey", "OpenKeyEx") for r in opens), rec
    assert opens[0][1:4] == (winreg.HKEY_CURRENT_USER, "Control Panel\\Desktop", 0), rec
    assert (opens[0][4] & winreg.KEY_SET_VALUE) == winreg.KEY_SET_VALUE, rec
    tile = ("SetValueEx", "TileWallpaper", 0, winreg.REG_SZ, entry["tile"])
    assert _writes(rec) == [
        ("SetValueEx", "WallpaperStyle", 0, winreg.REG_SZ, entry["style"]),
        tile,
        ("SPI", SPI_SETDESKWALLPAPER, 0, "C:\\wp\\a.jpg", SPIF_UPDATEINIFILE_SENDCHANGE),
    ], rec
    closes = [i for i, r in enumerate(rec) if r == ("CloseKey",)]
    assert len(closes) == 1 and closes[0] > rec.index(tile), rec


def test_wm02_mode_os_writes_no_registry(fakes):
    """WM-02 (zero for the registry layer): mode `os` → no registry call, one SPI set."""
    rec, _ = fakes
    _platform()._apply_wallpaper("C:/wp/a.jpg", "os")
    assert [r for r in rec if r[0] != "SPI"] == [], rec
    assert rec == [("SPI", SPI_SETDESKWALLPAPER, 0, "C:\\wp\\a.jpg", SPIF_UPDATEINIFILE_SENDCHANGE)]


# ---------------------------------------------------------------- WM-04


def test_wm04_spi_set_failure_raises(fakes):
    """WM-04 (Learn SPI: "returns TRUE unless there is an error"): SPI returns 0 with
    last error 2 → OSError naming the path with winerror 2; both style writes recorded first."""
    rec, user32 = fakes
    user32.set_ret, user32.last_error = 0, 2
    with pytest.raises(OSError) as ei:
        _platform()._apply_wallpaper("C:/wp/a.jpg", "zoom")
    assert ei.value.winerror == 2, ei.value
    assert "C:\\wp\\a.jpg" in str(ei.value), ei.value
    assert [r[1] for r in rec if r[0] == "SetValueEx"] == ["WallpaperStyle", "TileWallpaper"], rec


# ---------------------------------------------------------------- WM-06


@pytest.mark.parametrize("case", ["path", "empty", "fail"])
def test_wm06_read(case, fakes, caplog):
    """WM-06: [path] buffer filled, return 1 → the string; [empty]
    return 1, empty buffer → None; [fail] return 0 → None and one WARNING. Each call is
    SPI(0x0073, 260, <260-wide c_wchar buffer>, 0); no registry call."""
    rec, user32 = fakes
    if case == "path":
        user32.get_value = "C:\\x\\a.jpg"
    elif case == "fail":
        user32.get_ret, user32.last_error = 0, 5
    caplog.set_level(logging.DEBUG)
    got = _platform()._read_wallpaper()
    assert got == {"path": "C:\\x\\a.jpg", "empty": None, "fail": None}[case]
    assert len(rec) == 1 and rec[0][0] == "SPI", rec
    _, action, param, buf, flags = rec[0]
    assert (action, param, flags) == (SPI_GETDESKWALLPAPER, MAX_PATH, 0), rec
    assert isinstance(buf, ctypes.Array) and buf._type_ is ctypes.c_wchar and len(buf) == MAX_PATH, buf
    warnings = [r for r in caplog.records
                if r.levelno == logging.WARNING and r.name.split(".")[0] == "variety"]
    assert len(warnings) == (1 if case == "fail" else 0), [r.getMessage() for r in warnings]


# ---------------------------------------------------------------- WM-08


def test_wm08_style_table_integrity():
    """WM-08: keys == MODES − {os}; each entry has style,
    tile, type REG_SZ and a non-empty source; spanned carries status measured, a source naming
    the Settings path it was read from, and a source quoting `WallpaperStyle '<style>'` for its
    own style (a reverted or mistyped entry fails)."""
    from variety.platform.base import MODES

    table = _styles()
    assert set(table) == set(MODES) - {"os"}, sorted(table)
    bad = [m for m, e in table.items()
           if not (isinstance(e.get("style"), str) and isinstance(e.get("tile"), str)
                   and e.get("type") == "REG_SZ" and e.get("source"))]
    assert bad == [], bad
    spanned = table["spanned"]
    assert spanned.get("status") == "measured", spanned
    assert "Settings > Background > Span" in spanned["source"], spanned
    assert "WallpaperStyle '%s'" % spanned["style"] in spanned["source"], spanned


# ---------------------------------------------------------------- BO-01, BO-02


def _windows_class_ast():
    tree = ast.parse(BACKEND_PY.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "WindowsPlatform":
            return node
    raise AssertionError("class WindowsPlatform not found in %s" % BACKEND_PY)


def _is_super_return(fn):
    """One statement `return super().<fn.name>(<the same arguments, passed through>)`."""
    body = [s for s in fn.body
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    if len(body) != 1 or not isinstance(body[0], ast.Return):
        return False
    call = body[0].value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and call.func.attr == fn.name and isinstance(call.func.value, ast.Call)
            and isinstance(call.func.value.func, ast.Name) and call.func.value.func.id == "super"):
        return False
    positional = [a.arg for a in fn.args.args[1:]]
    keywords = [a.arg for a in fn.args.kwonlyargs]
    got_pos = [a.id for a in call.args if isinstance(a, ast.Name)]
    got_kw = {k.arg: k.value.id for k in call.keywords if isinstance(k.value, ast.Name)}
    return got_pos == positional and got_kw == {k: k for k in keywords} and \
        len(call.args) == len(positional) and len(call.keywords) == len(keywords)


def test_bo01_precedence_overrides():
    """BO-01 (hook precedence): set_wallpaper,
    get_wallpaper, set_lock_screen, resolve_hook are each `return super().<name>(<same
    arguments>)`, so the base bodies run. The skeleton resolve_hook is replaced by a
    super-return: `Platform.resolve_hook` is abstract, so deleting the override leaves
    WindowsPlatform uninstantiable."""
    methods = {n.name: n for n in _windows_class_ast().body if isinstance(n, ast.FunctionDef)}
    bad = [name for name in ("set_wallpaper", "get_wallpaper", "set_lock_screen", "resolve_hook")
           if name not in methods or not _is_super_return(methods[name])]
    assert bad == [], bad


@pytest.mark.parametrize("case", ["hook_handled", "no_hook"])
def test_bo02_base_rule_through_overrides(case, tmp_path):
    """BO-02 (fake hook runner): run_hook and
    _apply_wallpaper patched on the instance. [hook_handled] script `<tmp>\\h.bat` exists,
    run_hook → HookResult(3, "", False) → no apply; [no_hook] script `<tmp>\\none` absent →
    _apply_wallpaper once, run_hook never."""
    from variety.platform.base import HookResult

    p = _platform()
    calls = []
    p.run_hook = lambda path, args, timeout=10: (calls.append(("run_hook", path, list(args))),
                                                 HookResult(3, "", False))[1]
    p._apply_wallpaper = lambda path, mode: calls.append(("_apply_wallpaper", path, mode))
    wp = str(tmp_path / "a.jpg")
    if case == "hook_handled":
        hook = tmp_path / "h.bat"
        hook.write_text("@exit /b 3\n", encoding="ascii")
        p.set_wallpaper(wp, "zoom", script=str(hook))
        assert calls == [("run_hook", str(hook), [wp, "manual", wp, "zoom"])], calls
    else:
        p.set_wallpaper(wp, "zoom", script=str(tmp_path / "none"))
        assert calls == [("_apply_wallpaper", wp, "zoom")], calls
