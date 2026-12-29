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

r"""FOC-01: the freeze-output check `scripts/checks/freeze_output.py`: the
frozen bundle holds the exes, Qt plugins, data, catalogs, plugins and ImageMagick, its Qt DLLs
match the venv, and no GTK or D-Bus path ships.

Interface:
- `freeze_output.main(argv) -> int` for `--dist DIR [--source CLONE] [--list OUT]`; `--source`
  defaults to the clone. Exit 0 when every requirement holds; exit 1 with one line
  `missing: <path>` or `modified: <path>` or `hit: <path>` per failure (the path relative to
  DIR, forward slashes).
- `freeze_output.REQUIRED_EXES`: `("Variety.exe", "variety-cli.exe")`.
  `freeze_output.QT_PLUGINS`: the eight plugin paths under
  `_internal/PySide6/plugins/`.
- Required under DIR: each exe; the eight Qt plugins; every file of `<source>/variety/data`
  byte-equal under `_internal/variety/data`; `_internal/variety/locale/<lang>/LC_MESSAGES/
  variety.mo` for each `<source>/po/*.po`; every file of `<source>/variety/plugins/builtin`
  outside `__pycache__` under `_internal/variety/plugins/builtin`; `imagemagick/magick.exe`,
  `LICENSE.txt`, `NOTICE.txt`; each `Qt6*.dll`, `pyside6*.dll`, `shiboken6*.dll` under
  `_internal` sha256-equal to the file of that name in `<source>/.venv/Lib/site-packages/
  PySide6` or `.../shiboken6`; no `ac10_grep.path_hit` over the file list.
- `--list OUT` writes one line per `*.dll` and `*.pyd` under `_internal`:
  `<path relative to _internal, forward slashes>\t<size>\t<sha256 hex>`, sorted by path.

Seams, module functions replaced in these nodes: `pyz_modules(exe) -> set` (module names of the PYZ inside the exe) and
`base_library_modules(dist) -> set` (modules of `_internal/base_library.zip`).
- [pyz_app] every module of the source's `variety`, `jumble`, `variety_lib` (`.py` files outside
  `__pycache__`, `__init__` → the package) is in the PYZ of `Variety.exe`, else
  `missing module: <name>`.
- [plugin_import] every absolute import (level 0; `Import` names, `ImportFrom` module) of every
  `.py` under `_internal/variety/plugins/builtin` resolves to a PYZ name, a `base_library.zip`
  module, a `.pyd` module under `_internal` or `sys.builtin_module_names`, else
  `unresolved: <path relative to the builtin folder>: <module>`.
- [pyz_roots] every top-level PYZ name is stdlib, an app root, a top-level name of a pin of
  `<source>/requirements-windows.txt`, or prefixed `_pyi_` or `pyimod`, else
  `unpinned root: <name> (<n> modules)`.
- [pycache] any path under `_internal/variety/` with a `__pycache__` component or a `.pyc` suffix
  → `extra: <path>`.

[pyz_app], [plugin_import], [pyz_roots] run for each exe of `REQUIRED_EXES` (`variety-cli.exe` runs as the primary instance when none runs);
each failure line names the exe: `missing module: <exe>: <name>`,
`unresolved: <exe>: <rel>: <module>`, `unpinned root: <exe>: <name> (<n> modules)`.
"""

import hashlib
import importlib.util
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "checks" / "freeze_output.py"
PLUGINS = ("platforms/qwindows.dll", "styles/qmodernwindowsstyle.dll", "imageformats/qgif.dll",
           "imageformats/qjpeg.dll", "imageformats/qsvg.dll", "imageformats/qtiff.dll",
           "imageformats/qwebp.dll", "iconengines/qsvgicon.dll")
PLUGIN_ROOT = "_internal/PySide6/plugins/"
QT_FILES = {"PySide6": ("Qt6Core.dll", "Qt6Gui.dll", "pyside6.abi3.dll"),
            "shiboken6": ("shiboken6.abi3.dll",)}
APP_FILES = ("variety/__init__.py", "variety/core/engine.py", "jumble/__init__.py",
             "jumble/Jumble.py", "variety_lib/varietyconfig.py")
# The fixture clone's modules (the walk of APP_FILES and the builtin plugin `.py` files).
APP_MODULES = {"variety", "variety.core.engine", "jumble", "jumble.Jumble",
               "variety_lib.varietyconfig", "variety.plugins.builtin",
               "variety.plugins.builtin.downloaders.x",
               "variety.plugins.builtin.quotes.LocalFilesSource"}
PLANTED = "from httplib2 import iri2uri\n\n\ndef f():\n    import getpass as gt\n    return gt\n"


