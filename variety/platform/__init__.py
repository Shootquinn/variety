"""Platform package (TP-2.3; DR-3): the interface, records and the backend selector.

`get_platform()` selects once and caches: `VARIETY_PLATFORM=fake` →
FakePlatform; `=windows` → WindowsPlatform; unset on win32 → WindowsPlatform;
unset elsewhere → PlatformUnsupported (NR-1); any other value → ValueError.
`reset_platform()` clears the cache and never selects. Backends are imported
on selection only (PS-06). Toolkit- and platform-free (PS-08).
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
            "no Platform backend for sys.platform %r: Variety for Windows supports Windows only"
            " (NR-1); set VARIETY_PLATFORM=fake for tests" % sys.platform)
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
