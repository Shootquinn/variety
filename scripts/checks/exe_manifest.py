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

r"""Manifest reader: DPI awareness of an exe or DLL (Qt `qwindowscontext.cpp:424-447`).

Usage: exe_manifest.py <exe or dll>

`read_manifest(path)`: the text of the file's first RT_MANIFEST (type 24) resource, read with
`LoadLibraryExW(LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE)`,
`EnumResourceNamesW`, `FindResourceW`, `LoadResource`, `LockResource`, `SizeofResource`; None
when the file has none. A load that fails with Windows error 2 (file held just after creation
or exit) is retried once after `ERR2_WAIT_S` and the retry is printed.

`verdict(text)`: effective awareness = `dpiAwareness` when present (first known value of its
comma list: unaware, system, permonitor, permonitorv2), else `dpiAware` (`true` → System,
`true/pm` or `per monitor` → PerMonitor, `false` → Unaware), else `none`. Verdict `OK` for
`none` or `PerMonitorV2` (Qt can then set PMv2 itself), else `CONFLICT`.

`main(argv)`: prints `manifest: none` or `manifest: <bytes> bytes`, then `dpiAware: ...`,
`dpiAwareness: ...`, `effective: ...`, `verdict: ...`; exit 1 on CONFLICT, else 0.
"""

import ctypes
import re
import sys
import time
from ctypes import wintypes

RT_MANIFEST = 24
LOAD_LIBRARY_AS_DATAFILE = 0x00000002
LOAD_LIBRARY_AS_IMAGE_RESOURCE = 0x00000020
ERROR_FILE_NOT_FOUND = 2
ERR2_WAIT_S = 30.0

_AWARENESS = {"unaware": "Unaware", "system": "System", "permonitor": "PerMonitor",
              "permonitorv2": "PerMonitorV2"}
_DPI_AWARENESS = re.compile(r"<(?:\w+:)?dpiAwareness(?:\s[^>]*)?>(.*?)</(?:\w+:)?dpiAwareness>",
                            re.S | re.I)
_DPI_AWARE = re.compile(r"<(?:\w+:)?dpiAware(?:\s[^>]*)?>(.*?)</(?:\w+:)?dpiAware>", re.S | re.I)
_ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_void_p)


def _api():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    k32.LoadLibraryExW.restype = wintypes.HMODULE
    k32.FreeLibrary.argtypes = [wintypes.HMODULE]
    k32.EnumResourceNamesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, _ENUMPROC,
                                       ctypes.c_void_p]
    k32.EnumResourceNamesW.restype = wintypes.BOOL
    k32.FindResourceW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
    k32.FindResourceW.restype = ctypes.c_void_p
    k32.LoadResource.argtypes = [wintypes.HMODULE, ctypes.c_void_p]
    k32.LoadResource.restype = ctypes.c_void_p
    k32.LockResource.argtypes = [ctypes.c_void_p]
    k32.LockResource.restype = ctypes.c_void_p
    k32.SizeofResource.argtypes = [wintypes.HMODULE, ctypes.c_void_p]
    k32.SizeofResource.restype = wintypes.DWORD
    return k32


def _load(k32, path):
    flags = LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE
    h = k32.LoadLibraryExW(str(path), None, flags)
    if not h and ctypes.get_last_error() == ERROR_FILE_NOT_FOUND:
        print("load: Windows error 2 on %s; retry once after %.0f s" % (path, ERR2_WAIT_S))
        time.sleep(ERR2_WAIT_S)
        h = k32.LoadLibraryExW(str(path), None, flags)
    if not h:
        raise OSError(ctypes.get_last_error(), "LoadLibraryExW failed", str(path))
    return h


def read_manifest(path):
    """The first RT_MANIFEST text of `path`, or None."""
    k32 = _api()
    h = _load(k32, path)
    try:
        names = []

        def collect(_module, _type, name, _param):
            names.append(name)
            return False  # stop at the first one

        k32.EnumResourceNamesW(h, ctypes.c_void_p(RT_MANIFEST), _ENUMPROC(collect), None)
        if not names:
            return None
        res = k32.FindResourceW(h, ctypes.c_void_p(names[0]), ctypes.c_void_p(RT_MANIFEST))
        if not res:
            return None
        size = k32.SizeofResource(h, res)
        ptr = k32.LockResource(k32.LoadResource(h, res))
        if not ptr or not size:
            return None
        data = ctypes.string_at(ptr, size)
    finally:
        k32.FreeLibrary(h)
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    return data.decode("utf-8", errors="replace")


def verdict(text):
    aware = awareness = None
    effective = "none"
    if text:
        m = _DPI_AWARENESS.search(text)
        if m:
            awareness = m.group(1).strip()
            for item in awareness.split(","):
                value = _AWARENESS.get(item.strip().lower())
                if value:
                    effective = value
                    break
        m = _DPI_AWARE.search(text)
        if m:
            aware = m.group(1).strip()
            if effective == "none":
                low = aware.lower()
                if low == "true":
                    effective = "System"
                elif low in ("true/pm", "per monitor"):
                    effective = "PerMonitor"
                elif low == "false":
                    effective = "Unaware"
    return {"dpiAware": aware, "dpiAwareness": awareness, "effective": effective,
            "verdict": "OK" if effective in ("none", "PerMonitorV2") else "CONFLICT"}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 1:
        print("usage: exe_manifest.py <exe>")
        return 2
    text = read_manifest(argv[0])
    print("manifest: none" if text is None else "manifest: %d bytes" % len(text.encode("utf-8")))
    v = verdict(text)
    print("dpiAware: %s" % (v["dpiAware"] if v["dpiAware"] is not None else "absent"))
    print("dpiAwareness: %s" % (v["dpiAwareness"] if v["dpiAwareness"] is not None else "absent"))
    print("effective: %s" % v["effective"])
    print("verdict: %s" % v["verdict"])
    return 1 if v["verdict"] == "CONFLICT" else 0


if __name__ == "__main__":
    sys.exit(main())
