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

r"""KF-01..KF-03: Windows `known_folders()`.

Interface under test (`variety/platform/windows/folders.py`):
- `folders.known_folders()` → dict with keys `config`, `cache`, `profiles`, `pictures`,
  `system_wallpapers`; never raises; each fallback taken logs one WARNING on a logger under
  `variety`.
- `folders._known_folder(guid)` → absolute path or None; `guid` is the brace string;
  constants `folders.FOLDERID_Pictures`, `FOLDERID_RoamingAppData`, `FOLDERID_LocalAppData`.
- Win32 through the accessor, read at call time: `_win32.shell32()` and
  `_win32.ole32()`. `SHGetKnownFolderPath(rfid, flags, token, out)` with `rfid` a GUID
  structure (fields `Data1`, `Data2`, `Data3`, `Data4`) passed by reference and `out` a
  `c_wchar_p` passed by reference; `CoTaskMemFree(out)` on a non-NULL buffer only.
- `WindowsPlatform().known_folders()` returns `folders.known_folders()`.

KF-01 and KF-02 replace `_win32.shell32` and `_win32.ole32` with fakes (monkeypatch); KF-03
reads the real folders on this host, read-only.
"""

import logging
import os

import pytest

FAKE_HRESULT_FAIL = 0x80070002  # HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND)
PICTURES = "{33E28130-4E1E-4676-835A-98395C3BC3BB}"
ROAMING = "{3EB685DB-65F9-4CF6-A03A-E3EF65729F3D}"
LOCAL = "{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}"
ENV_NAMES = ("APPDATA", "LOCALAPPDATA", "WINDIR", "SystemRoot")


def _folders():
    from variety.platform.windows import folders
    return folders


def _win32():
    from variety.platform.windows import _win32
    return _win32


def _target(ref):
    """The object behind a byref()/pointer() argument."""
    if hasattr(ref, "_obj"):
        return ref._obj
    if hasattr(ref, "contents"):
        return ref.contents
    return ref


def _guid_str(ref):
    g = _target(ref)
    d4 = bytes(g.Data4)
    return "{%08X-%04X-%04X-%s-%s}" % (g.Data1, g.Data2, g.Data3, d4[:2].hex().upper(),
                                       d4[2:].hex().upper())


class FakeShell32:
    """SHGetKnownFolderPath: guid → path (S_OK) or missing (FAKE_HRESULT_FAIL, out NULL)."""

    def __init__(self, paths):
        self.paths = dict(paths)
        self.calls = []

    def SHGetKnownFolderPath(self, rfid, flags, token, out):
        guid = _guid_str(rfid)
        self.calls.append(guid)
        if guid in self.paths:
            _target(out).value = self.paths[guid]
            return 0
        return FAKE_HRESULT_FAIL


class FakeOle32:
    def __init__(self):
        self.freed = []

    def CoTaskMemFree(self, ptr):
        self.freed.append(getattr(_target(ptr), "value", ptr))


