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

"""Windows display geometry in physical pixels.

The calling thread switches to DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 so monitor
rectangles come back in physical pixels, and the previous context is restored in `finally`.
A NULL return from SetThreadDpiAwarenessContext leaves the thread's awareness unchanged, so it
raises OSError before enumeration.
`primary` is the size of the monitor flagged MONITORINFOF_PRIMARY, `virtual` the size of the
union of all monitor rectangles, `scale` the primary monitor's effective DPI / 96. Any API
failure raises OSError (callers: `IDisplayModesPlugin` inside `apply_display_mode`'s `try`,
and `reload_config` only when `min_size_enabled`).

`text_scale()` is the "Text size" setting: the value
`TextScaleFactor` (a percent, `REG_DWORD`) of the HKCU key `TEXT_SCALE_KEY`,
divided by 100 and clamped to 1.0..`TEXT_SCALE_MAX`. A missing key or value, a value that is
no `int` and any `OSError` give 1.0; it never raises and keeps no cache (one read takes
about 12 µs). `winreg` is read through this module at call time, so tests replace it.
"""

import ctypes
import winreg

from variety.platform.base import TEXT_SCALE_MAX, DisplayGeometry
from variety.platform.windows import _win32

# windef.h; Learn "DPI_AWARENESS_CONTEXT handle".
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
# Learn "MONITORINFO structure" names the flag without a number; Wine include/winuser.h
# (secondary) gives 1.
MONITORINFOF_PRIMARY = 1
# ShellScalingApi.h; Learn "MONITOR_DPI_TYPE enumeration".
MDT_EFFECTIVE_DPI = 0
USER_DEFAULT_DPI = 96
# The value reads 150 with the Settings "Text size" slider at 150 %.
TEXT_SCALE_KEY = r"Software\Microsoft\Accessibility"
TEXT_SCALE_VALUE = "TextScaleFactor"


def _fail(what):
    return OSError(None, "display_geometry: %s failed" % what, None, ctypes.get_last_error())


def display_geometry():
    user32 = _win32.user32()
    previous = user32.SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
    if not previous:
        raise _fail("SetThreadDpiAwarenessContext")
    try:
        handles = []

        def collect(hmon, hdc, rect, lparam):
            handles.append(hmon)
            return 1

        callback = _win32.MONITORENUMPROC(collect)
        if not user32.EnumDisplayMonitors(None, None, callback, 0):
            raise _fail("EnumDisplayMonitors")
        rects, primary = [], None
        for hmon in handles:
            info = _win32.MONITORINFO()
            info.cbSize = ctypes.sizeof(_win32.MONITORINFO)
            if not user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                raise _fail("GetMonitorInfoW")
            r = info.rcMonitor
            rects.append((r.left, r.top, r.right, r.bottom))
            if info.dwFlags & MONITORINFOF_PRIMARY:
                primary = (hmon, rects[-1])
        if primary is None:
            raise _fail("no primary monitor")
        dpi_x, dpi_y = ctypes.c_uint(), ctypes.c_uint()
        hr = _win32.shcore().GetDpiForMonitor(primary[0], MDT_EFFECTIVE_DPI,
                                              ctypes.byref(dpi_x), ctypes.byref(dpi_y))
        if hr != 0:
            raise OSError(None, "display_geometry: GetDpiForMonitor HRESULT 0x%08X"
                          % (hr & 0xFFFFFFFF))
        left, top, right, bottom = primary[1]
        virtual = (max(r[2] for r in rects) - min(r[0] for r in rects),
                   max(r[3] for r in rects) - min(r[1] for r in rects))
        return DisplayGeometry(primary=(right - left, bottom - top), virtual=virtual,
                               scale=dpi_x.value / USER_DEFAULT_DPI)
    finally:
        if previous:
            user32.SetThreadDpiAwarenessContext(previous)


def text_scale():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TEXT_SCALE_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, TEXT_SCALE_VALUE)
    except OSError:
        return 1.0
    if type(value) is not int:
        return 1.0
    return float(min(max(value / 100.0, 1.0), TEXT_SCALE_MAX))
