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

r"""TP-01, TP-02, TP-03, SK-01: Windows `tool_path` and `subprocess_kwargs`. ImageMagick's
legacy `convert` name is refused: on Windows it resolves to the system `convert.exe`, the FAT
to NTFS volume converter.

Interface (`variety/platform/windows/tools.py`; module calls by attribute, so a fake can
replace them):
- `tools.tool_path(name)`; `WindowsPlatform.tool_path` returns it. A `name` whose basename,
  case-insensitive, without `.exe`, is `convert` → None with no lookup. `magick`: (1)
  `shutil.which("magick")`; a hit in `%WINDIR%\System32` (normcase) is skipped; (2) bundled
  file: `sys.frozen` → `<dirname(sys.executable)>\imagemagick\magick.exe`, source →
  `<Path(variety.__file__).parents[1]>\vendor\imagemagick\magick.exe`, returned when
  `os.path.isfile`; (3) None. Other names: `shutil.which(name)` or None. `OSError` or
  `ValueError` from a lookup → None and one WARNING on a `variety` logger.
- `tools.subprocess_kwargs()` → a new `{"creationflags": subprocess.CREATE_NO_WINDOW}` per call.
- The module reads `shutil`, `sys` and `subprocess` through its own module attributes
  `tools.shutil`, `tools.sys`, `tools.subprocess`, and `os.path.isfile` by attribute. The tests
  replace `tools.shutil` and `tools.sys` with stand-ins and wrap `os.path.isfile` (a recorder that
  answers only for basenames `magick.exe` and delegates every other path).
"""

import ast
import logging
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import variety

CLONE = Path(variety.__file__).resolve().parents[1]
TOOLS_PY = CLONE / "variety" / "platform" / "windows" / "tools.py"
BUNDLED_SOURCE = str(CLONE / "vendor" / "imagemagick" / "magick.exe")
FROZEN_EXE = r"C:\Program Files\Variety\variety.exe"
BUNDLED_FROZEN = r"C:\Program Files\Variety\imagemagick\magick.exe"
CREATE_NO_WINDOW = 0x08000000


def _same(a, b):
    return a is not None and b is not None and \
        os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


class _Which:
    """`shutil.which` stand-in: a dict name → path (or an exception to raise); calls recorded."""

    def __init__(self, hits=None, error=None):
        self.hits = dict(hits or {})
        self.error = error
        self.calls = []

    def __call__(self, name, *args, **kwargs):
        self.calls.append(name)
        if self.error is not None:
            raise self.error
        return self.hits.get(name)


class _IsFile:
    """`os.path.isfile` wrapper: answers for basenames `magick.exe` from `existing`, records
    those calls, and delegates every other path to the real function."""

    def __init__(self, real, existing=()):
        self.real = real
        self.existing = [os.path.normcase(os.path.normpath(p)) for p in existing]
        self.calls = []

    def __call__(self, path):
        p = os.fspath(path)
        if os.path.basename(p).lower() == "magick.exe":
            self.calls.append(p)
            return os.path.normcase(os.path.normpath(p)) in self.existing
        return self.real(p)


@pytest.fixture
def tools():
    import importlib
    return importlib.import_module("variety.platform.windows.tools")


@pytest.fixture
def rig(tools, monkeypatch):
    """Install the stand-ins; returns a setter `rig(which=..., existing=..., frozen=...)`."""
    real_isfile = os.path.isfile
    state = {}

    def setup(which=None, existing=(), frozen=False, real_which=False):
        if not real_which:
            state["which"] = which if which is not None else _Which()
            monkeypatch.setattr(tools, "shutil", SimpleNamespace(which=state["which"]))
        state["isfile"] = _IsFile(real_isfile, existing)
        monkeypatch.setattr(os.path, "isfile", state["isfile"])
        fake_sys = SimpleNamespace(executable=FROZEN_EXE if frozen else tools.sys.executable)
        if frozen:
            fake_sys.frozen = True
        monkeypatch.setattr(tools, "sys", fake_sys)
        monkeypatch.setenv("WINDIR", r"C:\Windows")
        return state

    return setup


def _tool_path(name):
    from variety.platform.windows import WindowsPlatform
    return WindowsPlatform().tool_path(name)


def _warnings(caplog):
    return [r for r in caplog.records
            if r.name.startswith("variety") and r.levelno == logging.WARNING]


# ---------------------------------------------------------------- TP-01


@pytest.mark.parametrize("case", ["path", "bundled_source", "bundled_frozen", "none"])
def test_tp01_magick_discovery_order(case, rig):
    """TP-01: [path] `which` →
    `C:\\im\\magick.exe` → that path, bundled file never checked; [bundled_source] `which` None,
    `<clone>\\vendor\\imagemagick\\magick.exe` exists → it; [bundled_frozen] `sys.frozen` True,
    `sys.executable` `C:\\Program Files\\Variety\\variety.exe`, `<exe dir>\\imagemagick\\magick.exe`
    exists → it; [none] nothing exists → None."""
    if case == "path":
        st = rig(which=_Which({"magick": r"C:\im\magick.exe"}),
                 existing=[BUNDLED_SOURCE, BUNDLED_FROZEN])
        assert _same(_tool_path("magick"), r"C:\im\magick.exe")
        assert not [c for c in st["isfile"].calls
                    if _same(c, BUNDLED_SOURCE) or _same(c, BUNDLED_FROZEN)], st["isfile"].calls
    elif case == "bundled_source":
        st = rig(existing=[BUNDLED_SOURCE])
        assert _same(_tool_path("magick"), BUNDLED_SOURCE), st["isfile"].calls
        assert st["which"].calls == ["magick"], st["which"].calls
    elif case == "bundled_frozen":
        st = rig(existing=[BUNDLED_FROZEN, BUNDLED_SOURCE], frozen=True)
        assert _same(_tool_path("magick"), BUNDLED_FROZEN), st["isfile"].calls
    else:
        st = rig()
        assert _tool_path("magick") is None, st["isfile"].calls
        assert st["which"].calls == ["magick"], st["which"].calls


