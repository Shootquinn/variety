r"""Freeze-output check (TP-9.1b FOC-01; FM-1, C13, FC-27, AC-10; PLG-1).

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
  of that name in `<source>/.venv/Lib/site-packages/PySide6` or `.../shiboken6` (FC-27);
- no file whose path `ac10_grep.path_hit` reports (AC-10).

One line per failure: `missing: <path>`, `modified: <path>` or `hit: <path>` (relative to DIR,
forward slashes); then `freeze_output: files <n>; failures <m>`. Exit 1 on any failure, else 0.
`--list OUT` writes `<path under _internal>\t<size>\t<sha256>` for each `*.dll` and `*.pyd`
under `_internal`, sorted by path.
"""

import argparse
import fnmatch
import hashlib
import importlib.util
import os
import sys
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
