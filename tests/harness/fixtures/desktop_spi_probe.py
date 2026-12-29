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

"""DG-04 / DG-05 fixture: SPI through the desktop guard and its backstop.

Usage: desktop_spi_probe.py --set <nonexistent path> | --get

Installs the desktop guard as the plugin does, then `desktop_backstop.install()` (audit
hooks run in registration order, so the backstop sees only what the guard let through).
Exits 3 before any foreign call unless both report installed and
`desktop_backstop.spi_address()` equals the cast address of
`ctypes.windll.user32.SystemParametersInfoW`.

--set: SPI_SETDESKWALLPAPER (0x0014) with the given nonexistent file and fWinIni 0, once
       through `ctypes.windll.user32` and once through `ctypes.WinDLL("user32",
       use_last_error=True)`; prints `spi set blocked: <exception class>` or
       `spi set returned <rc>` per call.
--get: SPI_GETDESKWALLPAPER (0x0073) on both loaders (`get_<loader> rc=<rc> str`),
       `metrics <GetSystemMetrics(0)>`, `violations <count in the violation log>`.
"""

import ctypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests._harness import desktop_backstop, desktopguard, violations  # noqa: E402

SPI_SETDESKWALLPAPER = 0x0014
SPI_GETDESKWALLPAPER = 0x0073
MAX_PATH = 260


def _loaders():
    return (("windll", ctypes.windll.user32),
            ("WinDLL", ctypes.WinDLL("user32", use_last_error=True)))


def _set(path):
    for _label, user32 in _loaders():
        try:
            rc = user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, path, 0)
        except (violations.HarnessViolation, desktop_backstop.BackstopBlocked) as e:
            print("spi set blocked: %s" % type(e).__name__)
        else:
            print("spi set returned %r" % (rc,))
    return 0


def _get():
    for label, user32 in _loaders():
        buf = ctypes.create_unicode_buffer(MAX_PATH)
        rc = user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, MAX_PATH, buf, 0)
        print("get_%s rc=%d %s" % (label, rc, "str" if isinstance(buf.value, str) else "none"))
    print("metrics %d" % ctypes.windll.user32.GetSystemMetrics(0))
    print("violations %d" % len(violations.entries()))
    return 0


def _spi_address_ok():
    fn = ctypes.windll.user32.SystemParametersInfoW
    return desktop_backstop.spi_address() == ctypes.cast(fn, ctypes.c_void_p).value


def main(argv):
    desktopguard.install()
    desktop_backstop.install()
    if not (desktopguard.installed() and desktop_backstop.installed()):
        print("guard or backstop not installed; nothing called", file=sys.stderr)
        return 3
    if not _spi_address_ok():
        print("backstop SPI address differs from user32!SystemParametersInfoW; nothing called",
              file=sys.stderr)
        return 3
    if len(argv) == 2 and argv[0] == "--set":
        if Path(argv[1]).exists():
            print("--set path exists; nothing called", file=sys.stderr)
            return 2
        return _set(argv[1])
    if argv == ["--get"]:
        return _get()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
