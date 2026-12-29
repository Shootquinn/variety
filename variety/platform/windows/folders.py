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

r"""Windows `known_folders()`.

Roots, first source that answers wins:
- Roaming: %APPDATA%, else SHGetKnownFolderPath(FOLDERID_RoamingAppData), else ~\AppData\Roaming
- Local: %LOCALAPPDATA%, else FOLDERID_LocalAppData, else ~\AppData\Local
- Pictures: FOLDERID_Pictures, else ~\Pictures
- Windows: %WINDIR%, else %SystemRoot%, else C:\Windows
Each fallback taken logs a WARNING naming the source that failed. `known_folders()` never
raises: `Options.set_defaults` reads `pictures` on every options load.

FOLDERID values: Microsoft Learn "KNOWNFOLDERID" (KnownFolders.h); each returns HRESULT 0
and the expected path on Windows 11.
"""

import ctypes
import logging
import os

from variety.platform.windows import _win32

logger = logging.getLogger("variety.platform.windows.folders")

FOLDERID_Pictures = "{33E28130-4E1E-4676-835A-98395C3BC3BB}"
FOLDERID_RoamingAppData = "{3EB685DB-65F9-4CF6-A03A-E3EF65729F3D}"
FOLDERID_LocalAppData = "{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}"

_NAMES = {
    FOLDERID_Pictures: "FOLDERID_Pictures",
    FOLDERID_RoamingAppData: "FOLDERID_RoamingAppData",
    FOLDERID_LocalAppData: "FOLDERID_LocalAppData",
}

KF_FLAG_DEFAULT = 0
DEFAULT_WINDIR = "C:\\Windows"


def _lookup(guid):
    """(path, None) on success, (None, reason) on failure. Never raises."""
    out = ctypes.c_wchar_p()
    name = _NAMES.get(guid, guid)
    try:
        hr = _win32.shell32().SHGetKnownFolderPath(
            ctypes.byref(_win32.guid(guid)), KF_FLAG_DEFAULT, None, ctypes.byref(out))
    except Exception as e:  # OSError from the loader or the call; anything else alike
        return None, "SHGetKnownFolderPath(%s) raised %s: %s" % (name, type(e).__name__, e)
    path = out.value
    if path is not None:
        try:
            _win32.ole32().CoTaskMemFree(out)
        except Exception as e:
            logger.warning("known_folders: CoTaskMemFree after %s raised %s: %s",
                           name, type(e).__name__, e)
    if hr != 0:
        return None, "SHGetKnownFolderPath(%s) HRESULT 0x%08X" % (name, hr & 0xFFFFFFFF)
    if not path:
        return None, "SHGetKnownFolderPath(%s) returned an empty path" % name
    return path, None


def _known_folder(guid):
    """The folder for `guid` (brace string), or None."""
    return _lookup(guid)[0]


def _env(name):
    value = os.environ.get(name)
    return value or None


def _resolve(label, sources):
    """First source that answers; one WARNING per source that failed before it."""
    for i, (describe, get) in enumerate(sources):
        value, reason = get()
        if value:
            return value
        nxt = sources[i + 1][0] if i + 1 < len(sources) else None
        logger.warning("known_folders: %s: %s; using %s", label, reason or describe + " failed", nxt)
    raise AssertionError("the last source of %s always answers" % label)


def _env_source(name):
    return ("%" + name + "%", lambda: (_env(name), "%" + name + "% unset"))


def _kf_source(guid):
    return (_NAMES[guid], lambda: _lookup(guid))


def _home_source(*parts):
    def get():
        return os.path.join(os.path.expanduser("~"), *parts), None
    return ("~\\" + "\\".join(parts), get)


def known_folders():
    roaming = _resolve("Roaming", [_env_source("APPDATA"), _kf_source(FOLDERID_RoamingAppData),
                                   _home_source("AppData", "Roaming")])
    local = _resolve("Local", [_env_source("LOCALAPPDATA"), _kf_source(FOLDERID_LocalAppData),
                               _home_source("AppData", "Local")])
    pictures = _resolve("Pictures", [_kf_source(FOLDERID_Pictures), _home_source("Pictures")])
    windows = _resolve("Windows", [_env_source("WINDIR"), _env_source("SystemRoot"),
                                   (DEFAULT_WINDIR, lambda: (DEFAULT_WINDIR, None))])
    return {
        "config": os.path.join(roaming, "variety"),
        "cache": os.path.join(local, "variety"),
        "profiles": os.path.join(roaming, "variety-profiles"),
        "pictures": pictures,
        "system_wallpapers": os.path.join(windows, "Web", "Wallpaper"),
    }
