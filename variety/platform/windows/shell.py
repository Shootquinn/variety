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

r"""Shell actions on Windows. `os`, `subprocess` and `_win32` are used by attribute, so tests
replace them.

- `open_path(path)`: `os.startfile(os.path.normpath(path))`. Raises OSError.
- `open_url(url)`: `http` / `https` → `os.startfile(url)`; any other scheme → ValueError before
  any call. Raises OSError, ValueError.
- `edit_file(path)`: `notepad.exe <normpath>` through `subprocess.Popen`, then `wait()`. `.conf`
  has no association on this host (5i), and `os.startfile` returns no process to wait on.
  Never raises: OSError is logged at ERROR.
- `trash(path)`: `SHFileOperationW` FO_DELETE with FOF_ALLOWUNDO | FOF_NOCONFIRMATION |
  FOF_SILENT | FOF_NOERRORUI (Wine `shellapi.h` 183-198, secondary). FOF_NOERRORUI: `trash`
  runs on a worker thread with no window, where a modal error dialog would block it.
  True only for rc 0 with `fAnyOperationsAborted` 0. Never raises.
"""

import ctypes
import logging
import os
import subprocess
import urllib.parse

from variety.platform.windows import _win32

logger = logging.getLogger("variety")

FO_DELETE = 0x0003
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400
TRASH_FLAGS = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI  # 0x0454
URL_SCHEMES = ("http", "https")


def open_path(path):
    os.startfile(os.path.normpath(path))


def open_url(url):
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme not in URL_SCHEMES:
        raise ValueError("open_url: scheme %r not allowed (http, https only)" % scheme)
    os.startfile(url)


def edit_file(path):
    try:
        proc = subprocess.Popen(["notepad.exe", os.path.normpath(path)])
    except OSError:
        logger.exception("edit_file: cannot start notepad.exe for %s", path)
        return
    proc.wait()


def trash(path):
    try:
        p = os.path.normpath(path)
        if not os.path.isabs(p) or not os.path.exists(p):
            return False
        buf = ctypes.create_unicode_buffer(p + "\0")  # the buffer adds the second NUL
        op = _win32.SHFILEOPSTRUCTW()
        op.hwnd = None
        op.wFunc = FO_DELETE
        op.pFrom = ctypes.cast(buf, ctypes.c_void_p)
        op.pTo = None
        op.fFlags = TRASH_FLAGS
        rc = _win32.shell32().SHFileOperationW(ctypes.byref(op))
        if rc != 0 or op.fAnyOperationsAborted:
            logger.warning("trash: SHFileOperationW rc %r, aborted %r for %s",
                           rc, op.fAnyOperationsAborted, p)
            return False
        return True
    except Exception:
        logger.exception("trash: failed for %s", path)
        return False
