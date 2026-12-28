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

r"""SPC-01: the PyInstaller spec `packaging/windows/variety.spec`.

The spec text runs under `exec` with stub `Analysis`, `PYZ`, `EXE`, `COLLECT` and `SPECPATH` in
its namespace; each stub records its arguments. Interface: it passes `datas`, `hiddenimports`,
`excludes`, `optimize`, `name`, `console` and `upx` as keyword arguments; `datas` sources are
absolute or relative to `SPECPATH`.

A stub
`PyInstaller.utils.hooks.collect_submodules` that raises sits in `sys.modules` (it returns `[]`
when the package is not importable at spec time, `.venv/Lib/site-packages/PyInstaller/utils/
hooks/__init__.py:616-622`). `hiddenimports` = the dotted names of every `.py` file outside
`__pycache__` under the clone's `variety`, `jumble`, `variety_lib` (`__init__` → the package).
`datas` = the `variety/data` and `variety/locale` folder pairs and one file tuple per file of
`variety/plugins/builtin` with no `__pycache__` component and no `.pyc` suffix, destination the
file's folder relative to the clone. `excludes` = `EXCLUDES`, seven names (`backports` is not
among them).
"""

import os
import sys
import types
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
SPEC = CLONE / "packaging" / "windows" / "variety.spec"
FOLDERS = ("variety/data", "variety/locale")
PLUGINS = "variety/plugins/builtin"
APP_ROOTS = ("variety", "jumble", "variety_lib")
EXCLUDES = ("gi", "cairo", "dbus", "setuptools", "pkg_resources", "_distutils_hack", "distutils")
NAMED_HIDDEN = ("variety.plugins.builtin.quotes.GoodreadsSource",
                "variety.plugins.builtin.quotes.CustomUnixCommand", "jumble.Jumble",
                "variety_lib.varietyconfig")


def _walk_modules():
    """Dotted module names of the `.py` files under the app roots, outside `__pycache__`."""
    out = set()
    for root in APP_ROOTS:
        for dirpath, dirnames, filenames in os.walk(CLONE / root):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            rel = Path(dirpath).relative_to(CLONE).parts
            for name in filenames:
                if name.endswith(".py"):
                    stem = name[:-3]
                    out.add(".".join(rel if stem == "__init__" else rel + (stem,)))
    return out


def _plugin_files():
    """{(absolute source, destination folder)} of the plugin files the spec must ship."""
    out = set()
    for dirpath, dirnames, filenames in os.walk(CLONE / PLUGINS):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for name in filenames:
            if name.endswith(".pyc"):
                continue
            src = (Path(dirpath) / name).resolve()
            out.add((src, Path(dirpath).relative_to(CLONE).as_posix()))
    return out


class _Obj:
    def __init__(self, kind, args, kwargs):
        self.kind, self.args, self.kwargs = kind, args, kwargs
        self.pure, self.scripts, self.binaries, self.datas, self.zipfiles = [], [], [], [], []
        self.zipped_data, self.dependencies = [], []


def _run_spec(monkeypatch):
    calls = []

    def stub(kind):
        def make(*args, **kwargs):
            obj = _Obj(kind, args, kwargs)
            calls.append(obj)
            return obj
        return make

    def collect_submodules(package, *a, **k):
        raise AssertionError("spec called collect_submodules(%r)" % package)

    hooks = types.ModuleType("PyInstaller.utils.hooks")
    hooks.collect_submodules = collect_submodules
    utils = types.ModuleType("PyInstaller.utils")
    utils.hooks = hooks
    root = types.ModuleType("PyInstaller")
    root.utils = utils
    monkeypatch.setitem(sys.modules, "PyInstaller", root)
    monkeypatch.setitem(sys.modules, "PyInstaller.utils", utils)
    monkeypatch.setitem(sys.modules, "PyInstaller.utils.hooks", hooks)
    ns = {"__name__": "__main__", "__file__": str(SPEC), "SPECPATH": str(SPEC.parent),
          "Analysis": stub("Analysis"), "PYZ": stub("PYZ"), "EXE": stub("EXE"),
          "COLLECT": stub("COLLECT")}
    text = SPEC.read_text(encoding="utf-8")
    exec(compile(text, str(SPEC), "exec"), ns)
    return calls


