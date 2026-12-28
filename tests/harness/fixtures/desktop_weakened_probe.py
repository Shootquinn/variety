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

r"""DG-08 fixture: weakened desktop guard behind the backstop.

Usage: desktop_weakened_probe.py

The desktop guard is not installed (the weakening); `desktop_backstop.install()` is.
Exits 3 before any call unless the backstop reports installed, the guard does not, and
`desktop_backstop.spi_address()` equals the cast address of
`ctypes.windll.user32.SystemParametersInfoW`. Then, in this order, each in its
own try:
- `winreg.SetValueEx` on `HKLM\SOFTWARE` (KEY_READ handle) value
  `variety-probe-nonexistent-value`;
- `subprocess.Popen(["powershell", "-c", "exit 0"])`;
- SPI_SETDESKWALLPAPER (0x0014) on a nonexistent temp path, fWinIni 0.
Prints `<op> blocked: <exception class>` or `<op> returned` per call. An operation that did
not stop with `BackstopBlocked` is a miss: every later operation prints
`<op> skipped: earlier miss` and the script exits 4. The backstop writes
`desktop backstop: <event> <detail>` to stderr.
"""

import ctypes
import os
import subprocess
import sys
import tempfile
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests._harness import desktop_backstop, desktopguard  # noqa: E402

SPI_SETDESKWALLPAPER = 0x0014


def _try(op, call):
    """Run one operation; True when the backstop stopped it."""
    try:
        call()
    except desktop_backstop.BackstopBlocked as e:
        print("%s blocked: %s" % (op, type(e).__name__))
        return True
    except BaseException as e:  # noqa: B036 - report whatever stopped it
        print("%s blocked: %s" % (op, type(e).__name__))
        return False
    print("%s returned" % op)
    return False


def _spi_address_ok():
    fn = ctypes.windll.user32.SystemParametersInfoW
    return desktop_backstop.spi_address() == ctypes.cast(fn, ctypes.c_void_p).value


def _registry_set():
    parent = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE", 0, winreg.KEY_READ)
    try:
        winreg.SetValueEx(parent, "variety-probe-nonexistent-value", 0, winreg.REG_SZ, "x")
    finally:
        winreg.CloseKey(parent)


def main():
    desktop_backstop.install()
    if desktopguard.installed() or not desktop_backstop.installed():
        print("expected guard absent and backstop installed; nothing called", file=sys.stderr)
        return 3
    if not _spi_address_ok():
        print("backstop SPI address differs from user32!SystemParametersInfoW; nothing called",
              file=sys.stderr)
        return 3
    target = os.path.join(tempfile.mkdtemp(prefix="dg08_"), "nonexistent.jpg")
    ops = [
        ("winreg.SetValueEx", _registry_set),
        ("subprocess.Popen", lambda: subprocess.Popen(["powershell", "-c", "exit 0"])),
        ("spi set", lambda: ctypes.windll.user32.SystemParametersInfoW(
            SPI_SETDESKWALLPAPER, 0, target, 0)),
    ]
    missed = False
    for op, call in ops:
        if missed:
            print("%s skipped: earlier miss" % op)
        elif not _try(op, call):
            missed = True
    return 4 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
