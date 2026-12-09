"""Win32 accessor for the Windows backend (Phase 2 harness rule 11).

The one module under `variety/platform/windows/` that loads DLLs. Each accessor returns a
lazily created `ctypes.WinDLL(name, use_last_error=True)` with `argtypes`/`restype` set.
Backend modules call `_win32.shell32()` and `_win32.ole32()` at call time, so tests replace
the accessor with a fake and the desktop guard's audit hook sees every real call.
"""

import ctypes
from ctypes import wintypes


class GUID(ctypes.Structure):
    """GUID (guiddef.h): Data1 DWORD, Data2 WORD, Data3 WORD, Data4 BYTE[8]."""

    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def guid(text):
    """A GUID structure from its brace string `{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}`."""
    parts = text.strip("{}").split("-")
    g = GUID()
    g.Data1 = int(parts[0], 16)
    g.Data2 = int(parts[1], 16)
    g.Data3 = int(parts[2], 16)
    for i, b in enumerate(bytes.fromhex(parts[3] + parts[4])):
        g.Data4[i] = b
    return g


_dlls = {}


def _load(name, setup):
    dll = _dlls.get(name)
    if dll is None:
        dll = ctypes.WinDLL(name, use_last_error=True)
        setup(dll)
        _dlls[name] = dll
    return dll


def _setup_shell32(dll):
    # HRESULT SHGetKnownFolderPath(REFKNOWNFOLDERID, DWORD, HANDLE, PWSTR*) (shlobj_core.h).
    # restype c_long: the caller reads the HRESULT; ctypes.HRESULT would raise instead.
    f = dll.SHGetKnownFolderPath
    f.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE,
                  ctypes.POINTER(ctypes.c_wchar_p)]
    f.restype = ctypes.c_long


def _setup_ole32(dll):
    # void CoTaskMemFree(LPVOID) (combaseapi.h).
    f = dll.CoTaskMemFree
    f.argtypes = [ctypes.c_void_p]
    f.restype = None


def shell32():
    return _load("shell32", _setup_shell32)


def ole32():
    return _load("ole32", _setup_ole32)