def _load():
    spec = importlib.util.spec_from_file_location("freeze_output_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _source(root):
    """A fixture clone: data, two catalogs, builtin plugins with a `__pycache__`, venv Qt DLLs."""
    for rel in ("variety/data/ui/a.ui", "variety/data/media/b.svg", "variety/data/c.txt"):
        _write(root / rel, rel.encode())
    for lang in ("de", "fr"):
        _write(root / "po" / ("%s.po" % lang), b"msgid \"\"\nmsgstr \"\"\n")
    _write(root / "po" / "variety.pot", b"")
    for rel in ("__init__.py", "downloaders/x.py", "quotes/LocalFilesSource.py",
                "quotes/quotes.txt"):
        _write(root / "variety/plugins/builtin" / rel, rel.encode())
    _write(root / "variety/plugins/builtin/__pycache__/x.cpython-314.pyc", b"pyc")
    for rel in APP_FILES:
        _write(root / rel, b"")
    _write(root / "requirements-windows.txt", b"# fixture\nhttplib2==0.32.1\n")
    for folder, names in QT_FILES.items():
        for name in names:
            _write(root / ".venv/Lib/site-packages" / folder / name, ("qt " + name).encode())
    return root


def _bundle(root, source, exes):
    """A complete fixture bundle for `source`."""
    for exe in exes:
        _write(root / exe, b"MZ")
    for rel in PLUGINS:
        _write(root / PLUGIN_ROOT / rel, rel.encode())
    for p in (source / "variety/data").rglob("*"):
        if p.is_file():
            _write(root / "_internal/variety/data" / p.relative_to(source / "variety/data"),
                   p.read_bytes())
    for po in (source / "po").glob("*.po"):
        _write(root / "_internal/variety/locale" / po.stem / "LC_MESSAGES/variety.mo", b"mo")
    builtin = source / "variety/plugins/builtin"
    for p in builtin.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            _write(root / "_internal/variety/plugins/builtin" / p.relative_to(builtin),
                   p.read_bytes())
    for name in ("magick.exe", "LICENSE.txt", "NOTICE.txt"):
        _write(root / "imagemagick" / name, name.encode())
    for folder, names in QT_FILES.items():
        for name in names:
            src = source / ".venv/Lib/site-packages" / folder / name
            _write(root / "_internal" / folder / name, src.read_bytes())
    _write(root / "_internal/python314.dll", b"py")
    _write(root / "_internal/pyexiv2/lib/exiv2api.pyd", b"pyd")
    return root


@pytest.fixture
def rig(tmp_path, capsys, monkeypatch):
    """(module, source, dist, run) with run(extra argv) -> (rc, out). The PYZ seam returns
    `fo.pyz_by_exe[<exe name>]` when set, else `fo.pyz_set` (default: the fixture clone's
    modules), and records each exe it reads in `fo.pyz_seen`; `base_library_modules` returns
    `{"encodings"}`."""
    fo = _load()
    source = _source(tmp_path / "src")
    dist = _bundle(tmp_path / "dist" / "Variety", source, fo.REQUIRED_EXES)
    fo.pyz_set = set(APP_MODULES)
    fo.pyz_by_exe = {}
    seen = []

    def pyz_modules(exe):
        seen.append(Path(exe))
        return set(fo.pyz_by_exe.get(Path(exe).name, fo.pyz_set))

    monkeypatch.setattr(fo, "pyz_modules", pyz_modules, raising=False)
    monkeypatch.setattr(fo, "base_library_modules", lambda d: {"encodings"}, raising=False)
    fo.pyz_seen = seen

    def run(*extra):
        rc = fo.main(["--dist", str(dist), "--source", str(source)] + list(extra))
        return rc, capsys.readouterr().out

    return fo, source, dist, run


def test_foc01_zero(rig):
    """[zero] the complete fixture bundle → exit 0; the PYZ seam read each exe of
    `REQUIRED_EXES` once."""
    fo, _source_root, dist, run = rig
    assert tuple(fo.REQUIRED_EXES) == ("Variety.exe", "variety-cli.exe"), fo.REQUIRED_EXES
    assert tuple(fo.QT_PLUGINS) == PLUGINS, fo.QT_PLUGINS
    rc, out = run()
    assert rc == 0, out
    assert sorted(fo.pyz_seen) == sorted(dist / e for e in fo.REQUIRED_EXES), fo.pyz_seen


@pytest.mark.parametrize("plugin", PLUGINS)
def test_foc01_plugin_missing(plugin, rig):
    """[plugin_missing] one of the eight Qt plugins removed → exit 1 naming it."""
    _fo, _src, dist, run = rig
    (dist / PLUGIN_ROOT / plugin).unlink()
    rc, out = run()
    assert rc == 1 and any(ln.startswith("missing: ") and plugin in ln
                           for ln in out.splitlines()), out


@pytest.mark.parametrize("rel", [
    "_internal/variety/data/media/b.svg",
    "_internal/variety/locale/fr/LC_MESSAGES/variety.mo",
    "_internal/variety/plugins/builtin/quotes/quotes.txt",
    "imagemagick/NOTICE.txt",
    "Variety.exe",
], ids=["data", "locale", "plugins_src", "magick", "exes"])
def test_foc01_one_removed(rel, rig):
    """[data], [locale], [plugins_src], [magick], [exes] one file removed → exit 1 naming it."""
    _fo, _src, dist, run = rig
    (dist / rel).unlink()
    rc, out = run()
    assert rc == 1 and any(ln.startswith("missing: ") and rel in ln
                           for ln in out.splitlines()), out


def test_foc01_qt_modified(rig):
    """[qt_modified] one byte changed in the bundle's `Qt6Core.dll` → exit 1 naming it."""
    _fo, _src, dist, run = rig
    path = dist / "_internal/PySide6/Qt6Core.dll"
    data = bytearray(path.read_bytes())
    data[0] ^= 0xFF
    path.write_bytes(bytes(data))
    rc, out = run()
    assert rc == 1 and any(ln.startswith("modified: ") and "Qt6Core.dll" in ln
                           for ln in out.splitlines()), out


def test_foc01_ac10(rig):
    """[ac10] planted `_internal\\gi\\__init__.pyc` → exit 1."""
    _fo, _src, dist, run = rig
    _write(dist / "_internal/gi/__init__.pyc", b"gi")
    rc, out = run()
    assert rc == 1 and any(ln.startswith("hit: ") and "gi/__init__.pyc" in ln
                           for ln in out.splitlines()), out


def test_foc01_list(rig, tmp_path):
    """[list] one sorted line per DLL and PYD under `_internal`: path, size, sha256."""
    _fo, _src, dist, run = rig
    out_file = tmp_path / "binaries.txt"
    rc, out = run("--list", str(out_file))
    assert rc == 0, out
    internal = dist / "_internal"
    want = []
    for p in internal.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".dll", ".pyd"):
            data = p.read_bytes()
            want.append("%s\t%d\t%s" % (p.relative_to(internal).as_posix(), len(data),
                                        hashlib.sha256(data).hexdigest()))
    want.sort()
    got = out_file.read_text(encoding="utf-8").splitlines()
    assert len(want) == 14 and got == want, (got, want)


