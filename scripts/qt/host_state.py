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

r"""Host state for the two host-change runs: the toast run and the contrast run.

`scripts/qt/toast_run.py` and `scripts/qt/contrast_run.py` take the same three steps from
this module: the host-state read (`capture`), the state file (`write_state`, `read_state`) and
the comparison after the run (`differs`). Every function reads; none writes to Windows. The
one `SPI_SETHIGHCONTRAST` call is in `contrast_run.py` (CW-02). No Win32 call at import time.

`retry(call)` runs `call()` up to `WRITE_TRIES` times, `WRITE_RETRY_S`
apart, while it raises `PermissionError`: a sync client or a scanner holds a file under
OneDrive open for a moment (`os.replace` then raises `[WinError 5]`). `write_state` runs
its `os.replace` through it.

`capture()` → the nine `COMPARED` keys and the six `RECORDED` keys (HKCU unless noted):
- `flags`: `dwFlags` of `SPI_GETHIGHCONTRAST`;
- `registry_flags`: `Flags` (a `REG_SZ`) under `Control Panel\Accessibility\HighContrast`;
- `current_theme`: `CurrentTheme` under `Software\Microsoft\Windows\CurrentVersion\Themes`;
- `wallpaper`, `wallpaper_style`: `WallPaper`, `WallpaperStyle` under `Control Panel\Desktop`;
- `apps_use_light_theme`, `system_uses_light_theme`: `AppsUseLightTheme`,
  `SystemUsesLightTheme` under `...\Themes\Personalize`;
- `accent_color`: `AccentColor` under `Software\Microsoft\Windows\DWM`;
- `sys_colors`: `GetSysColor(0)` .. `GetSysColor(30)`, 31 integers;
- recorded, not compared (Windows writes them at a contrast switch and no set call puts
  them back): `default_scheme` (`lpszDefaultScheme` of `SPI_GETHIGHCONTRAST`; an empty
  value becomes `High Contrast Black` at the first switch on a host), `high_contrast_key`
  (every value of `...\HighContrast` as name → [type, data], read with `winreg.EnumValue`;
  binary data as a hex string),
  `high_contrast_scheme` (`High Contrast Scheme`) and `previous_high_contrast_scheme`
  (`Previous High Contrast Scheme MUI Value`) under `...\HighContrast`,
  `last_high_contrast_theme` (`LastHighContrastTheme` under `...\Themes`),
  `pre_high_contrast_scheme` (`Pre-High Contrast Scheme` under `...\Themes\HighContrast`).
A value or key that is absent reads as None.
"""

import json
import os
import time

SPI_GETHIGHCONTRAST = 0x0042
WRITE_TRIES = 8  # `retry`: tries of one call
WRITE_RETRY_S = 0.25
SYS_COLOR_COUNT = 31
COMPARED = ("flags", "registry_flags", "current_theme", "wallpaper", "wallpaper_style",
            "apps_use_light_theme", "system_uses_light_theme", "accent_color", "sys_colors")
RECORDED = ("default_scheme", "high_contrast_scheme", "previous_high_contrast_scheme",
            "last_high_contrast_theme", "pre_high_contrast_scheme", "high_contrast_key")
HIGH_CONTRAST_KEY = r"Control Panel\Accessibility\HighContrast"
THEMES_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes"
REGISTRY_ITEMS = {
    "registry_flags": (HIGH_CONTRAST_KEY, "Flags"),
    "current_theme": (THEMES_KEY, "CurrentTheme"),
    "wallpaper": (r"Control Panel\Desktop", "WallPaper"),
    "wallpaper_style": (r"Control Panel\Desktop", "WallpaperStyle"),
    "apps_use_light_theme": (THEMES_KEY + r"\Personalize", "AppsUseLightTheme"),
    "system_uses_light_theme": (THEMES_KEY + r"\Personalize", "SystemUsesLightTheme"),
    "accent_color": (r"Software\Microsoft\Windows\DWM", "AccentColor"),
    "high_contrast_scheme": (HIGH_CONTRAST_KEY, "High Contrast Scheme"),
    "previous_high_contrast_scheme": (HIGH_CONTRAST_KEY,
                                      "Previous High Contrast Scheme MUI Value"),
    "last_high_contrast_theme": (THEMES_KEY, "LastHighContrastTheme"),
    "pre_high_contrast_scheme": (THEMES_KEY + r"\HighContrast", "Pre-High Contrast Scheme"),
}


