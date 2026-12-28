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

r"""AS-01..AS-04, ER-02: Windows autostart.

Interface (`variety/platform/windows/autostart.py`; module calls by attribute, so a fake can
replace them):
- `autostart.winreg`: the module's `winreg`; every call is `winreg.<name>`. The Run key
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`RUN_KEY`) is opened with
  `winreg.OpenKey` / `OpenKeyEx` / `CreateKey` / `CreateKeyEx` on `winreg.HKEY_CURRENT_USER`;
  `QueryValueEx(key, name)` reads, `SetValueEx(key, name, 0, winreg.REG_SZ, data)` writes,
  `DeleteValue(key, name)` removes.
- `autostart._isfile(path)`: the `pythonw.exe` presence check (module function).
- `autostart.RunValueTooLong(ValueError)`: data over 260 characters, message naming the length.
- `WindowsPlatform.get_autostart(profile)` / `set_autostart(enabled, profile)` delegate to the
  module. The default profile is `self.known_folders()["config"]`.
- Value name `Variety` for the default profile, else `Variety-<pid>` with `<pid>` the last
  `-` field of `instance.names(profile)[0]`.
"""

import ast
import logging
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[3]
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
DEFAULT = "C:\\cfg\\variety\\"
SID = "S-1-5-21-1-2-3-1001"


class _Key:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def Close(self):
        pass


class FakeWinreg:
    """`winreg` stand-in: one Run key held in `values`; every call recorded."""
    HKEY_CURRENT_USER = 0x80000001
    KEY_READ = 0x20019
    KEY_WRITE = 0x20006
    KEY_SET_VALUE = 0x0002
    KEY_QUERY_VALUE = 0x0001
    KEY_ALL_ACCESS = 0xF003F
    REG_SZ = 1

    def __init__(self, values=None, query_error=None):
        self.values = dict(values or {})
        self.query_error = query_error
        self.calls = []

    def _open(self, name):
        def open_key(root, path, *args, **kwargs):
            self.calls.append((name, path))
            assert root == self.HKEY_CURRENT_USER and path == RUN_KEY, (root, path)
            return _Key(path)
        return open_key

    def __getattr__(self, name):
        if name in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx"):
            return self._open(name)
        raise AttributeError(name)

    def QueryValueEx(self, key, name):
        self.calls.append(("QueryValueEx", name))
        if self.query_error is not None:
            raise self.query_error
        if name not in self.values:
            raise FileNotFoundError(2, "absent", name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, data):
        self.calls.append(("SetValueEx", name, reserved, kind, data))
        self.values[name] = data

    def DeleteValue(self, key, name):
        self.calls.append(("DeleteValue", name))
        del self.values[name]

    def writes(self):
        return [c for c in self.calls if c[0] in ("SetValueEx", "DeleteValue")]


@pytest.fixture
def rig(monkeypatch):
    """(platform, fake_winreg, set_exe): WindowsPlatform with `known_folders()["config"]` =
    DEFAULT, `autostart.winreg` a FakeWinreg, the SID fixed. `set_exe(exe, pythonw=bool,
    frozen=bool)` sets `sys.executable`, `sys.frozen` and the `_isfile` answer."""
    from variety.platform.windows import WindowsPlatform, instance

    autostart = _autostart()
    fake = FakeWinreg()
    monkeypatch.setattr(autostart, "winreg", fake)
    monkeypatch.setattr(instance, "user_sid", lambda: SID)
    p = WindowsPlatform()
    monkeypatch.setattr(p, "known_folders", lambda: {"config": DEFAULT})
    state = {"pythonw": True}
    monkeypatch.setattr(autostart, "_isfile",
                        lambda path: state["pythonw"] and path.lower().endswith("pythonw.exe"))

    def set_exe(exe, pythonw=True, frozen=False):
        monkeypatch.setattr(sys, "executable", exe)
        if frozen:
            monkeypatch.setattr(sys, "frozen", True, raising=False)
        else:
            monkeypatch.delattr(sys, "frozen", raising=False)
        state["pythonw"] = pythonw

    set_exe("C:\\v\\Scripts\\python.exe")
    return p, fake, set_exe


def _autostart():
    import importlib

    return importlib.import_module("variety.platform.windows.autostart")


def _pid(profile):
    from variety.platform.windows import instance

    return instance.names(profile)[0].rsplit("-", 1)[1]


def _set(fake):
    sets = [c for c in fake.calls if c[0] == "SetValueEx"]
    assert len(sets) == 1, fake.calls
    return sets[0]


# ---------------------------------------------------------------- AS-01


@pytest.mark.parametrize("case", ["default", "named"])
def test_as01_value_name(case, rig):
    """AS-01: [default] profile = `known_folders()["config"]` → value `Variety`; [named]
    another profile → `Variety-<pid>`, `<pid>` from `names()`."""
    p, fake, _set_exe = rig
    profile = DEFAULT if case == "default" else "C:\\p\\other"
    p.set_autostart(True, profile)
    name = _set(fake)[1]
    assert name == ("Variety" if case == "default" else "Variety-" + _pid(profile)), name


# ---------------------------------------------------------------- AS-02


@pytest.mark.parametrize("case", ["source_pythonw", "source_no_pythonw", "frozen", "frozen_cli",
                                  "profile"])
