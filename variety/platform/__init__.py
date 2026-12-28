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

"""Platform package: the interface, records and the backend selector.

`get_platform()` selects once and caches: `VARIETY_PLATFORM=fake` →
FakePlatform; `=windows` → WindowsPlatform; unset on win32 → WindowsPlatform;
unset elsewhere → PlatformUnsupported (Windows only); any other value → ValueError.
`reset_platform()` clears the cache and never selects. Backends are imported
on selection only. Toolkit- and platform-free.
"""

import os
import sys
import tempfile
import threading

from variety.platform.base import (Capabilities, DisplayGeometry, HookResult, NoInstance,
                                   Platform, PlatformUnsupported, profile_key)

__all__ = ["Platform", "DisplayGeometry", "Capabilities", "HookResult", "NoInstance",
           "PlatformUnsupported", "get_platform", "reset_platform", "profile_key"]

_lock = threading.Lock()
_platform = None


def _select():
    value = os.environ.get("VARIETY_PLATFORM", "")
    if value == "fake":
        from variety.platform.fake import FakePlatform
        return FakePlatform(os.path.join(tempfile.gettempdir(), "variety-fake-platform"))
    if value == "windows" or (value == "" and sys.platform == "win32"):
        from variety.platform.windows import WindowsPlatform
        return WindowsPlatform()
    if value == "":
        raise PlatformUnsupported(
            "no Platform backend for sys.platform %r: Variety for Windows supports Windows only;"
            " set VARIETY_PLATFORM=fake for tests" % sys.platform)
    raise ValueError("VARIETY_PLATFORM=%r: expected 'fake' or 'windows'" % value)


def get_platform():
    """The process-wide Platform backend, selected on first call."""
    global _platform
    with _lock:
        if _platform is None:
            _platform = _select()
        return _platform


def reset_platform():
    """Clear the cached backend; the next `get_platform()` selects again."""
    global _platform
    with _lock:
        _platform = None
