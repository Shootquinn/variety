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

r"""FF-01, FF-03: Windows `find_font_file` (`fontspec.py:40`, `:106-108`).

Interface (`variety/platform/windows/fonts.py`; module calls by attribute, so a fake can
replace them):
- `fonts.find_font_file(family, weight, style)`; `WindowsPlatform.find_font_file` returns it,
  cached per `(family, weight, style)` for the instance.
- `fonts.winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts", ...)` for
  `winreg.HKEY_CURRENT_USER` then `winreg.HKEY_LOCAL_MACHINE`; values read with
  `winreg.EnumValue(key, i)` until OSError; `winreg.QueryValueEx` and `QueryInfoKey` are offered
  by the fake. The key handle works as a context manager and through `winreg.CloseKey`.
- `%WINDIR%` and `%LOCALAPPDATA%` from `os.environ` at call time; file existence by
  `os.path.isfile` on the real files the tests create under `tmp_path`.
- A registry `OSError` other than the end of `EnumValue` → one WARNING on a `variety` logger and
  None. The fake HKCU key exists with no values unless a case gives it some (a stock Windows
  host holds no HKCU font values). A hive whose `OpenKey` raises `FileNotFoundError` is skipped
  with no log and the lookup goes on to the next hive.
- The weight word is the `fontspec` weight with hyphens removed, compared case-folded:
  `semi-bold` matches `Semibold` (`fontspec.py:27-29`).

FF-03 reads the real registry (read only: `OpenKey`, `EnumValue`, `QueryValueEx`; no guard
layer blocks a read) and prints both paths.
"""

import logging
import os

import pytest

FONTS_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"


class _Key:
    def __init__(self, hive, values):
        self.hive = hive
        self.values = values

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def Close(self):
        pass


class FakeWinreg:
    """`winreg` stand-in holding one `Fonts` value list per hive; read calls recorded."""
    HKEY_CURRENT_USER = 0x80000001
    HKEY_LOCAL_MACHINE = 0x80000002
    KEY_READ = 0x20019
    KEY_QUERY_VALUE = 0x0001
    KEY_ENUMERATE_SUB_KEYS = 0x0008
    KEY_WOW64_64KEY = 0x0100
    REG_SZ = 1
    REG_EXPAND_SZ = 2

    def __init__(self, hkcu=(), hklm=(), open_error=None, open_errors=None):
        self.tables = {self.HKEY_CURRENT_USER: list(hkcu), self.HKEY_LOCAL_MACHINE: list(hklm)}
        self.open_error = open_error
        self.open_errors = dict(open_errors or {})  # hive -> exception raised by OpenKey
        self.calls = []

    def OpenKey(self, hive, sub_key, reserved=0, access=0x20019):
        self.calls.append(("OpenKey", hive, sub_key))
        if self.open_error is not None:
            raise self.open_error
        if hive in self.open_errors:
            raise self.open_errors[hive]
        assert sub_key.lower() == FONTS_KEY.lower(), sub_key
        return _Key(hive, self.tables[hive])

    OpenKeyEx = OpenKey

    def EnumValue(self, key, index):
        self.calls.append(("EnumValue", key.hive, index))
        if index >= len(key.values):
            raise OSError(259, "No more data is available")
        name, data = key.values[index]
        return name, data, self.REG_SZ

    def QueryValueEx(self, key, name):
        self.calls.append(("QueryValueEx", key.hive, name))
        for n, d in key.values:
            if n == name:
                return d, self.REG_SZ
        raise FileNotFoundError(2, "The system cannot find the file specified")

    def QueryInfoKey(self, key):
        return 0, len(key.values), 0

    def CloseKey(self, key):
        pass