def test_as02_data_string(case, rig):
    """AS-02: [source_pythonw] `"C:\\v\\Scripts\\pythonw.exe" -m
    variety`; [source_no_pythonw] `"C:\\v\\Scripts\\python.exe" -m variety`; [frozen]
    `C:\\Program Files\\Variety\\variety.exe` frozen → `"C:\\Program Files\\Variety\\Variety.exe"`;
    [frozen_cli] `...\\variety-cli.exe` frozen → the same `Variety.exe` data; [profile]
    non-default `C:\\p\\q\\` → suffix ` --profile "C:\\p\\q"`; each starts with `"` and is
    REG_SZ."""
    p, fake, set_exe = rig
    profile = DEFAULT
    if case == "source_pythonw":
        want = '"C:\\v\\Scripts\\pythonw.exe" -m variety'
    elif case == "source_no_pythonw":
        set_exe("C:\\v\\Scripts\\python.exe", pythonw=False)
        want = '"C:\\v\\Scripts\\python.exe" -m variety'
    elif case == "frozen":
        set_exe("C:\\Program Files\\Variety\\variety.exe", frozen=True)
        want = '"C:\\Program Files\\Variety\\Variety.exe"'
    elif case == "frozen_cli":
        set_exe("C:\\Program Files\\Variety\\variety-cli.exe", frozen=True)
        want = '"C:\\Program Files\\Variety\\Variety.exe"'
    else:
        profile = "C:\\p\\q\\"
        want = '"C:\\v\\Scripts\\pythonw.exe" -m variety --profile "C:\\p\\q"'
    p.set_autostart(True, profile)
    call = _set(fake)
    assert call[2:4] == (0, FakeWinreg.REG_SZ), call
    assert call[4] == want and call[4].startswith('"'), call


def test_as01_no_sid(rig, monkeypatch):
    """AS-01 [no_sid]: `instance.user_sid` raising `OSError` → the
    named-profile value `Variety-<profile_id(profile)>` is written."""
    from variety.platform.windows import instance

    p, fake, _set_exe = rig

    def no_sid():
        raise OSError("s21-no-sid")

    monkeypatch.setattr(instance, "user_sid", no_sid)
    profile = "C:\\p\\other"
    p.set_autostart(True, profile)
    assert _set(fake)[1] == "Variety-" + instance.profile_id(profile), fake.calls


def test_as02_relative_profile(rig, monkeypatch, tmp_path):
    """AS-02 [relative]: profile `.\\p` with the working directory at
    `tmp_path` (a real chdir needs an existing folder) → suffix
    ` --profile "<tmp_path>\\p"`."""
    p, fake, _set_exe = rig
    monkeypatch.chdir(tmp_path)
    p.set_autostart(True, ".\\p")
    want = '"C:\\v\\Scripts\\pythonw.exe" -m variety --profile "%s"' % (tmp_path / "p")
    assert _set(fake)[4] == want, fake.calls


# ---------------------------------------------------------------- AS-03


def test_as03_length_limit(rig):
    """AS-03: frozen data of 261 characters → `RunValueTooLong` naming 261, no
    `SetValueEx`; 260 → written. The length sits in the folder name: the frozen data names
    `<dirname(sys.executable)>\\Variety.exe` (AS-02)."""
    p, fake, set_exe = rig
    autostart = _autostart()
    # quoted: 2 + len("C:\\") 3 + 244 + len("\\Variety.exe") 12 = 261
    set_exe("C:\\" + "a" * 244 + "\\variety-cli.exe", frozen=True)
    with pytest.raises(autostart.RunValueTooLong) as ei:
        p.set_autostart(True, DEFAULT)
    assert isinstance(ei.value, ValueError) and "261" in str(ei.value), ei.value
    assert fake.writes() == [], fake.calls
    set_exe("C:\\" + "a" * 243 + "\\variety-cli.exe", frozen=True)
    p.set_autostart(True, DEFAULT)
    assert len(_set(fake)[4]) == 260


# ---------------------------------------------------------------- AS-04


@pytest.mark.parametrize("case", ["get_absent", "get_present", "get_error", "toggle_same",
                                  "disable"])
def test_as04_get_set(case, rig, caplog):
    """AS-04: [get_absent] FileNotFoundError → False; [get_present] → True; [get_error]
    PermissionError → False and a WARNING; [toggle_same] enabled and present → no write
    (zero); [disable] present, `set_autostart(False)` → `DeleteValue(key, name)` once
    (known-bad: presence after disable)."""
    p, fake, _set_exe = rig
    if case == "get_absent":
        assert p.get_autostart(DEFAULT) is False
    elif case == "get_present":
        fake.values["Variety"] = '"x"'
        assert p.get_autostart(DEFAULT) is True
    elif case == "get_error":
        fake.query_error = PermissionError(5, "denied")
        with caplog.at_level(logging.WARNING):
            assert p.get_autostart(DEFAULT) is False
        assert any(r.levelno == logging.WARNING for r in caplog.records), caplog.text
    elif case == "toggle_same":
        fake.values["Variety"] = '"C:\\v\\Scripts\\pythonw.exe" -m variety'
        p.set_autostart(True, DEFAULT)
        assert fake.writes() == [], fake.calls
    else:
        fake.values["Variety"] = '"x"'
        p.set_autostart(False, DEFAULT)
        assert fake.writes() == [("DeleteValue", "Variety")], fake.calls
        assert "Variety" not in fake.values


# ---------------------------------------------------------------- ER-02


ER02_MEMBERS = ("get_autostart", "set_autostart", "open_path", "open_url", "edit_file", "trash")


def test_er02_raises_lines():
    """ER-02: `base.py` docstrings of the six shell members each hold a line starting
    `Raises` or `Never raises`."""
    tree = ast.parse((CLONE / "variety" / "platform" / "base.py").read_text(encoding="utf-8"))
    docs = {n.name: ast.get_docstring(n) or "" for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name in ER02_MEMBERS}
    assert set(docs) == set(ER02_MEMBERS), docs
    bad = [k for k, d in docs.items()
           if not any(ln.strip().startswith(("Raises", "Never raises")) for ln in d.splitlines())]
    assert bad == [], docs