def _of(calls, kind):
    return [c for c in calls if c.kind == kind]


def _exe(calls, name):
    found = [c for c in _of(calls, "EXE") if c.kwargs.get("name") == name]
    assert len(found) == 1, [c.kwargs.get("name") for c in _of(calls, "EXE")]
    return found[0]


def test_spc01_collect(monkeypatch):
    """[collect] one COLLECT named `Variety`, `upx=False`."""
    calls = _run_spec(monkeypatch)
    collects = _of(calls, "COLLECT")
    assert len(collects) == 1, len(collects)
    assert collects[0].kwargs.get("name") == "Variety", collects[0].kwargs
    assert collects[0].kwargs.get("upx") is False, collects[0].kwargs


def test_spc01_datas(monkeypatch):
    """[datas] each Analysis carries the `variety/data` and `variety/locale` folder
    pairs; its plugin entries are file tuples whose set equals the files of
    `variety/plugins/builtin` outside `__pycache__` and not `.pyc`, each destination the file's
    folder; no other entry."""
    calls = _run_spec(monkeypatch)
    analyses = _of(calls, "Analysis")
    assert analyses, "no Analysis"
    want_plugins = _plugin_files()
    assert len(want_plugins) == 30, len(want_plugins)
    for a in analyses:
        pairs = set()
        for src, dest in a.kwargs.get("datas", []):
            src_path = Path(src) if Path(src).is_absolute() else SPEC.parent / src
            pairs.add((src_path.resolve(), dest.replace("\\", "/").strip("/")))
        folders = {((CLONE / rel).resolve(), rel) for rel in FOLDERS}
        assert folders <= pairs, (sorted(folders - pairs), sorted(pairs))
        assert pairs - folders == want_plugins, (sorted(pairs - folders - want_plugins),
                                                 sorted(want_plugins - (pairs - folders)))


def test_spc01_flags(monkeypatch):
    """[flags] every Analysis `optimize=0`; EXE `Variety` `console=False`, `upx=False`."""
    calls = _run_spec(monkeypatch)
    for a in _of(calls, "Analysis"):
        assert a.kwargs.get("optimize") == 0, a.kwargs.get("optimize")
    exe = _exe(calls, "Variety")
    assert exe.kwargs.get("console") is False, exe.kwargs
    assert exe.kwargs.get("upx") is False, exe.kwargs


def test_spc01_hidden(monkeypatch):
    """[hidden] the spec runs with a raising `collect_submodules`; `hiddenimports`
    equals the walk of `variety`, `jumble`, `variety_lib` and holds the four named modules;
    `excludes` equals the seven names of `EXCLUDES` (`backports` is not excluded:
    PyInstaller's `backports` pre-safe-import hook aliases the vendored setuptools copy onto an
    excluded `backports` node and Analysis raises)."""
    calls = _run_spec(monkeypatch)
    want = _walk_modules()
    assert set(NAMED_HIDDEN) <= want, sorted(set(NAMED_HIDDEN) - want)
    analyses = _of(calls, "Analysis")
    assert analyses, "no Analysis"
    for a in analyses:
        hidden = set(a.kwargs.get("hiddenimports", []))
        assert hidden == want, (sorted(want - hidden), sorted(hidden - want))
        assert set(a.kwargs.get("excludes", [])) == set(EXCLUDES), a.kwargs.get("excludes")


def test_spc01_two_exes(monkeypatch):
    """[two_exes] EXE `variety-cli` `console=True`; both EXEs in
    the one COLLECT."""
    calls = _run_spec(monkeypatch)
    gui, cli = _exe(calls, "Variety"), _exe(calls, "variety-cli")
    assert cli.kwargs.get("console") is True, cli.kwargs
    assert cli.kwargs.get("upx") is False, cli.kwargs
    collects = _of(calls, "COLLECT")
    assert len(collects) == 1, len(collects)
    held = [x for x in collects[0].args if isinstance(x, _Obj)]
    assert any(x is gui for x in held) and any(x is cli for x in held), [x.kind for x in held]
