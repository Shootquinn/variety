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

r"""Freeze-output check: the PyInstaller bundle holds every file and module the program needs.

Usage: freeze_output.py --dist DIR [--source CLONE] [--list OUT]

Required under DIR (the bundle `dist\Variety`):
- each of `REQUIRED_EXES`;
- the eight Qt plugins of `QT_PLUGINS` under `_internal/PySide6/plugins/`;
- every file of `<source>/variety/data`, byte-equal, under `_internal/variety/data`;
- `_internal/variety/locale/<lang>/LC_MESSAGES/variety.mo` for each `<source>/po/<lang>.po`;
- every file of `<source>/variety/plugins/builtin` outside `__pycache__`, byte-equal, under
  `_internal/variety/plugins/builtin` (Jumble loads the `.py` files from disk);
- `imagemagick/magick.exe`, `LICENSE.txt`, `NOTICE.txt`;
- each `Qt6*.dll`, `pyside6*.dll`, `shiboken6*.dll` under `_internal` sha256-equal to the file
  of that name in `<source>/.venv/Lib/site-packages/PySide6` or `.../shiboken6`;
- no file whose path `ac10_grep.path_hit` reports (no GTK, Cairo or D-Bus binding).

Module checks; the PYZ is read with
`PyInstaller.archive.readers.CArchiveReader(exe).open_embedded_archive(<PYZ entry>).toc`:
- [pyz_app] every module of `<source>/variety`, `jumble`, `variety_lib` (`.py` files outside
  `__pycache__`; `__init__` → the package) is in the PYZ of each exe:
  `missing module: <exe>: <name>`;
- [plugin_import] every absolute import (`ast`; level 0; `Import` names, `ImportFrom` module) of
  every `.py` under `_internal/variety/plugins/builtin` is a PYZ name, a module of
  `_internal/base_library.zip`, a `.pyd` module under `_internal` or a builtin module:
  `unresolved: <exe>: <path relative to the builtin folder>: <module>`;
- [pyz_roots] every top-level PYZ name is stdlib (`sys.stdlib_module_names`), an app root, a
  top-level name of a pin of `<source>/requirements-windows.txt`
  (`importlib.metadata.packages_distributions()`), or prefixed `_pyi_` or `pyimod`:
  `unpinned root: <exe>: <name> (<n> modules)`;
- [pycache] no path under `_internal/variety/` with a `__pycache__` component or a `.pyc`
  suffix: `extra: <path>`.

[pyz_app], [plugin_import] and [pyz_roots] read
the PYZ of each exe of `REQUIRED_EXES` (`variety-cli.exe` runs as the primary instance when
none runs), and each of their lines names the exe.

One line per failure: `missing: <path>`, `modified: <path>`, `hit: <path>`, `extra: <path>`,
`missing module: <exe>: <name>`, `unresolved: <exe>: <rel>: <module>` or
`unpinned root: <exe>: <name> (<n> modules)` (paths relative to DIR, forward slashes); then
`counts: ...` (`pyz` for `Variety.exe`, `pyz_cli` for `variety-cli.exe`) and
`freeze_output: files <n>; failures <m>`. Exit 1 on any failure, else 0.
`--list OUT` writes `<path under _internal>\t<size>\t<sha256>` for each `*.dll` and `*.pyd`
under `_internal`, sorted by path.
"""

import argparse
import ast
import fnmatch
import hashlib
import importlib.metadata
import importlib.util
import os
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLONE = HERE.parents[1]
REQUIRED_EXES = ("Variety.exe", "variety-cli.exe")
QT_PLUGINS = ("platforms/qwindows.dll", "styles/qmodernwindowsstyle.dll",
              "imageformats/qgif.dll", "imageformats/qjpeg.dll", "imageformats/qsvg.dll",
              "imageformats/qtiff.dll", "imageformats/qwebp.dll", "iconengines/qsvgicon.dll")
PLUGIN_ROOT = "_internal/PySide6/plugins/"
MAGICK = ("imagemagick/magick.exe", "imagemagick/LICENSE.txt", "imagemagick/NOTICE.txt")
QT_PATTERNS = ("qt6*.dll", "pyside6*.dll", "shiboken6*.dll")
VENV_QT = ("PySide6", "shiboken6")
APP_ROOTS = ("variety", "jumble", "variety_lib")
PIN_FILE = "requirements-windows.txt"
RUNTIME_PREFIXES = ("_pyi_", "pyimod")
BUILTIN_REL = "_internal/variety/plugins/builtin"


