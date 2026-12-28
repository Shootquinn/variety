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

r"""GE-01..GE-03: Windows `display_geometry()`; every wallpaper set reaches it through
`IDisplayModesPlugin.py:74`.

Interface (Win32 through `_win32`, read at call time by attribute, so a fake can replace it):
- `_win32.user32().SetThreadDpiAwarenessContext(ctx)` → the previous context; called with
  DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 (-4) first and with the returned previous
  context in a `finally`; a NULL return → OSError before enumeration.
- `_win32.user32().EnumDisplayMonitors(None, None, callback, 0)`: `callback(hmon, hdc, lprect,
  lparam)` per monitor, nonzero to continue; a 0 return → OSError.
- `_win32.user32().GetMonitorInfoW(hmon, byref(info))`: `info.rcMonitor.left/top/right/bottom`
  and `info.dwFlags` (MONITORINFOF_PRIMARY = 1); a 0 return → OSError.
- `_win32.shcore().GetDpiForMonitor(hmon, 0, byref(dpi_x), byref(dpi_y))` (MDT_EFFECTIVE_DPI
  = 0) → HRESULT; nonzero → OSError.
- Result `DisplayGeometry(primary=(w, h) of the primary monitor, virtual=(w, h) of the union
  of monitor rectangles, scale=primary dpi_x / 96)`.
"""

import ctypes

import pytest

DPI_PER_MONITOR_AWARE_V2 = -4
PREVIOUS_CTX = 0x1234


def _target(ref):
    if hasattr(ref, "_obj"):
        return ref._obj
    if hasattr(ref, "contents"):
        return ref.contents
    return ref


def _signed(v):
    v = getattr(v, "value", v)
    return None if v is None else ctypes.c_ssize_t(v).value


class FakeUser32:
    def __init__(self, monitors, enum_ret=1, ctx_null=False):
        self.monitors = monitors  # [(hmon, (left, top, right, bottom), flags, dpi)]
        self.enum_ret = enum_ret
        self.ctx_null = ctx_null
        self.ctx_calls = []
        self.enum_calls = 0

    def SetThreadDpiAwarenessContext(self, ctx):
        self.ctx_calls.append(_signed(ctx))
        if self.ctx_null:
            ctypes.set_last_error(87)
            return 0
        return PREVIOUS_CTX if len(self.ctx_calls) == 1 else DPI_PER_MONITOR_AWARE_V2

    def EnumDisplayMonitors(self, hdc, clip, callback, lparam):
        self.enum_calls += 1
        if not self.enum_ret:
            ctypes.set_last_error(87)
            return 0
        for hmon, *_ in self.monitors:
            if not callback(hmon, None, None, 0):
                break
        return 1

    def GetMonitorInfoW(self, hmon, ref):
        info = _target(ref)
        for h, (left, top, right, bottom), flags, _dpi in self.monitors:
            if h == _signed(hmon):
                r = info.rcMonitor
                r.left, r.top, r.right, r.bottom = left, top, right, bottom
                info.dwFlags = flags
                return 1
        return 0


class FakeShcore:
    def __init__(self, monitors):
        self.dpi = {h: dpi for h, _r, _f, dpi in monitors}

    def GetDpiForMonitor(self, hmon, kind, ref_x, ref_y):
        assert getattr(kind, "value", kind) == 0, kind
        _target(ref_x).value = _target(ref_y).value = self.dpi[_signed(hmon)]
        return 0


def _install(monkeypatch, monitors, enum_ret=1, ctx_null=False):
    from variety.platform.windows import _win32

    user32 = FakeUser32(monitors, enum_ret, ctx_null)
    monkeypatch.setattr(_win32, "user32", lambda: user32, raising=False)
    monkeypatch.setattr(_win32, "shcore", lambda: FakeShcore(monitors), raising=False)
    return user32


def _geometry():
    from variety.platform.windows import WindowsPlatform
    return WindowsPlatform().display_geometry()


