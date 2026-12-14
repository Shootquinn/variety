r"""Windows `tool_path` and `subprocess_kwargs` (TP-6.1a, `[6.1a]`; DR-13, D-14b-1, CV-1).

`tool_path(name)`:
- a `name` whose basename, case-insensitive, without `.exe`, is `convert` → None with no
  lookup: on Windows `convert` reaches `%WINDIR%\System32\convert.exe`, the FAT-to-NTFS
  converter (ER-4 §0 correction 3; probe 6a).
- `magick`: (1) `shutil.which("magick")`, skipping a hit in `%WINDIR%\System32`; (2) the
  bundled file, frozen `<dirname(sys.executable)>\imagemagick\magick.exe` or from source
  `<clone>\vendor\imagemagick\magick.exe`, when it exists; (3) None.
- other names: `shutil.which(name)` or None.
An `OSError` or `ValueError` from a lookup gives one WARNING and None. Never raises.

`subprocess_kwargs()` → a new `{"creationflags": subprocess.CREATE_NO_WINDOW}` per call
(0x08000000, probe 6b): no console window for a child of the windowed app.

`shutil`, `sys`, `subprocess` and `os.path.isfile` are read through their modules at call
time (rule 11), so tests replace them by attribute.
"""

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import variety

logger = logging.getLogger("variety.platform.windows.tools")

DEFAULT_WINDIR = "C:\\Windows"


def _is_convert(name):
    base = os.path.basename(name).lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base == "convert"


def _norm(path):
    return os.path.normcase(os.path.normpath(path))


def _system32():
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or DEFAULT_WINDIR
    return _norm(os.path.join(windir, "System32"))


def _bundled_magick():
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "imagemagick", "magick.exe")
    return str(Path(variety.__file__).resolve().parents[1] / "vendor" / "imagemagick"
               / "magick.exe")


def _magick():
    hit = shutil.which("magick")
    if hit and _norm(os.path.dirname(hit)) != _system32():
        return hit
    bundled = _bundled_magick()
    if os.path.isfile(bundled):
        return bundled
    return None


def tool_path(name):
    """Path of tool `name`, or None. Never raises: a failed lookup returns None."""
    if _is_convert(name):
        return None
    try:
        if name.lower() in ("magick", "magick.exe"):
            return _magick()
        return shutil.which(name)
    except (OSError, ValueError) as e:
        logger.warning("tool_path(%r): lookup failed: %s", name, e)
        return None


def subprocess_kwargs():
    """`{"creationflags": CREATE_NO_WINDOW}`, a new dict per call. Never raises."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW}