def pyz_modules(exe):
    """Module names of the PYZ archive embedded in the PyInstaller exe."""
    from PyInstaller.archive.readers import CArchiveReader, PKG_ITEM_PYZ
    pkg = CArchiveReader(str(exe))
    names = set()
    for name, entry in pkg.toc.items():
        if entry[-1] == PKG_ITEM_PYZ:
            names |= set(pkg.open_embedded_archive(name).toc.keys())
    return names


def base_library_modules(dist):
    """Module names in `_internal/base_library.zip` (empty when absent)."""
    path = Path(dist) / "_internal" / "base_library.zip"
    if not path.is_file():
        return set()
    out = set()
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.endswith(".pyc"):
                parts = n[:-4].split("/")
                if parts[-1] == "__init__":
                    parts = parts[:-1]
                if parts:
                    out.add(".".join(parts))
    return out


def app_modules(source):
    """Dotted names of the `.py` files under the source's app roots, outside `__pycache__`."""
    source = Path(source)
    out = set()
    for root in APP_ROOTS:
        for dirpath, dirnames, filenames in os.walk(source / root):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            rel = Path(dirpath).relative_to(source).parts
            for name in filenames:
                if name.endswith(".py"):
                    stem = name[:-3]
                    out.add(".".join(rel if stem == "__init__" else rel + (stem,)))
    return out


def _pyd_modules(all_files):
    """Dotted names of the extension modules (`*.pyd`) under `_internal`."""
    out = set()
    for rel in all_files:
        if rel.startswith("_internal/") and rel.lower().endswith(".pyd"):
            parts = rel[len("_internal/"):].split("/")
            parts[-1] = parts[-1].split(".", 1)[0]
            out.add(".".join(parts))
    return out


def _imports(path):
    """Absolute imported module names of one source file (level 0)."""
    tree = ast.parse(Path(path).read_bytes(), filename=str(path))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module)
    return out


def _norm(dist_name):
    return re.sub(r"[-_.]+", "-", dist_name).lower()


def pinned_roots(source):
    """Top-level import names of the distributions pinned in `<source>/requirements-windows.txt`;
    None when the file is absent."""
    path = Path(source) / PIN_FILE
    if not path.is_file():
        return None
    pins = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "==" in line:
            pins.add(_norm(line.split("==", 1)[0].split(";", 1)[0].strip()))
    roots = set()
    for top, dists in importlib.metadata.packages_distributions().items():
        if any(_norm(d) in pins for d in dists):
            roots.add(top)
    return roots


def _check_pyz(dist, source, all_files, fails, counts):
    """[pyz_app], [plugin_import], [pyz_roots] over the PYZ of each exe of `REQUIRED_EXES`;
    each failure line names the exe."""
    plugin_imports = {}
    for rel in all_files:
        if rel.startswith(BUILTIN_REL + "/") and rel.endswith(".py"):
            short = rel[len(BUILTIN_REL) + 1:]
            try:
                plugin_imports[short] = _imports(dist / rel)
            except SyntaxError as e:
                plugin_imports[short] = e
    counts["plugin_imports"] = sum(len(v) for v in plugin_imports.values()
                                   if not isinstance(v, SyntaxError))
    pinned = pinned_roots(source)
    if pinned is None:
        fails.append("missing: <source>/" + PIN_FILE)
        pinned = set()
    allowed = set(sys.stdlib_module_names) | set(APP_ROOTS) | pinned
    app = app_modules(source)
    other = base_library_modules(dist) | _pyd_modules(all_files) | set(sys.builtin_module_names)
    for exe in REQUIRED_EXES:
        if not (dist / exe).is_file():
            continue  # reported as `missing: <exe>`
        pyz = pyz_modules(dist / exe)
        counts["pyz" if exe == REQUIRED_EXES[0] else "pyz_cli"] = len(pyz)
        for name in sorted(app - pyz):
            fails.append("missing module: %s: %s" % (exe, name))
        known = pyz | other
        for short, names in plugin_imports.items():
            if isinstance(names, SyntaxError):
                fails.append("unresolved: %s: %s: <SyntaxError %s>" % (exe, short, names.msg))
                continue
            for name in sorted(names - known):
                fails.append("unresolved: %s: %s: %s" % (exe, short, name))
        roots = {}
        for name in pyz:
            top = name.split(".", 1)[0]
            roots[top] = roots.get(top, 0) + 1
        for top in sorted(roots):
            if top in allowed or top.startswith(RUNTIME_PREFIXES):
                continue
            fails.append("unpinned root: %s: %s (%d modules)" % (exe, top, roots[top]))


