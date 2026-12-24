r"""Host state for the two host-change runs (TP-7.1f2; phase 3 plan rule 19; W2-SE1 N-2).

`scripts/qt/toast_run.py` and `scripts/qt/contrast_run.py` take the same three steps from
this module: the host-state read (`capture`), the state file (`write_state`, `read_state`) and
the comparison after the run (`differs`). Every function reads; none writes to Windows. The
one `SPI_SETHIGHCONTRAST` call is in `contrast_run.py` (CW-02). No Win32 call at import time.

`capture()` → the ten `COMPARED` keys and the four `RECORDED` keys (HKCU unless noted):
- `flags`, `default_scheme`: `dwFlags` and `lpszDefaultScheme` of `SPI_GETHIGHCONTRAST`;
- `registry_flags`: `Flags` (a `REG_SZ`) under `Control Panel\Accessibility\HighContrast`;
- `current_theme`: `CurrentTheme` under `Software\Microsoft\Windows\CurrentVersion\Themes`;
- `wallpaper`, `wallpaper_style`: `WallPaper`, `WallpaperStyle` under `Control Panel\Desktop`;
- `apps_use_light_theme`, `system_uses_light_theme`: `AppsUseLightTheme`,
  `SystemUsesLightTheme` under `...\Themes\Personalize`;
- `accent_color`: `AccentColor` under `Software\Microsoft\Windows\DWM`;
- `sys_colors`: `GetSysColor(0)` .. `GetSysColor(30)`, 31 integers;
- recorded, not compared (Windows writes them at a contrast switch, probe 7m):
  `high_contrast_scheme` (`High Contrast Scheme`) and `previous_high_contrast_scheme`
  (`Previous High Contrast Scheme MUI Value`) under `...\HighContrast`,
  `last_high_contrast_theme` (`LastHighContrastTheme` under `...\Themes`),
  `pre_high_contrast_scheme` (`Pre-High Contrast Scheme` under `...\Themes\HighContrast`).
A value or key that is absent reads as None.
"""

import json
import os

SPI_GETHIGHCONTRAST = 0x0042
SYS_COLOR_COUNT = 31
COMPARED = ("flags", "default_scheme", "registry_flags", "current_theme", "wallpaper",
            "wallpaper_style", "apps_use_light_theme", "system_uses_light_theme",
            "accent_color", "sys_colors")
RECORDED = ("high_contrast_scheme", "previous_high_contrast_scheme",
            "last_high_contrast_theme", "pre_high_contrast_scheme")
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


def capture():
    items = read_high_contrast()
    for item, (key, name) in REGISTRY_ITEMS.items():
        items[item] = read_value(key, name)
    dll = user32()
    items["sys_colors"] = [int(dll.GetSysColor(index)) for index in range(SYS_COLOR_COUNT)]
    return items


def differs(captured, now, keys=COMPARED):
    """The sorted `keys` whose value in `now` is not the captured one."""
    return sorted(key for key in keys if now.get(key) != captured.get(key))


def write_state(path, state):
    """Write the JSON state file through a temporary file beside it (a reader never sees half
    a file) and read it back; `OSError` when it cannot be written or reads back different."""
    path = str(path)
    temporary = path + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(temporary, path)
    except OSError:
        if os.path.isfile(temporary):
            os.remove(temporary)
        raise
    if read_state(path) != state:
        raise OSError("state file %s reads back different" % path)


def read_state(path):
    with open(str(path), encoding="utf-8") as f:
        return json.load(f)
