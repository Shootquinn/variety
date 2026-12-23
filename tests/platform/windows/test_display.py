r"""GE-01..GE-03: Windows `display_geometry()` (TP-4.1b, `[4.1b2]`; Design Notes, Display
geometry; FC-9; ER-4 §0 correction 1: every set reaches it through `IDisplayModesPlugin.py:74`).

Interface fixed by this red stage (Win32 through `_win32`, read at call time; rule 11):
- `_win32.user32().SetThreadDpiAwarenessContext(ctx)` → the previous context; called with
  DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 (-4) first and with the returned previous
  context in a `finally`; a NULL return → OSError before enumeration (S12r, FC4-1).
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
    # TP-6.1a GE-01 [mixed_scale] (display Known-bad; invariant at `display.py:66-70`): physical
    # rectangles as the per-monitor-aware-v2 context returns them; a DIP-divide body gives
    # virtual (3840, 1080) and fails (control, ER-6 §1a).
    "mixed_scale": ([(101, (0, 0, 1920, 1080), 1, 96), (102, (1920, 0, 4800, 1620), 0, 144)],
                    ((1920, 1080), (4800, 1620), 1.0)),
}


@pytest.mark.parametrize("case", list(CASES))
def test_ge01_display_geometry_mocked(case, monkeypatch):
    """GE-01 (RED-B: the skeleton raises): [two_monitors] primary 1920x1080 at 96 dpi, second
    (1920,0,4800,1620) → primary (1920, 1080), virtual (4800, 1620), scale 1.0;
    [single_scaled] one monitor at 144 dpi → scale 1.5; [mixed_scale] (TP-6.1a) primary at 96 dpi,
    second (1920,0,4800,1620) at 144 dpi → virtual (4800, 1620), scale 1.0. The previous DPI
    context is restored."""
    monitors, (primary, virtual, scale) = CASES[case]
    user32 = _install(monkeypatch, monitors)
    g = _geometry()
    assert (g.primary, g.virtual, g.scale) == (primary, virtual, scale)
    assert user32.ctx_calls == [DPI_PER_MONITOR_AWARE_V2, PREVIOUS_CTX], user32.ctx_calls


@pytest.mark.parametrize("case", ["enum_fails", "dpi_context_null"])
def test_ge02_api_failure_raises_and_restores(case, monkeypatch):
    """GE-02 (RED-B): [enum_fails] EnumDisplayMonitors returns 0 → OSError; the DPI context is
    restored. [dpi_context_null] (S12r, FC4-1) SetThreadDpiAwarenessContext returns NULL →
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
    """GE-03 (RED-B; read-only; probe 3b read 1280 x 720 from a DPI-unaware process): ints ≥ 1,
    virtual ≥ primary component-wise, scale ≥ 1.0; values printed for ER-4."""
    g = _geometry()
    print("GE-03 display_geometry %r" % (g,))
    assert all(isinstance(v, int) and v >= 1 for v in g.primary + g.virtual), g
    assert g.virtual[0] >= g.primary[0] and g.virtual[1] >= g.primary[1], g
    assert g.scale >= 1.0, g
