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

r"""OP-01, ED-01, TB-01, TB-02: Windows shell actions.

Interface (`variety/platform/windows/shell.py`; patched by attribute):
- `open_path(path)`: `os.startfile(os.path.normpath(path))`; `open_url(url)`: scheme `http` or
  `https` → `os.startfile(url)`, any other → ValueError before any call.
- `edit_file(path)`: `shell.subprocess.Popen(["notepad.exe", os.path.normpath(path)])`, then
  `.wait()`; OSError → ERROR logged, return. `os.startfile` never called.
- `trash(path)`: `_win32.shell32().SHFileOperationW(byref(op))` with `op` a
  `_win32.SHFILEOPSTRUCTW`; `pFrom` a `create_unicode_buffer(p + "\0")`; True only for rc 0
  and `fAnyOperationsAborted` 0. Relative or absent path → False, no call.
- `WindowsPlatform` members delegate to the module.

The fake `shell32` reads the struct from memory by the TB-02 offsets, so TB-01 does not depend
on the field types the implementation picks.
"""

import ctypes
import logging
import os

import pytest

FO_DELETE = 0x0003
FLAGS = 0x0454  # FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
OFFSETS = {"hwnd": 0, "wFunc": 8, "pFrom": 16, "pTo": 24, "fFlags": 32,
           "fAnyOperationsAborted": 36, "hNameMappings": 40, "lpszProgressTitle": 48}


def _platform():
    from variety.platform.windows import WindowsPlatform

    return WindowsPlatform()


def _shell():
    import importlib

    return importlib.import_module("variety.platform.windows.shell")


@pytest.fixture
def startfile(monkeypatch):
    calls = []
    monkeypatch.setattr(os, "startfile", lambda *a, **k: calls.append(a), raising=False)
    return calls


# ---------------------------------------------------------------- OP-01


@pytest.mark.parametrize("case", ["path", "http", "https", "scheme"])
def test_op01_open(case, startfile):
    """OP-01: [path] `C:/a/b.jpg` → `startfile("C:\\a\\b.jpg")`; [http], [https] →
    `startfile(url)`; [scheme] `file:///C:/x` and `javascript:x` → ValueError, no call."""
    _shell()
    p = _platform()
    if case == "path":
        p.open_path("C:/a/b.jpg")
        assert startfile == [("C:\\a\\b.jpg",)], startfile
    elif case in ("http", "https"):
        url = case + "://example.invalid/x"
        p.open_url(url)
        assert startfile == [(url,)], startfile
    else:
        for url in ("file:///C:/x", "javascript:x"):
            with pytest.raises(ValueError):
                p.open_url(url)
        assert startfile == [], startfile


# ---------------------------------------------------------------- ED-01


class _Proc:
    def __init__(self, log):
        self.log = log

    def wait(self, *a, **k):
        self.log.append("wait")
        return 0


@pytest.mark.parametrize("case", ["wait", "oserror"])
def test_ed01_edit_file(case, monkeypatch, startfile, caplog):
    """ED-01 (Notepad edit waits for the editor; CM-08): [wait] `Popen(["notepad.exe", "C:\\c\\variety.conf"])`,
    then `wait()` once, return after it; `os.startfile` never; [oserror] Popen raises
    FileNotFoundError → ERROR logged, no raise."""
    import types

    shell = _shell()
    log = []

    def popen(argv, *a, **k):
        log.append(("Popen", list(argv)))
        if case == "oserror":
            raise FileNotFoundError(2, "no notepad")
        return _Proc(log)

    monkeypatch.setattr(shell, "subprocess", types.SimpleNamespace(Popen=popen))
    with caplog.at_level(logging.ERROR):
        result = _platform().edit_file("C:/c/variety.conf")
    log.append("returned")
    assert result is None
    assert startfile == [], startfile
    if case == "wait":
        assert log == [("Popen", ["notepad.exe", "C:\\c\\variety.conf"]), "wait", "returned"], log
    else:
        assert log == [("Popen", ["notepad.exe", "C:\\c\\variety.conf"]), "returned"], log
        assert any(r.levelno == logging.ERROR for r in caplog.records), caplog.text


# ---------------------------------------------------------------- TB-01


def _read(addr, offset, ctype):
    return ctype.from_address(addr + offset).value


class FakeShell32:
    def __init__(self, rc=0, aborted=0):
        self.rc, self.aborted, self.ops = rc, aborted, []

    def SHFileOperationW(self, ref):
        obj = getattr(ref, "_obj", None)
        if obj is None:
            obj = ref.contents if hasattr(ref, "contents") else ref
        addr = ctypes.addressof(obj)
        p_from = _read(addr, OFFSETS["pFrom"], ctypes.c_void_p)
        self.ops.append({"wFunc": _read(addr, OFFSETS["wFunc"], ctypes.c_uint),
                         "fFlags": _read(addr, OFFSETS["fFlags"], ctypes.c_ushort),
                         "pFrom": p_from, "pTo": _read(addr, OFFSETS["pTo"], ctypes.c_void_p),
                         "obj": obj})
        ctypes.c_int.from_address(addr + OFFSETS["fAnyOperationsAborted"]).value = self.aborted
        return self.rc


@pytest.mark.parametrize("case", ["args", "rc", "aborted", "relative", "missing"])
def test_tb01_trash(case, tmp_path, monkeypatch):
    """TB-01 (Wine `shellapi.h` 183-198, secondary): [args] wFunc 3, fFlags 0x0454,
    pFrom = path + `\\0\\0`, pTo NULL → True; [rc] rc 2 → False; [aborted] rc 0 with
    fAnyOperationsAborted 1 → False; [relative] `x.txt` → False, no call; [missing] absolute,
    absent → False, no call. Never raises."""
    from variety.platform.windows import _win32

    _shell()
    target = tmp_path / "variety-test-trash-x.txt"
    target.write_text("x", encoding="utf-8")
    fake = FakeShell32(rc=2 if case == "rc" else 0, aborted=1 if case == "aborted" else 0)
    seen = []
    real = fake.SHFileOperationW

    def op(ref):
        rc = real(ref)
        addr = ctypes.addressof(fake.ops[-1]["obj"])
        p_from = _read(addr, OFFSETS["pFrom"], ctypes.c_void_p)
        seen.append(ctypes.wstring_at(p_from, len(str(target)) + 2) if p_from else None)
        return rc

    fake.SHFileOperationW = op
    monkeypatch.setattr(_win32, "shell32", lambda: fake)
    path = {"relative": "x.txt", "missing": str(tmp_path / "absent.txt")}.get(case, str(target))
    result = _platform().trash(path)
    if case in ("relative", "missing"):
        assert (result, fake.ops) == (False, []), (result, fake.ops)
        return
    assert len(fake.ops) == 1, fake.ops
    if case == "args":
        o = fake.ops[0]
        assert (o["wFunc"], o["fFlags"], o["pTo"]) == (FO_DELETE, FLAGS, None), o
        assert seen == [str(target) + "\0\0"], seen
        assert result is True
    else:
        assert result is False, result


# ---------------------------------------------------------------- TB-02


def test_tb02_struct_layout():
    """TB-02 (Wine `shellapi.h` 207, 227-236, 42-44, secondary): sizeof 56 and the
    field offsets on 64-bit."""
    from variety.platform.windows import _win32

    s = _win32.SHFILEOPSTRUCTW
    assert ctypes.sizeof(s) == 56
    assert {name: getattr(s, name).offset for name in OFFSETS} == OFFSETS
