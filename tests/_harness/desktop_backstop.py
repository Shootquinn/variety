r"""Desktop backstop (TP-4.0 harness rule 10; Manager §4 item 6; Step 3 C-61 pattern).

`install()` adds a `sys.addaudithook` hook that blocks:
- `winreg.CreateKey`, `winreg.SetValue`, `winreg.DeleteKey`, `winreg.DeleteValue` (the
  seven write calls fire these four events; ER-4 §0 correction 5, probe 3a);
- `subprocess.Popen` whose first command-line token has a blocked basename (on Windows the
  event's `args` is the `list2cmdline` string; ER-4 §0 correction 4);
- `ctypes.call_function` at the `user32!SystemParametersInfoW` address with an action
  outside `SPI_ALLOWED` (the event carries the pointer and the argument tuple, action first;
  the pointer is the same under `windll` and `WinDLL(use_last_error=True)`; probe 3a).
On a block it writes `desktop backstop: <event> <detail>` to stderr and raises
`BackstopBlocked` (an OSError) before the call runs. Audit hooks run in registration order
and cannot be removed, so installed after the desktop guard it fires only on an event the
guard let through.

One copy of the blocked basename list, the first-token parser (`blocked_command`) and the
SPI address (`spi_address`); `desktopguard.py` imports them.
"""

import ctypes
import ntpath
import os
import sys

BLOCKED_BASENAMES = frozenset({"powershell", "pwsh", "reg", "rundll32", "convert"})
REGISTRY_EVENTS = frozenset({"winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey",
                             "winreg.DeleteValue"})
SPI_GETDESKWALLPAPER = 0x0073
SPI_ALLOWED = frozenset({SPI_GETDESKWALLPAPER})

_state = {"installed": False, "spi": None}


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


def spi_address():
    """Address of `user32!SystemParametersInfoW`, resolved once."""
    if _state["spi"] is None:
        fn = ctypes.WinDLL("user32").SystemParametersInfoW
        _state["spi"] = ctypes.cast(fn, ctypes.c_void_p).value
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
    """True for a call at the SPI address whose action is outside the allowlist."""
    return pointer == spi_address() and spi_action(cargs) not in SPI_ALLOWED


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
    elif event == "ctypes.call_function":
        if spi_set(args[0], args[1]):
            _block(event, "SystemParametersInfoW action 0x%04X" % (spi_action(args[1]) or 0))


def install():
    """Register the hook once per process (audit hooks cannot be removed)."""
    if _state["installed"]:
        return
    spi_address()  # resolved before the hook exists: no call_function event of our own
    sys.addaudithook(_hook)
    _state["installed"] = True


def installed():
    return _state["installed"]
