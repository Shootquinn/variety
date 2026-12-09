"""Win32 accessor for the Windows backend (Phase 2 harness rule 11).

The one module under `variety/platform/windows/` that loads DLLs. Each accessor returns a
lazily created `ctypes.WinDLL(name, use_last_error=True)` with `argtypes`/`restype` set.
Backend modules call `_win32.shell32()`, `ole32()`, `user32()` and `shcore()` at call time, so
tests replace the accessor with a fake and the desktop guard's audit hook sees every real call.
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


class RECT(ctypes.Structure):
    """RECT (windef.h)."""

    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class MONITORINFO(ctypes.Structure):
    """MONITORINFO (WinUser.h): cbSize, rcMonitor, rcWork, dwFlags."""

    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT),
                ("dwFlags", wintypes.DWORD)]


# BOOL CALLBACK MonitorEnumProc(HMONITOR, HDC, LPRECT, LPARAM) (WinUser.h).
MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                     ctypes.POINTER(RECT), wintypes.LPARAM)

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


def _setup_user32(dll):
    # BOOL SystemParametersInfoW(UINT, UINT, PVOID, UINT) (WinUser.h). pvParam is a str for
    # SPI_SETDESKWALLPAPER and a c_wchar buffer for SPI_GETDESKWALLPAPER.
    f = dll.SystemParametersInfoW
    f.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    f.restype = wintypes.BOOL
    # DPI_AWARENESS_CONTEXT SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT) (WinUser.h);
    # the context is a pseudo-handle such as -4, carried as a pointer-sized signed integer.
    f = dll.SetThreadDpiAwarenessContext
    f.argtypes = [ctypes.c_ssize_t]
    f.restype = ctypes.c_ssize_t
    # BOOL EnumDisplayMonitors(HDC, LPCRECT, MONITORENUMPROC, LPARAM) (WinUser.h).
    f = dll.EnumDisplayMonitors
    f.argtypes = [wintypes.HDC, ctypes.POINTER(RECT), MONITORENUMPROC, wintypes.LPARAM]
    f.restype = wintypes.BOOL
    # BOOL GetMonitorInfoW(HMONITOR, LPMONITORINFO) (WinUser.h).
    f = dll.GetMonitorInfoW
    f.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    f.restype = wintypes.BOOL


def _setup_shcore(dll):
    # HRESULT GetDpiForMonitor(HMONITOR, MONITOR_DPI_TYPE, UINT*, UINT*) (ShellScalingApi.h).
    # restype c_long: the caller reads the HRESULT.
    f = dll.GetDpiForMonitor
    f.argtypes = [wintypes.HMONITOR, ctypes.c_int, ctypes.POINTER(wintypes.UINT),
                  ctypes.POINTER(wintypes.UINT)]
    f.restype = ctypes.c_long


def user32():
    return _load("user32", _setup_user32)


def shcore():
    return _load("shcore", _setup_shcore)