CASES = {
    "two_monitors": ([(101, (0, 0, 1920, 1080), 1, 96), (102, (1920, 0, 4800, 1620), 0, 96)],
                     ((1920, 1080), (4800, 1620), 1.0)),
    "single_scaled": ([(101, (0, 0, 1920, 1080), 1, 144)], ((1920, 1080), (1920, 1080), 1.5)),
    # GE-01 [mixed_scale] (known-bad; invariant at `display.py:66-70`): physical
    # rectangles as the per-monitor-aware-v2 context returns them; a DIP-divide body gives
    # virtual (3840, 1080) and fails.
    "mixed_scale": ([(101, (0, 0, 1920, 1080), 1, 96), (102, (1920, 0, 4800, 1620), 0, 144)],
                    ((1920, 1080), (4800, 1620), 1.0)),
}


@pytest.mark.parametrize("case", list(CASES))
def test_ge01_display_geometry_mocked(case, monkeypatch):
    """GE-01: [two_monitors] primary 1920x1080 at 96 dpi, second
    (1920,0,4800,1620) → primary (1920, 1080), virtual (4800, 1620), scale 1.0;
    [single_scaled] one monitor at 144 dpi → scale 1.5; [mixed_scale] primary at 96 dpi,
    second (1920,0,4800,1620) at 144 dpi → virtual (4800, 1620), scale 1.0. The previous DPI
    context is restored."""
    monitors, (primary, virtual, scale) = CASES[case]
    user32 = _install(monkeypatch, monitors)
    g = _geometry()
    assert (g.primary, g.virtual, g.scale) == (primary, virtual, scale)
    assert user32.ctx_calls == [DPI_PER_MONITOR_AWARE_V2, PREVIOUS_CTX], user32.ctx_calls


@pytest.mark.parametrize("case", ["enum_fails", "dpi_context_null"])
def test_ge02_api_failure_raises_and_restores(case, monkeypatch):
    """GE-02: [enum_fails] EnumDisplayMonitors returns 0 → OSError; the DPI context is
    restored. [dpi_context_null] SetThreadDpiAwarenessContext returns NULL →
    OSError naming it before enumeration; one context call, nothing to restore."""
    if case == "enum_fails":
        user32 = _install(monkeypatch, CASES["two_monitors"][0], enum_ret=0)
        with pytest.raises(OSError):
            _geometry()
        assert user32.ctx_calls == [DPI_PER_MONITOR_AWARE_V2, PREVIOUS_CTX], user32.ctx_calls
    else:
        user32 = _install(monkeypatch, CASES["two_monitors"][0], ctx_null=True)
        with pytest.raises(OSError, match="SetThreadDpiAwarenessContext"):
            _geometry()
        assert (user32.ctx_calls, user32.enum_calls) == ([DPI_PER_MONITOR_AWARE_V2], 0), (
            user32.ctx_calls, user32.enum_calls)


def test_ge03_real_call_on_this_host(capsys):
    """GE-03 (read-only; a DPI-unaware process reads scaled sizes, e.g. 1280 x 720 for
    1920 x 1080 at 150 %): ints ≥ 1, virtual ≥ primary component-wise, scale ≥ 1.0; values
    printed."""
    g = _geometry()
    print("GE-03 display_geometry %r" % (g,))
    assert all(isinstance(v, int) and v >= 1 for v in g.primary + g.virtual), g
    assert g.virtual[0] >= g.primary[0] and g.virtual[1] >= g.primary[1], g
    assert g.scale >= 1.0, g


# ------------------------------------------------------------ TSW-01

TEXT_KEY = "Software\\Microsoft\\Accessibility"
TEXT_VALUE = "TextScaleFactor"
REG_SZ, REG_DWORD = 1, 4


class _Key:
    def __init__(self, reg):
        self.reg = reg

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.reg.closed += 1
        return False

    def Close(self):
        self.reg.closed += 1


