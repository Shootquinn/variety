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

r"""IR-01: IRREV trash on this host. `live_windows` and
`live_irreversible`: runs only with --run-live --run-irreversible, as a one-off run by node id.
The test prints the uuid of the trashed file.

The file is created in the test's `tmp_path` with the name `variety-test-trash-<uuid4>.txt`,
moved to the Recycle Bin through `WindowsPlatform().trash`, and the Recycle Bin is read through
Shell.Application NameSpace 10 (read only) in a `powershell.exe` child. The item stays in the
Recycle Bin (irreversible by design; the host capture lists `variety-test-trash-*` items).
"""

import ctypes
import subprocess
import time
import uuid

import pytest

pytestmark = [pytest.mark.live_windows, pytest.mark.live_irreversible]

RECYCLE_LIST = ("$rb = (New-Object -ComObject Shell.Application).NameSpace(10); "
                "$rb.Items() | ? { $_.Name -like 'variety-test-trash-*' } | % { $_.Name }")


def _recycle_names():
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", RECYCLE_LIST],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def _matches(names, name):
    """Items equal to the file name or its stem (`FolderItem.Name` is the display
    name, which drops `.txt` when Explorer HideFileExt is 1; the uuid keeps the match unique)."""
    return sum(1 for n in names if n in (name, name[:-4]))


class _Recorder:
    """Pass-through `shell32`: calls the real SHFileOperationW and records its return and the
    struct's fAnyOperationsAborted (offset 36, TB-02) for the IRREV record."""

    def __init__(self, real):
        self._real, self.calls = real, []

    def SHFileOperationW(self, ref):
        rc = self._real.SHFileOperationW(ref)
        obj = getattr(ref, "_obj", ref)
        aborted = ctypes.c_int.from_address(ctypes.addressof(obj) + 36).value
        self.calls.append((rc, aborted))
        return rc

    def __getattr__(self, name):
        return getattr(self._real, name)


def test_trash_moves_file_to_recycle_bin(desktop_state, tmp_path, monkeypatch):
    """IR-01: `variety-test-trash-<uuid4>.txt` in `tmp_path`; `trash(path)` → True; the file
    is absent; the Recycle Bin lists exactly one item with that name or stem within 10 s
    (polled every 0.5 s). Prints the file name, SHFileOperationW return and
    fAnyOperationsAborted, and the `variety-test-trash-*` count before and after."""
    from variety.platform.windows import WindowsPlatform, _win32

    name = "variety-test-trash-%s.txt" % uuid.uuid4()
    target = tmp_path / name
    target.write_text("IR-01", encoding="utf-8")
    print("IR-01 uuid file: %s" % name, flush=True)
    before = _recycle_names()
    assert _matches(before, name) == 0
    recorder = _Recorder(_win32.shell32())
    monkeypatch.setattr(_win32, "shell32", lambda: recorder)
    result = WindowsPlatform().trash(str(target))
    print("IR-01 trash returned %r; SHFileOperationW (rc, fAnyOperationsAborted) %r"
          % (result, recorder.calls), flush=True)
    assert result is True
    assert not target.exists()
    deadline = time.monotonic() + 10
    after = _recycle_names()
    while _matches(after, name) != 1 and time.monotonic() < deadline:
        time.sleep(0.5)
        after = _recycle_names()
    print("IR-01 recycle items before %d after %d" % (len(before), len(after)), flush=True)
    assert _matches(after, name) == 1, after
