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

r"""Host-roots layer (GS-10).

One audit hook that blocks a write under the host's Variety roots: `<LOCALAPPDATA>\variety`,
`<APPDATA>\variety`, `<APPDATA>\variety-profiles`, computed from the environment at
`install()`, matched by `os.path.normcase` with a separator boundary (so
`<LOCALAPPDATA>\variety-test`, the desktop-state wrapper's snapshot folder, is outside). Events:
`open` with write intent (mode holding `w`, `a`, `x` or `+`, or flags with `O_WRONLY`,
`O_RDWR`, `O_CREAT`), `os.mkdir`, `os.rename` / `os.replace` (either path), `os.remove`,
`os.rmdir`. A hit logs violation kind `live` and raises `LiveBlocked` before the call runs. Never
lifted: the plugin installs it at configure, `tests/_harness/child.py` in every child after the
network layers. Common cause: a CORE row reaching a real backend body with a
durable file side effect.
"""

import os
import sys

from tests._harness import violations as _v

ROOT_NAMES = (("LOCALAPPDATA", "variety"), ("APPDATA", "variety"),
              ("APPDATA", "variety-profiles"))
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT
_state = {"hook": False, "roots": ()}


def roots_from_env(environ=None):
    """The normcased absolute roots from LOCALAPPDATA / APPDATA (unset ones skipped)."""
    environ = os.environ if environ is None else environ
    roots = []
    for var, name in ROOT_NAMES:
        base = environ.get(var)
        if base:
            roots.append(os.path.normcase(os.path.abspath(os.path.join(base, name))))
    return tuple(roots)


def under_roots(path, roots=None):
    """True when `path` (str, bytes or PathLike) is a root or lies below one."""
    roots = _state["roots"] if roots is None else roots
    try:
        p = os.fsdecode(os.fspath(path))
    except TypeError:
        return False  # a file descriptor
    target = os.path.normcase(os.path.abspath(p))
    return any(target == r or target.startswith(r + os.sep) for r in roots)


def _write_intent(mode, flags):
    if isinstance(mode, str) and any(c in mode for c in "wax+"):
        return True
    return isinstance(flags, int) and bool(flags & WRITE_FLAGS)


def _hook(event, args):
    if event == "open":
        if len(args) >= 3 and _write_intent(args[1], args[2]) and under_roots(args[0]):
            _block(event, args[0])
    elif event in ("os.mkdir", "os.remove", "os.rmdir"):
        if under_roots(args[0]):
            _block(event, args[0])
    elif event in ("os.rename", "os.replace"):
        for p in args[:2]:
            if under_roots(p):
                _block(event, p)


def _block(event, path):
    _v.raise_violation("live", _v.LiveBlocked, "host roots: %s %r" % (event, path))


def install():
    """Compute the roots from the environment and register the hook once."""
    _state["roots"] = roots_from_env()
    if not _state["hook"]:
        sys.addaudithook(_hook)
        _state["hook"] = True


def installed():
    return _state["hook"] and bool(_state["roots"])
