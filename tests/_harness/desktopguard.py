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

r"""Desktop guard: blocks registry, subprocess and Win32 desktop changes in test runs.

Three layers, each logging violation kind `live` and raising `LiveBlocked`:
- registry: module patches on `winreg.SetValueEx`, `SetValue`, `CreateKey`, `CreateKeyEx`,
  `DeleteValue`, `DeleteKey`, `DeleteKeyEx`;
- subprocess: `subprocess.Popen` replaced by a subclass whose `__init__` checks the first
  command-line token (and `executable=`) with `desktop_backstop.blocked_command` before
  `super().__init__`; `subprocess.run`, `call`, `check_output` reach it through the module
  attribute;
- audit (one `sys.addaudithook` hook; acts only while the guard is installed and not lifted;
  audit hooks cannot be removed, so it stays registered for the process):
  - `ctypes.call_function` at a blocked-address table row with a first argument
    outside the row's allowed set: `user32!SystemParametersInfoW` outside `{0x0073}`;
    loader independent (`windll` and `WinDLL` give the same pointer);
  - the registry events `winreg.CreateKey`, `winreg.SetValue`, `winreg.DeleteKey`,
    `winreg.DeleteValue`: a `winreg` name bound before the patch stops here;
  - the process events `os.system`, `os.startfile`, `os.startfile/2`, `os.spawn`, `os.exec`,
    logged as violation kind `process`.

The plugin installs the guard at configure, lifts it for an item marked `live_windows` in a
run given `--run-live` across setup, call and teardown (`desktop_allowed`), and uninstalls
it at unconfigure. A mocked test that monkeypatches `winreg` replaces the guard's patch for
its duration; monkeypatch puts the guard's patch back.
"""

import subprocess
import sys
import winreg

from tests._harness import violations as _v
from tests._harness.desktop_backstop import (PROCESS_EVENTS, REGISTRY_EVENTS, blocked_call,
                                             blocked_command, spi_action, spi_address,
                                             spi_set)

REGISTRY_NAMES = ("SetValueEx", "SetValue", "CreateKey", "CreateKeyEx", "DeleteValue",
                  "DeleteKey", "DeleteKeyEx")

_ORIG = {}
_state = {"armed": False, "hook": False}
lifted = False


def _block(detail):
    _v.raise_violation("live", _v.LiveBlocked, detail)


def _registry_blocker(name):
    def blocked(*args, **kwargs):
        _block("winreg.%s %r" % (name, args[1:2]))
    blocked.__name__ = name
    blocked.__qualname__ = "desktopguard.%s" % name
    return blocked


_BLOCKERS = {name: _registry_blocker(name) for name in REGISTRY_NAMES}


def _guarded_popen_class(base):
    class GuardedPopen(base):
        def __init__(self, args, *a, **kwargs):
            executable = kwargs.get("executable")
            if blocked_command(args) or (executable and blocked_command([executable])):
                _block("subprocess.Popen %r" % (args,))
            super().__init__(args, *a, **kwargs)

    GuardedPopen.__name__ = "Popen"
    GuardedPopen.__qualname__ = "Popen"
    GuardedPopen.__module__ = "subprocess"
    return GuardedPopen


def _audit(event, args):
    if not _state["armed"] or lifted:
        return
    if event == "ctypes.call_function":
        if spi_set(args[0], args[1]):
            _block("ctypes.call_function SystemParametersInfoW action 0x%04X"
                   % (spi_action(args[1]) or 0))
        else:
            label = blocked_call(args[0], args[1])
            if label is not None:
                _block("ctypes.call_function %s first argument %r"
                       % (label, spi_action(args[1])))
    elif event in REGISTRY_EVENTS:
        _block("%s %r" % (event, args[1:2]))
    elif event in PROCESS_EVENTS:
        _v.raise_violation("process", _v.LiveBlocked, "%s %r" % (event, args[:2]))


def _patch():
    for name, fn in _BLOCKERS.items():
        _ORIG[name] = getattr(winreg, name)
        setattr(winreg, name, fn)
    _ORIG["Popen"] = subprocess.Popen
    _ORIG["GuardedPopen"] = _guarded_popen_class(subprocess.Popen)
    subprocess.Popen = _ORIG["GuardedPopen"]


def _unpatch():
    for name in REGISTRY_NAMES:
        setattr(winreg, name, _ORIG.pop(name))
    subprocess.Popen = _ORIG.pop("Popen")
    _ORIG.pop("GuardedPopen")


def _patched():
    return ("Popen" in _ORIG
            and all(getattr(winreg, name) is fn for name, fn in _BLOCKERS.items())
            and subprocess.Popen is _ORIG["GuardedPopen"])


def install():
    """Patch registry and Popen; register the SPI audit hook once; arm it."""
    global lifted
    if _state["armed"]:
        return
    spi_address()  # resolved before the hook exists
    if not _state["hook"]:
        sys.addaudithook(_audit)
        _state["hook"] = True
    _patch()
    lifted = False
    _state["armed"] = True


def uninstall():
    """Remove the patches and disarm the hook (it stays registered, inert)."""
    global lifted
    if not _state["armed"]:
        return
    if not lifted:
        _unpatch()
    lifted = False
    _state["armed"] = False


def lift():
    """Patches off, `lifted = True` (a live item under --run-live)."""
    global lifted
    if _state["armed"] and not lifted:
        _unpatch()
        lifted = True


def restore():
    """Patches back on, `lifted = False`."""
    global lifted
    if _state["armed"] and lifted:
        _patch()
        lifted = False


def installed():
    """Armed, not lifted, every patch in place. False while lifted."""
    return _state["armed"] and not lifted and _state["hook"] and _patched()


def desktop_allowed(markers, flags):
    """True only for a `live_windows` item in a run given --run-live."""
    return "live_windows" in set(markers) and bool(flags.get("run_live"))
