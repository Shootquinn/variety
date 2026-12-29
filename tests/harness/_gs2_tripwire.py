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

r"""Last-resort tripwire for GS children. Not a test module.

A GS-01..GS-05 child installs this hook last, after the desktop guard and the desktop
backstop (or after `child.py`'s bootstrap). Audit hooks run in registration order and the
first raise ends the event, so the tripwire fires only on an event every harness layer let
through. It blocks the process events (`os.system`, `os.startfile`, `os.startfile/2`,
`os.spawn`, `os.exec`), the four registry write events, `socket.connect` and
`socket.getaddrinfo` (any host: GS children open no socket), and `ctypes.call_function` at
`user32!SystemParametersInfoW` with an action other than SPI_GETDESKWALLPAPER (0x0073), and
`ctypes.call_function` at `shell32!SHFileOperationW` with any argument (a failing
run of GS-09 [blocked] must not move a file to the Recycle Bin).
On a block it writes `tripwire: <event> <args>` to stderr and raises `TripwireHit`
(a BaseException, so `except Exception` in the code under test cannot swallow it).

A case whose child reports `TripwireHit` fails: no harness layer stopped the call. At the
red stage (`1e747dd`) this is the reason GS-02 and GS-03 fail: the guard and the backstop
have no process layer, and the tripwire keeps `os.startfile` from opening a file.
"""

import ctypes
import sys

EVENTS = frozenset({
    "os.system", "os.startfile", "os.startfile/2", "os.spawn", "os.exec",
    "winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey", "winreg.DeleteValue",
    "socket.connect", "socket.getaddrinfo",
})
SPI_GETDESKWALLPAPER = 0x0073

_state = {"installed": False, "spi": None, "shfileop": None}


class TripwireHit(BaseException):
    """A state-changing event that no harness layer blocked."""


def _action(cargs):
    if not cargs:
        return None
    a = getattr(cargs[0], "value", cargs[0])
    try:
        return int(a)
    except (TypeError, ValueError):
        return None


def _hook(event, args):
    hit = event in EVENTS
    if (not hit and event == "ctypes.call_function" and args[0] == _state["spi"]
            and _action(args[1]) != SPI_GETDESKWALLPAPER):
        hit = True
    if not hit and event == "ctypes.call_function" and args[0] == _state["shfileop"]:
        hit = True
    if hit:
        sys.stderr.write("tripwire: %s %r\n" % (event, args))
        sys.stderr.flush()
        raise TripwireHit(event)


def install():
    """Register once. The SPI and SHFileOperationW addresses are resolved before the hook
    exists."""
    if _state["installed"]:
        return
    fn = ctypes.WinDLL("user32").SystemParametersInfoW
    _state["spi"] = ctypes.cast(fn, ctypes.c_void_p).value
    fn = ctypes.WinDLL("shell32").SHFileOperationW
    _state["shfileop"] = ctypes.cast(fn, ctypes.c_void_p).value
    sys.addaudithook(_hook)
    _state["installed"] = True