class FakeWinreg:
    """`winreg` stand-in for `display.text_scale()`: one key, one value; read calls recorded.
    `value` is `(data, kind)` or None (value absent); `key` False → the key is absent."""

    HKEY_CURRENT_USER = 0x80000001
    HKEY_LOCAL_MACHINE = 0x80000002
    KEY_READ = 0x20019
    REG_SZ, REG_DWORD = REG_SZ, REG_DWORD

    def __init__(self, value, key=True):
        self.value, self.key = value, key
        self.opens, self.queries, self.closed = [], [], 0

    def OpenKey(self, hive, sub_key, reserved=0, access=0x20019):
        self.opens.append((hive, sub_key))
        if not self.key:
            raise FileNotFoundError(2, "key absent")
        return _Key(self)

    def QueryValueEx(self, key, name):
        self.queries.append(name)
        if self.value is None:
            raise FileNotFoundError(2, "value absent")
        return self.value

    def CloseKey(self, key):
        self.closed += 1

    def __getattr__(self, name):  # a write call or any other member fails the test
        raise AssertionError("TSW-01: winreg.%s used" % name)


TSW_CASES = {
    "150": ((150, REG_DWORD), True, 1.5),
    "absent_value": (None, True, 1.0),
    "absent_key": ((150, REG_DWORD), False, 1.0),
    "clamp_low": ((50, REG_DWORD), True, 1.0),
    "clamp_high": ((400, REG_DWORD), True, 2.25),
    "wrong_type": (("150", REG_SZ), True, 1.0),
}


@pytest.mark.parametrize("case", [*TSW_CASES, "no_cache"])
def test_tsw01_text_scale(case, monkeypatch):
    """TSW-01: `variety.platform.windows.display.text_scale()` reads the value
    `TextScaleFactor` under `HKCU\\Software\\Microsoft\\Accessibility` through
    `display.winreg` (by attribute), divides by 100, clamps to 1.0..`TEXT_SCALE_MAX`
    and returns a float; it never raises. [150] → 1.5; [absent_value] (zero) → 1.0;
    [absent_key] → 1.0, and an `OpenKey` that raises `PermissionError` → 1.0 (a body that
    catches `FileNotFoundError` alone fails this part); [clamp_low] 50 →
    1.0; [clamp_high] 400 → 2.25, through
    `TEXT_SCALE_MAX`; [wrong_type] the string `150` → 1.0; [no_cache] 100 then 200 → 1.0 then
    2.0, two key opens, and `WindowsPlatform.text_scale` (`backend.py`) returns the module
    function's value at each call. Every opened key is closed."""
    from variety.platform import base
    from variety.platform.windows import display

    assert base.TEXT_SCALE_MAX == 2.25
    if case == "no_cache":
        reg = FakeWinreg((100, REG_DWORD))
        monkeypatch.setattr(display, "winreg", reg, raising=False)
        first = display.text_scale()
        reg.value = (200, REG_DWORD)
        second = display.text_scale()
        assert (first, second) == (1.0, 2.0)
        assert len(reg.opens) == 2 and reg.closed == 2, (reg.opens, reg.closed)
        from variety.platform.windows import backend

        host = object.__new__(backend.WindowsPlatform)
        reg.value = (125, REG_DWORD)
        assert backend.WindowsPlatform.text_scale(host) == 1.25
        reg.value = (175, REG_DWORD)
        assert backend.WindowsPlatform.text_scale(host) == 1.75
        return
    value, key, want = TSW_CASES[case]
    reg = FakeWinreg(value, key)
    monkeypatch.setattr(display, "winreg", reg, raising=False)
    got = display.text_scale()
    assert type(got) is float and got == want, got
    if case == "clamp_high":
        assert got == base.TEXT_SCALE_MAX
    assert reg.opens == [(FakeWinreg.HKEY_CURRENT_USER, TEXT_KEY)], reg.opens
    assert reg.queries == ([TEXT_VALUE] if key else []), reg.queries
    assert reg.closed == (1 if key else 0), reg.closed
    if case == "absent_key":
        denied = FakeWinreg(value)

        def refuse(hive, sub_key, reserved=0, access=0x20019):
            denied.opens.append((hive, sub_key))
            raise PermissionError(13, "access denied")

        denied.OpenKey = refuse
        monkeypatch.setattr(display, "winreg", denied, raising=False)
        got = display.text_scale()
        assert type(got) is float and got == 1.0, got
        assert len(denied.opens) == 1 and denied.queries == [], (denied.opens,
                                                                  denied.queries)