@pytest.fixture
def fonts():
    import importlib
    return importlib.import_module("variety.platform.windows.fonts")


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """`<tmp>\\win\\Fonts` and `<tmp>\\lad\\Microsoft\\Windows\\Fonts`, with WINDIR and
    LOCALAPPDATA pointed at them; `make(dir, name)` creates a font file."""
    win = tmp_path / "win"
    lad = tmp_path / "lad"
    (win / "Fonts").mkdir(parents=True)
    (lad / "Microsoft" / "Windows" / "Fonts").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.setenv("WINDIR", str(win))
    monkeypatch.setenv("LOCALAPPDATA", str(lad))

    def make(where, name):
        base = {"win": win / "Fonts", "lad": lad / "Microsoft" / "Windows" / "Fonts",
                "elsewhere": tmp_path / "elsewhere"}[where]
        p = base / name
        p.write_bytes(b"\0")
        return str(p)

    return make


# HKLM values (Windows form: REG_SZ, bare file names, `<Family> Bold (TrueType)`). Bold and
# bold-italic names come before the regular name so a prefix match picks the wrong file.
HKLM = [
    ("Arial Bold Italic (TrueType)", "arialbi.ttf"),
    ("Arial Bold (TrueType)", "arialbd.ttf"),
    ("Arial Italic (TrueType)", "ariali.ttf"),
    ("Arial (TrueType)", "arial.ttf"),
    ("Times New Roman (TrueType)", "times.ttf"),
    ("Cambria & Cambria Math (TrueType)", "cambria.ttc"),
    ("Gone (TrueType)", "gone.ttf"),
    ("Gone Regular (OpenType)", "gone.otf"),
    ("Segoe UI Semibold (TrueType)", "seguisb.ttf"),  # one-word weight `Semibold`
]
HKLM_FILES = ("arialbi.ttf", "arialbd.ttf", "ariali.ttf", "arial.ttf", "times.ttf",
              "cambria.ttc", "gone.otf", "seguisb.ttf")  # gone.ttf absent ([missing_file])

FF01_CASES = ["regular", "bold", "italic", "bold_italic", "user_relative", "user_absolute",
              "missing_file", "generic", "no_match", "collection", "registry_error",
              "hkcu_absent", "semibold"]


def _platform():
    from variety.platform.windows import WindowsPlatform
    return WindowsPlatform()


def _same(a, b):
    return a is not None and b is not None and \
        os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