@pytest.fixture
def fake_win32(monkeypatch, tmp_path):
    """Fakes installed; USERPROFILE/HOME → tmp home; the four env names cleared."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    w = _win32()
    state = {"shell32": FakeShell32({}), "ole32": FakeOle32(), "home": str(home)}
    monkeypatch.setattr(w, "shell32", lambda: state["shell32"])
    monkeypatch.setattr(w, "ole32", lambda: state["ole32"])
    return state


def _warnings(caplog):
    return [r for r in caplog.records
            if r.levelno == logging.WARNING and r.name.split(".")[0] == "variety"]


# ---------------------------------------------------------------- KF-01


def test_kf01_keys_and_values_mocked(fake_win32, monkeypatch):
    """KF-01: env roots plus the faked Pictures lookup → exactly the five values;
    the key set equals FakePlatform's FOLDER_KEYS; CoTaskMemFree called once, on the
    Pictures buffer."""
    from variety.platform.fake import FOLDER_KEYS

    monkeypatch.setenv("APPDATA", r"X:\Roaming")
    monkeypatch.setenv("LOCALAPPDATA", r"X:\Local")
    monkeypatch.setenv("WINDIR", r"X:\Windows")
    fake_win32["shell32"] = FakeShell32({PICTURES: r"X:\Pics"})
    got = _folders().known_folders()
    assert got == {
        "config": r"X:\Roaming\variety",
        "cache": r"X:\Local\variety",
        "profiles": r"X:\Roaming\variety-profiles",
        "pictures": r"X:\Pics",
        "system_wallpapers": r"X:\Windows\Web\Wallpaper",
    }
    assert set(got) == set(FOLDER_KEYS)
    assert fake_win32["ole32"].freed == [r"X:\Pics"], fake_win32["ole32"].freed


# ---------------------------------------------------------------- KF-02


class RaisingShell32:
    """SHGetKnownFolderPath raises OSError on every call."""

    def __init__(self):
        self.calls = []

    def SHGetKnownFolderPath(self, rfid, flags, token, out):
        self.calls.append(_guid_str(rfid))
        raise OSError(22, "fake SHGetKnownFolderPath failure")


def _home_values(home):
    return {
        "config": os.path.join(home, "AppData", "Roaming", "variety"),
        "cache": os.path.join(home, "AppData", "Local", "variety"),
        "profiles": os.path.join(home, "AppData", "Roaming", "variety-profiles"),
        "pictures": os.path.join(home, "Pictures"),
        "system_wallpapers": r"C:\Windows\Web\Wallpaper",
    }


@pytest.mark.parametrize("case", ["pictures_fail", "env_unset", "all_fail", "lookup_raises"])
def test_kf02_never_raises_mocked(case, fake_win32, monkeypatch, caplog):
    r"""KF-02: every fallback of `known_folders()`. [pictures_fail] Pictures HRESULT
    0x80070002 → `<home>\Pictures`, one WARNING; [env_unset] APPDATA, LOCALAPPDATA, WINDIR
    absent, SystemRoot `Z:\Win` → Roaming and Local from the known-folder lookups,
    `system_wallpapers` `Z:\Win\Web\Wallpaper`; [all_fail] no env names and every lookup
    failing → home- or C:\Windows-based values, WARNINGs naming Roaming, Local, Pictures and
    Windows; [lookup_raises] the lookup raises OSError → the [all_fail] values, no exception,
    each lookup WARNING naming the error. CoTaskMemFree never sees a NULL buffer."""
    home = fake_win32["home"]
    caplog.set_level(logging.DEBUG)
    if case == "pictures_fail":
        monkeypatch.setenv("APPDATA", r"X:\Roaming")
        monkeypatch.setenv("LOCALAPPDATA", r"X:\Local")
        monkeypatch.setenv("WINDIR", r"X:\Windows")
        got = _folders().known_folders()
        assert got["pictures"] == os.path.join(home, "Pictures"), got
        assert len(_warnings(caplog)) == 1, [r.getMessage() for r in _warnings(caplog)]
    elif case == "env_unset":
        monkeypatch.setenv("SystemRoot", r"Z:\Win")
        fake_win32["shell32"] = FakeShell32({ROAMING: r"Y:\RoamingKF", LOCAL: r"Y:\LocalKF",
                                             PICTURES: r"X:\Pics"})
        got = _folders().known_folders()
        assert got == {
            "config": r"Y:\RoamingKF\variety",
            "cache": r"Y:\LocalKF\variety",
            "profiles": r"Y:\RoamingKF\variety-profiles",
            "pictures": r"X:\Pics",
            "system_wallpapers": r"Z:\Win\Web\Wallpaper",
        }, got
    elif case == "all_fail":
        got = _folders().known_folders()
        assert got == _home_values(home), got
        assert fake_win32["shell32"].calls, "no SHGetKnownFolderPath call reached the fake"
        text = [r.getMessage() for r in _warnings(caplog)]
        missing = [w for w in ("Roaming", "Local", "Pictures", "Windows")
                   if not any(w in t for t in text)]
        assert not missing, (missing, text)
    else:
        fake_win32["shell32"] = RaisingShell32()
        got = _folders().known_folders()
        assert got == _home_values(home), got
        assert len(fake_win32["shell32"].calls) == 3, fake_win32["shell32"].calls
        text = [r.getMessage() for r in _warnings(caplog)]
        lookups = [t for t in text if "SHGetKnownFolderPath" in t]
        assert len(lookups) == 3 and all("fake SHGetKnownFolderPath failure" in t
                                         for t in lookups), text
    assert None not in fake_win32["ole32"].freed, fake_win32["ole32"].freed


# ---------------------------------------------------------------- KF-03


def test_kf03_real_lookup_on_this_host(capsys):
    """KF-03 (read-only): each GUID resolves to an absolute path (a wrong GUID fails
    here instead of falling back); `WindowsPlatform().known_folders()["pictures"]` equals
    the Pictures lookup (it may be OneDrive-redirected)."""
    from variety.platform.windows import WindowsPlatform

    f = _folders()
    assert (f.FOLDERID_Pictures, f.FOLDERID_RoamingAppData, f.FOLDERID_LocalAppData) == (
        PICTURES, ROAMING, LOCAL)
    got = {g: f._known_folder(g) for g in (PICTURES, ROAMING, LOCAL)}
    for guid, path in got.items():
        print("KF-03 %s %s" % (guid, path))
        assert path is not None and os.path.isabs(path), (guid, path)
    folders = WindowsPlatform().known_folders()
    print("KF-03 known_folders %r" % (folders,))
    assert folders["pictures"] == got[PICTURES]
