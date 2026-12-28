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

r"""Desktop backstop: an audit hook that blocks desktop-changing calls in test processes.

`install()` adds a `sys.addaudithook` hook that blocks:
- `winreg.CreateKey`, `winreg.SetValue`, `winreg.DeleteKey`, `winreg.DeleteValue` (the
  seven winreg write calls fire these four events);
- `subprocess.Popen` whose first command-line token has a blocked basename (on Windows the
  event's `args` is the `list2cmdline` string);
- `ctypes.call_function` at an address in the blocked-address table whose first
  argument is outside the row's allowed set: `user32!SystemParametersInfoW` with
  `SPI_ALLOWED` (the event carries the pointer and the argument tuple, action first; the
  pointer is the same under `windll` and `WinDLL(use_last_error=True)`);
- the process events `os.system`, `os.startfile`, `os.startfile/2`, `os.spawn`, `os.exec`
  (event argument tuples as raised by CPython 3.14.10), always.
On a block it writes `desktop backstop: <event> <detail>` to stderr and raises
`BackstopBlocked` (an OSError) before the call runs. Audit hooks run in registration order
and cannot be removed, so installed after the desktop guard it fires only on an event the
guard let through.

One copy of the blocked basename list, the first-token parser (`blocked_command`), the
process events, the blocked-address table (`BLOCKED_ADDRESSES`, `register_blocked`,
`blocked_call`) and the SPI address (`spi_address`); `desktopguard.py` imports them.
`register_blocked(dll, name, allowed_first_args)` works before or after `install()`: it
resolves the address at registration and the hook reads the live table.
"""

import ctypes
import ntpath
import os
import sys

BLOCKED_BASENAMES = frozenset({"powershell", "pwsh", "reg", "rundll32", "convert"})
REGISTRY_EVENTS = frozenset({"winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey",
                             "winreg.DeleteValue"})
PROCESS_EVENTS = frozenset({"os.system", "os.startfile", "os.startfile/2", "os.spawn",
                            "os.exec"})
SPI_GETDESKWALLPAPER = 0x0073
SPI_ALLOWED = frozenset({SPI_GETDESKWALLPAPER})

# (dll, name, allowed first arguments) per state-changing Win32 function. A commit
# that adds a state-changing Win32 call adds its row here with a known-bad.
BLOCKED_ADDRESSES = [
    ("user32", "SystemParametersInfoW", SPI_ALLOWED),
    ("shell32", "SHFileOperationW", frozenset()),  # trash; GS-09
]

_state = {"installed": False, "spi": None}
_resolved = {}  # address -> ("dll!name", allowed first arguments)


class BackstopBlocked(OSError):
    """A registry write, blocked process or SPI set that reached the backstop."""


def _first_token(args):
    """First command-line token of a list (item 0, str or PathLike) or a string."""
    if isinstance(args, bytes):
        args = args.decode("utf-8", "replace")
    if isinstance(args, os.PathLike):
        return os.fspath(args)
    if isinstance(args, str):
        s = args.lstrip()
        if not s:
            return ""
        if s[0] == '"':
            end = s.find('"', 1)
            return s[1:] if end < 0 else s[1:end]
        return s.split(None, 1)[0]
    try:
        first = args[0]
    except (TypeError, IndexError, KeyError):
        return ""
    if isinstance(first, bytes):
        return first.decode("utf-8", "replace")
    return os.fspath(first) if isinstance(first, os.PathLike) else str(first)


def blocked_command(args):
    """True when the first token's basename (case-insensitive, `.exe` optional) is blocked."""
    token = _first_token(args).strip().strip('"')
    if not token:
        return False
    base = ntpath.basename(token).lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base in BLOCKED_BASENAMES


def _address(dll, name):
    fn = getattr(ctypes.WinDLL(dll), name)
    return ctypes.cast(fn, ctypes.c_void_p).value


def _add_row(dll, name, allowed):
    address = _address(dll, name)
    table = dict(_resolved)
    table[address] = ("%s!%s" % (dll, name), frozenset(allowed))
    _resolved.clear()
    _resolved.update(table)
    return address


def _resolve_table():
    """Resolve every BLOCKED_ADDRESSES row once (before the hook exists)."""
    if _state["spi"] is None:
        for dll, name, allowed in BLOCKED_ADDRESSES:
            address = _add_row(dll, name, allowed)
            if (dll, name) == ("user32", "SystemParametersInfoW"):
                _state["spi"] = address


def register_blocked(dll, name, allowed_first_args):
    """Add a row to the table; valid before or after install(). Returns the address."""
    _resolve_table()
    BLOCKED_ADDRESSES.append((dll, name, frozenset(allowed_first_args)))
    return _add_row(dll, name, allowed_first_args)


def blocked_call(pointer, cargs):
    """`dll!name` for a call at a table address with a first argument outside its allowed
    set, else None."""
    row = _resolved.get(pointer)
    if row is None:
        return None
    label, allowed = row
    return label if spi_action(cargs) not in allowed else None


def spi_address():
    """Address of `user32!SystemParametersInfoW` (the table's first row), resolved once."""
    _resolve_table()
    return _state["spi"]


def spi_action(cargs):
    """The SPI action (first argument) as an int, or None."""
    if not cargs:
        return None
    action = cargs[0]
    action = getattr(action, "value", action)
    try:
        return int(action)
    except (TypeError, ValueError):
        return None


def spi_set(pointer, cargs):
    """True for a call at the SPI address whose action is outside the allowlist (one table
    lookup)."""
    return pointer == spi_address() and blocked_call(pointer, cargs) is not None


def _block(event, detail):
    sys.stderr.write("desktop backstop: %s %s\n" % (event, detail))
    sys.stderr.flush()
    raise BackstopBlocked("desktop backstop: %s %s blocked" % (event, detail))


def _hook(event, args):
    if event in REGISTRY_EVENTS:
        _block(event, repr(args[1:2]))
    elif event == "subprocess.Popen":
        executable, cmd = args[0], args[1]
        if blocked_command(cmd) or (executable and blocked_command([executable])):
            _block(event, repr(_first_token(cmd)))
    elif event in PROCESS_EVENTS:
        _block(event, repr(args[:2]))
    elif event == "ctypes.call_function":
        label = blocked_call(args[0], args[1])
        if label == "user32!SystemParametersInfoW":
            _block(event, "SystemParametersInfoW action 0x%04X" % (spi_action(args[1]) or 0))
        elif label is not None:
            _block(event, "%s first argument %r" % (label, spi_action(args[1])))


def install():
    """Register the hook once per process (audit hooks cannot be removed)."""
    if _state["installed"]:
        return
    _resolve_table()  # resolved before the hook exists: no call_function event of our own
    sys.addaudithook(_hook)
    _state["installed"] = True


def installed():
    return _state["installed"]