@pytest.mark.parametrize("case", FF01_CASES)
def test_ff01_find_font_file(case, fonts, tree, monkeypatch, caplog):
    """FF-01: faked HKCU/HKLM `Fonts`
    tables, WINDIR and LOCALAPPDATA under `tmp_path`. [regular] [bold] [italic] (style italic
    and oblique) [bold_italic] → the HKLM file in `<WINDIR>\\Fonts`; [user_relative] HKCU bare
    name → `<LOCALAPPDATA>\\Microsoft\\Windows\\Fonts\\<name>`; [user_absolute] HKCU absolute
    data → as is; [missing_file] first match absent, a second match (`Regular`) present → the
    second; [generic] `Serif` → Times New Roman; [no_match] → None; [collection] `Cambria &
    Cambria Math` → `cambria.ttc` for `Cambria Math`; [registry_error] `OpenKey` raising
    PermissionError → None, one WARNING, no raise; [hkcu_absent] `OpenKey` on HKCU
    raising FileNotFoundError, HKLM `Arial (TrueType)` → `<WINDIR>\\Fonts\\arial.ttf`, no
    WARNING; [semibold] HKLM `Segoe UI Semibold (TrueType)` → `seguisb.ttf` for
    `("Segoe UI", "semi-bold", "normal")`."""
    caplog.set_level(logging.DEBUG)
    hkcu = []
    files = {name: tree("win", name) for name in HKLM_FILES}
    if case == "user_relative":
        hkcu = [("Foo (TrueType)", "foo.ttf")]
        files["foo"] = tree("lad", "foo.ttf")
    elif case == "user_absolute":
        files["bar"] = tree("elsewhere", "bar.ttf")
        hkcu = [("Bar (TrueType)", files["bar"])]
    reg = FakeWinreg(hkcu=hkcu, hklm=HKLM,
                     open_error=PermissionError(5, "Access is denied")
                     if case == "registry_error" else None,
                     open_errors={FakeWinreg.HKEY_CURRENT_USER: FileNotFoundError(
                         2, "The system cannot find the file specified")}
                     if case == "hkcu_absent" else None)
    monkeypatch.setattr(fonts, "winreg", reg)
    p = _platform()

    def ask(family, weight="normal", style="normal"):
        return p.find_font_file(family, weight, style)

    if case == "regular":
        assert _same(ask("Arial"), files["arial.ttf"]), reg.calls
    elif case == "bold":
        assert _same(ask("Arial", "bold"), files["arialbd.ttf"]), reg.calls
    elif case == "italic":
        assert _same(ask("Arial", style="italic"), files["ariali.ttf"]), reg.calls
        assert _same(ask("Arial", style="oblique"), files["ariali.ttf"]), reg.calls
    elif case == "bold_italic":
        assert _same(ask("Arial", "bold", "italic"), files["arialbi.ttf"]), reg.calls
    elif case == "user_relative":
        assert _same(ask("Foo"), files["foo"]), reg.calls
    elif case == "user_absolute":
        assert _same(ask("Bar"), files["bar"]), reg.calls
    elif case == "missing_file":
        assert _same(ask("Gone"), files["gone.otf"]), reg.calls
    elif case == "generic":
        assert _same(ask("Serif"), files["times.ttf"]), reg.calls
    elif case == "no_match":
        assert ask("Nope") is None, reg.calls
    elif case == "collection":
        assert _same(ask("Cambria Math"), files["cambria.ttc"]), reg.calls
    elif case == "hkcu_absent":
        assert _same(ask("Arial"), files["arial.ttf"]), reg.calls
        warnings = [r for r in caplog.records
                    if r.name.startswith("variety") and r.levelno == logging.WARNING]
        assert warnings == [], [r.getMessage() for r in warnings]
    elif case == "semibold":
        assert _same(ask("Segoe UI", "semi-bold"), files["seguisb.ttf"]), reg.calls
    else:
        assert ask("Arial") is None, reg.calls
        warnings = [r for r in caplog.records
                    if r.name.startswith("variety") and r.levelno == logging.WARNING]
        assert len(warnings) == 1, [r.getMessage() for r in warnings]
    assert not [c for c in reg.calls if c[0] not in ("OpenKey", "EnumValue", "QueryValueEx")], \
        reg.calls


def test_ff04_miss_not_cached(fonts, tree, monkeypatch):
    """FF-04: a miss is not cached. Faked `Fonts` tables with no `Newfont`
    value → None; the HKLM table gains `Newfont (TrueType)` and its file exists (a font
    installed while Variety runs) → the second call of the same platform object returns
    that file, and a third call returns it again."""
    reg = FakeWinreg(hklm=list(HKLM))
    monkeypatch.setattr(fonts, "winreg", reg)
    for name in HKLM_FILES:
        tree("win", name)
    p = _platform()
    assert p.find_font_file("Newfont", "normal", "normal") is None, reg.calls
    path = tree("win", "newfont.ttf")
    reg.tables[FakeWinreg.HKEY_LOCAL_MACHINE].append(("Newfont (TrueType)", "newfont.ttf"))
    assert _same(p.find_font_file("Newfont", "normal", "normal"), path), reg.calls
    assert _same(p.find_font_file("Newfont", "normal", "normal"), path), reg.calls
    assert _same(p.find_font_file("Arial", "normal", "normal"),
                 os.path.join(os.environ["WINDIR"], "Fonts", "arial.ttf")), reg.calls


def test_ff03_real_registry_read():
    """FF-03 (read only): on this host `("Serif", "normal", "normal")` and
    `("Sans", "bold", "normal")` each resolve to an existing `.ttf`, `.ttc` or `.otf` file;
    both paths printed."""
    p = _platform()
    got = {spec: p.find_font_file(*spec)
           for spec in (("Serif", "normal", "normal"), ("Sans", "bold", "normal"))}
    print("FF-03 find_font_file %r" % (got,))
    for spec, path in got.items():
        assert path is not None and os.path.isfile(path), (spec, path)
        assert os.path.splitext(path)[1].lower() in (".ttf", ".ttc", ".otf"), (spec, path)