# ---------------------------------------------------------------- TP-02


def test_tp02_system32_only(rig, monkeypatch):
    """TP-02 [system32_only] (known-bad): PATH = `C:\\Windows\\System32`,
    the real `shutil.which`, bundled file absent → `tool_path("magick")` None; no returned
    value (`magick`, `convert`) has basename `convert.exe`."""
    rig(real_which=True)
    monkeypatch.setenv("PATH", r"C:\Windows\System32")
    got = {name: _tool_path(name) for name in ("magick", "convert")}
    assert got["magick"] is None, got
    assert not [v for v in got.values()
                if v is not None and os.path.basename(v).lower() == "convert.exe"], got


def test_tp02_convert_refused(rig):
    """TP-02 [convert_refused]: `tool_path("convert")` and
    `tool_path("CONVERT.EXE")` → None; the `which` and `isfile` recorders are never called."""
    st = rig(which=_Which({"convert": r"C:\Windows\System32\convert.exe",
                           "CONVERT.EXE": r"C:\Windows\System32\convert.exe"}),
             existing=[BUNDLED_SOURCE])
    got = [_tool_path("convert"), _tool_path("CONVERT.EXE")]
    assert got == [None, None], got
    assert (st["which"].calls, st["isfile"].calls) == ([], []), (st["which"].calls,
                                                                 st["isfile"].calls)


def test_tp02_system32_hit_skipped(rig):
    """TP-02 [system32_hit_skipped]: `which` → `C:\\Windows\\System32\\magick.exe` is skipped and
    the bundled lookup runs (bundled file present → the bundled path)."""
    st = rig(which=_Which({"magick": r"C:\Windows\System32\magick.exe"}),
             existing=[BUNDLED_SOURCE])
    got = _tool_path("magick")
    assert _same(got, BUNDLED_SOURCE), (got, st["isfile"].calls)
    assert [c for c in st["isfile"].calls if _same(c, BUNDLED_SOURCE)], st["isfile"].calls


# ---------------------------------------------------------------- TP-03


@pytest.mark.parametrize("case", ["which", "raises"])
def test_tp03_other_names(case, rig, caplog):
    """TP-03 ("Never raises"): [which] `tool_path("fortune")` with `which` →
    `C:\\f\\fortune.exe` → it; [raises] `which` raising OSError → None, one WARNING."""
    caplog.set_level(logging.DEBUG)
    if case == "which":
        rig(which=_Which({"fortune": r"C:\f\fortune.exe"}))
        assert _same(_tool_path("fortune"), r"C:\f\fortune.exe")
    else:
        rig(which=_Which(error=OSError(22, "lookup failed")))
        assert _tool_path("fortune") is None
        assert len(_warnings(caplog)) == 1, [r.getMessage() for r in _warnings(caplog)]


# ---------------------------------------------------------------- SK-01


def test_sk01_value():
    """SK-01 [value] (`CREATE_NO_WINDOW` = 0x08000000):`subprocess_kwargs()` ==
    `{"creationflags": 0x08000000}` and is a new dict on each call."""
    from variety.platform.windows import WindowsPlatform

    p = WindowsPlatform()
    a, b = p.subprocess_kwargs(), p.subprocess_kwargs()
    assert a == {"creationflags": CREATE_NO_WINDOW} == b, (a, b)
    assert a is not b
    assert subprocess.CREATE_NO_WINDOW == CREATE_NO_WINDOW


def test_sk01_attribute():
    """SK-01 [attribute]: `tools.py` reads `subprocess.CREATE_NO_WINDOW` by attribute
    and has no `from subprocess import`."""
    assert TOOLS_PY.is_file(), "missing: %s" % TOOLS_PY
    tree = ast.parse(TOOLS_PY.read_text(encoding="utf-8"))
    from_imports = [n.lineno for n in ast.walk(tree)
                    if isinstance(n, ast.ImportFrom) and n.module == "subprocess"]
    attrs = [n.lineno for n in ast.walk(tree)
             if isinstance(n, ast.Attribute) and n.attr == "CREATE_NO_WINDOW"
             and isinstance(n.value, ast.Name) and n.value.id == "subprocess"]
    assert from_imports == [] and attrs, (from_imports, attrs)


# ---------------------------------------------------------------- ER-05

ER05_MEMBERS = ("tool_path", "subprocess_kwargs", "find_font_file")


def test_er05_raises_lines():
    """ER-05: `base.py`
    docstrings of `tool_path`, `subprocess_kwargs`, `find_font_file` each hold a line starting
    `Raises` or `Never raises`."""
    tree = ast.parse((CLONE / "variety" / "platform" / "base.py").read_text(encoding="utf-8"))
    docs = {n.name: ast.get_docstring(n) or "" for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name in ER05_MEMBERS}
    assert set(docs) == set(ER05_MEMBERS), docs
    bad = [k for k, d in docs.items()
           if not any(ln.strip().startswith(("Raises", "Never raises")) for ln in d.splitlines())]
    assert bad == [], docs
