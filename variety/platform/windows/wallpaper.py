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

r"""Windows wallpaper set and read.

`apply_wallpaper(path, mode)` writes `WallpaperStyle` and `TileWallpaper` as REG_SZ under
`HKEY_CURRENT_USER\Control Panel\Desktop` (mode `os` leaves both), then sets the wallpaper with
`SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, path, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)`.
A 0 return raises OSError; style values already written stay (the core's `do_set_wp` logs it).
`read_wallpaper()` reads the path with SPI_GETDESKWALLPAPER into a MAX_PATH buffer and never
raises: it returns None on an empty value or a 0 return (one WARNING).

`winreg` and `_win32.user32()` are read by attribute at call time:
tests fake them and the desktop guard sees every real call.
"""

import ctypes
import logging
import os
import winreg

from variety.platform.windows import _win32

logger = logging.getLogger("variety.platform.windows.wallpaper")

# SystemParametersInfoW actions: Learn "SystemParametersInfoW function (winuser.h)".
SPI_SETDESKWALLPAPER = 0x0014
SPI_GETDESKWALLPAPER = 0x0073
# fWinIni flags: Learn names them without numbers; Wine include/winuser.h (secondary)
# gives 1 and 2.
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02
# Learn "Maximum Path Length Limitation".
MAX_PATH = 260

DESKTOP_KEY = "Control Panel\\Desktop"

# Display mode → (WallpaperStyle, TileWallpaper), both REG_SZ. Learn "Theme File Format"
# gives Fill, Fit, Stretch, Center, Tile. `spanned` 22/0 REG_SZ is the value Windows writes
# for Settings > Background > Span. Mirror: tests/fixtures/win_style_values.json.
STYLES = {
    "zoom": ("10", "0"),       # Fill
    "scaled": ("6", "0"),      # Fit
    "stretched": ("2", "0"),   # Stretch
    "centered": ("0", "0"),    # Center
    "wallpaper": ("0", "1"),   # Tile
    "spanned": ("22", "0"),    # Span
}


def apply_wallpaper(path, mode):
    p = os.path.normpath(os.path.abspath(path))
    if mode != "os":
        if mode not in STYLES:
            raise ValueError("display mode %r has no Windows style" % (mode,))
        style, tile = STYLES[mode]
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP_KEY, 0, winreg.KEY_SET_VALUE)
        try:
            winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, style)
            winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, tile)
        finally:
            winreg.CloseKey(key)
    ok = _win32.user32().SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, p,
                                               SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(None, "SystemParametersInfoW(SPI_SETDESKWALLPAPER) failed for %s" % p,
                      None, err)


def read_wallpaper():
    buf = ctypes.create_unicode_buffer(MAX_PATH)
    ok = _win32.user32().SystemParametersInfoW(SPI_GETDESKWALLPAPER, MAX_PATH, buf, 0)
    if not ok:
        logger.warning("read_wallpaper: SystemParametersInfoW(SPI_GETDESKWALLPAPER) failed, "
                       "WinError %d", ctypes.get_last_error())
        return None
    return buf.value or None
