r"""FOC-01: the freeze-output check `scripts/checks/freeze_output.py` (TP-9.1b; FM-1, C13, FC-27,
AC-10; PLG-1).

Interface fixed by this red stage (DECLARED, S3):
- `freeze_output.main(argv) -> int` for `--dist DIR [--source CLONE] [--list OUT]`; `--source`
  defaults to the clone. Exit 0 when every requirement holds; exit 1 with one line
  `missing: <path>` or `modified: <path>` or `hit: <path>` per failure (the path relative to
  DIR, forward slashes).
- `freeze_output.REQUIRED_EXES`: `("Variety.exe", "variety-cli.exe")` at `[9.1b1]` (review
  §S4 R-2, FIX-3). `freeze_output.QT_PLUGINS`: the eight plugin paths under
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
def rig(tmp_path, capsys):
    """(module, source, dist, run) with run(extra argv) -> (rc, out)."""
    fo = _load()
    source = _source(tmp_path / "src")
    dist = _bundle(tmp_path / "dist" / "Variety", source, fo.REQUIRED_EXES)

    def run(*extra):
        rc = fo.main(["--dist", str(dist), "--source", str(source)] + list(extra))
        return rc, capsys.readouterr().out

    return fo, source, dist, run


def test_foc01_zero(rig):
    """[zero] the complete fixture bundle → exit 0."""
    fo, _source_root, _dist, run = rig
    assert tuple(fo.REQUIRED_EXES) == ("Variety.exe", "variety-cli.exe"), fo.REQUIRED_EXES
    assert tuple(fo.QT_PLUGINS) == PLUGINS, fo.QT_PLUGINS
    rc, out = run()
    assert rc == 0, out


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