def _ac10():
    spec = importlib.util.spec_from_file_location("freeze_output_ac10", HERE / "ac10_grep.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _files(root):
    """Relative paths (forward slashes) of every file under `root`, sorted."""
    root = Path(root)
    out = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            out.append((Path(dirpath) / name).relative_to(root).as_posix())
    return sorted(out)


def _copied(src_root, dist, dest_rel, skip_pycache, fails):
    """Each file under `src_root` must be byte-equal at `dist/dest_rel/<rel>`. Returns count."""
    n = 0
    for rel in _files(src_root):
        if skip_pycache and "__pycache__" in rel.split("/"):
            continue
        n += 1
        bundled = "%s/%s" % (dest_rel, rel)
        if not (dist / bundled).is_file():
            fails.append("missing: " + bundled)
        elif (dist / bundled).read_bytes() != (Path(src_root) / rel).read_bytes():
            fails.append("modified: " + bundled)
    return n


def _venv_qt(source):
    """{lower-case file name: path} of the top-level files of the venv PySide6 and shiboken6."""
    out = {}
    for folder in VENV_QT:
        base = Path(source) / ".venv" / "Lib" / "site-packages" / folder
        if base.is_dir():
            for p in base.iterdir():
                if p.is_file():
                    out.setdefault(p.name.lower(), p)
    return out


def check(dist, source):
    """(failure lines, counts dict)."""
    dist, source = Path(dist), Path(source)
    fails = []
    counts = {}
    for exe in REQUIRED_EXES:
        if not (dist / exe).is_file():
            fails.append("missing: " + exe)
    for rel in QT_PLUGINS:
        if not (dist / PLUGIN_ROOT / rel).is_file():
            fails.append("missing: " + PLUGIN_ROOT + rel)
    counts["data"] = _copied(source / "variety" / "data", dist, "_internal/variety/data",
                             False, fails)
    pos = sorted((source / "po").glob("*.po"))
    counts["locale"] = len(pos)
    for po in pos:
        rel = "_internal/variety/locale/%s/LC_MESSAGES/variety.mo" % po.stem
        if not (dist / rel).is_file():
            fails.append("missing: " + rel)
    counts["plugins_src"] = _copied(source / "variety" / "plugins" / "builtin", dist,
                                    "_internal/variety/plugins/builtin", True, fails)
    for rel in MAGICK:
        if not (dist / rel).is_file():
            fails.append("missing: " + rel)
    venv = _venv_qt(source)
    all_files = _files(dist)
    qt = 0
    for rel in all_files:
        if not rel.startswith("_internal/"):
            continue
        name = rel.rsplit("/", 1)[-1].lower()
        if not any(fnmatch.fnmatchcase(name, pat) for pat in QT_PATTERNS):
            continue
        qt += 1
        ref = venv.get(name)
        if ref is None or _sha256(dist / rel) != _sha256(ref):
            fails.append("modified: " + rel)
    counts["qt_dlls"] = qt
    path_hit = _ac10().path_hit
    fails += ["hit: " + rel for rel in all_files if path_hit(rel)]
    fails += ["extra: " + rel for rel in all_files
              if rel.startswith("_internal/variety/")
              and ("__pycache__" in rel.split("/") or rel.endswith(".pyc"))]
    _check_pyz(dist, source, all_files, fails, counts)
    counts["files"] = len(all_files)
    return fails, counts


def write_list(dist, out):
    internal = Path(dist) / "_internal"
    lines = []
    for rel in _files(internal):
        if rel.lower().endswith((".dll", ".pyd")):
            p = internal / rel
            lines.append("%s\t%d\t%s" % (rel, p.stat().st_size, _sha256(p)))
    lines.sort()
    Path(out).write_text("".join(ln + "\n" for ln in lines), encoding="utf-8")
    return len(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dist", required=True)
    ap.add_argument("--source", default=str(CLONE))
    ap.add_argument("--list", dest="list_out")
    args = ap.parse_args(argv)
    dist = Path(args.dist)
    if not dist.is_dir():
        print("missing: %s (not a folder)" % dist)
        return 1
    fails, counts = check(dist, args.source)
    for line in fails:
        print(line)
    if args.list_out:
        counts["listed"] = write_list(dist, args.list_out)
    print("counts: " + ", ".join("%s %d" % kv for kv in counts.items()))
    print("freeze_output: files %d; failures %d" % (counts["files"], len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