def high_contrast_struct():
    """The `HIGHCONTRASTW` class (built at the call: no ctypes type at import time)."""
    import ctypes
    from ctypes import wintypes

    class HIGHCONTRASTW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwFlags", wintypes.DWORD),
                    ("lpszDefaultScheme", wintypes.LPWSTR)]

    return HIGHCONTRASTW


def user32():
    import ctypes
    from ctypes import wintypes

    dll = ctypes.WinDLL("user32", use_last_error=True)
    dll.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID,
                                          wintypes.UINT]
    dll.SystemParametersInfoW.restype = wintypes.BOOL
    dll.GetSysColor.argtypes = [ctypes.c_int]
    dll.GetSysColor.restype = wintypes.DWORD
    return dll


def read_high_contrast():
    """`{"flags": int, "default_scheme": str}` from `SPI_GETHIGHCONTRAST` (a read)."""
    import ctypes

    hc = high_contrast_struct()()
    hc.cbSize = ctypes.sizeof(hc)
    if not user32().SystemParametersInfoW(SPI_GETHIGHCONTRAST, hc.cbSize, ctypes.byref(hc), 0):
        raise OSError(None, "SPI_GETHIGHCONTRAST failed", None, ctypes.get_last_error())
    return {"flags": int(hc.dwFlags), "default_scheme": hc.lpszDefaultScheme or ""}


def read_value(key, name):
    """One HKCU value, or None when the key or the value is absent."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            value, _kind = winreg.QueryValueEx(handle, name)
    except FileNotFoundError:
        return None
    return value


def read_key(key):
    """Every value of one HKCU key as `{name: [type, data]}` (binary data as a hex string),
    or None when the key is absent."""
    import winreg

    values = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            for index in range(winreg.QueryInfoKey(handle)[1]):
                name, data, kind = winreg.EnumValue(handle, index)
                values[name] = [kind, data.hex() if isinstance(data, bytes) else data]
    except FileNotFoundError:
        return None
    return dict(sorted(values.items()))


def capture():
    items = read_high_contrast()
    for item, (key, name) in REGISTRY_ITEMS.items():
        items[item] = read_value(key, name)
    items["high_contrast_key"] = read_key(HIGH_CONTRAST_KEY)
    dll = user32()
    items["sys_colors"] = [int(dll.GetSysColor(index)) for index in range(SYS_COLOR_COUNT)]
    return items


def differs(captured, now, keys=COMPARED):
    """The sorted `keys` whose value in `now` is not the captured one."""
    return sorted(key for key in keys if now.get(key) != captured.get(key))


def retry(call):
    """`call()`, tried again after `WRITE_RETRY_S` while it raises `PermissionError`,
    `WRITE_TRIES` tries in all; the last error is raised. Returns the call's value."""
    for attempt in range(1, WRITE_TRIES + 1):
        try:
            return call()
        except PermissionError:
            if attempt == WRITE_TRIES:
                raise
            time.sleep(WRITE_RETRY_S)


def write_state(path, state):
    """Write the JSON state file through a temporary file beside it (a reader never sees half
    a file) and read it back; `OSError` when it cannot be written or reads back different.
    The `os.replace` goes through `retry`."""
    path = str(path)
    temporary = path + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        retry(lambda: os.replace(temporary, path))
    except OSError:
        if os.path.isfile(temporary):
            os.remove(temporary)
        raise
    if read_state(path) != state:
        raise OSError("state file %s reads back different" % path)


def read_state(path):
    with open(str(path), encoding="utf-8") as f:
        return json.load(f)