def _lines(out, prefix):
    return [ln for ln in out.splitlines() if ln.startswith(prefix)]


def test_foc01_pyz_app(rig):
    """[pyz_app] the full set for `Variety.exe` and a set lacking one clone
    module for `variety-cli.exe` → one line `missing module: variety-cli.exe: <name>`, exit 1."""
    fo, _src, _dist, run = rig
    fo.pyz_by_exe["variety-cli.exe"] = set(APP_MODULES) - {
        "variety.plugins.builtin.quotes.LocalFilesSource"}
    rc, out = run()
    assert rc == 1, out
    assert _lines(out, "missing module: ") == [
        "missing module: variety-cli.exe: variety.plugins.builtin.quotes.LocalFilesSource"], out


def test_foc01_plugin_import(rig):
    """[plugin_import] a bundled plugin with `from httplib2 import iri2uri` and a
    function-level `import getpass as gt`: both absent → two `unresolved: <exe>: ...` lines
    per exe, exit 1; both in the PYZ set → 0 lines, exit 0."""
    fo, _src, dist, run = rig
    _write(dist / "_internal/variety/plugins/builtin/quotes/Planted.py", PLANTED.encode())
    rc, out = run()
    assert rc == 1, out
    assert sorted(_lines(out, "unresolved: ")) == [
        "unresolved: Variety.exe: quotes/Planted.py: getpass",
        "unresolved: Variety.exe: quotes/Planted.py: httplib2",
        "unresolved: variety-cli.exe: quotes/Planted.py: getpass",
        "unresolved: variety-cli.exe: quotes/Planted.py: httplib2"], out
    fo.pyz_set |= {"httplib2", "httplib2.iri2uri", "getpass"}
    rc, out = run()
    assert rc == 0 and _lines(out, "unresolved: ") == [], out


def test_foc01_pyz_roots(rig):
    """[pyz_roots] PYZ set holding `setuptools` and `setuptools._vendor.packaging` →
    `unpinned root: <exe>: setuptools (2 modules)` for each exe, exit 1; a pinned root
    (`httplib2`, fixture requirements) and a stdlib root pass."""
    fo, _src, _dist, run = rig
    fo.pyz_set |= {"httplib2", "getpass", "_pyi_rth_utils", "setuptools",
                   "setuptools._vendor.packaging"}
    rc, out = run()
    assert rc == 1, out
    assert _lines(out, "unpinned root: ") == [
        "unpinned root: Variety.exe: setuptools (2 modules)",
        "unpinned root: variety-cli.exe: setuptools (2 modules)"], out


def test_foc01_pycache(rig):
    """[pycache] planted `_internal/variety/plugins/builtin/__pycache__/x.cpython-314.pyc`
    → `extra:` naming it, exit 1."""
    _fo, _src, dist, run = rig
    rel = "_internal/variety/plugins/builtin/__pycache__/x.cpython-314.pyc"
    _write(dist / rel, b"pyc")
    rc, out = run()
    assert rc == 1, out
    assert _lines(out, "extra: ") == ["extra: " + rel], out
