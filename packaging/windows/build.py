r"""Windows build (TP-9.1b BS-01; D9-2, D9-4, D9-5; harness rules BLD-1, TMP-1, TMP-2).

Usage: build.py [--stage 1] --work DIR

Stage 1, in order:
1. refuse a `--work` folder inside the clone (BLD-1);
2. check `vendor\imagemagick\` for `magick.exe`, `LICENSE.txt`, `NOTICE.txt`;
3. compile each `po\<lang>.po` to `variety\locale\<lang>\LC_MESSAGES\variety.mo` with
   `msgfmt.py` (this folder; stdlib only);
4. remove `dist\Variety`;
5. run PyInstaller in-process on `variety.spec` (this folder) with `--noconfirm --clean
   --workpath <work>\pyi_work --distpath <clone>\dist`; `TEMP` and `TMP` point to `<work>\tmp`
   and `PYINSTALLER_CONFIG_DIR` to `<work>\pyi_config` during the call and are restored after;
6. copy `vendor\imagemagick\` to `dist\Variety\imagemagick\` (the frozen lookup
   `variety/platform/windows/tools.py:50-54`).

`BuildError` names the cause; the command prints `build error: <cause>` and exits 1. Stage 2
(installer) lands with `[9.2]`. Start it with the venv interpreter from this file.
"""

import argparse
import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLONE = HERE.parents[1]
MAGICK_FILES = ("magick.exe", "LICENSE.txt", "NOTICE.txt")


class BuildError(Exception):
    """A build step cannot run; the message names the cause."""


def run_pyinstaller(argv):
    """The one PyInstaller call, in this process."""
    import PyInstaller.__main__

    PyInstaller.__main__.run(argv)


def _msgfmt():
    spec = importlib.util.spec_from_file_location("variety_build_msgfmt", HERE / "msgfmt.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _inside(path, root):
    return Path(path).resolve().is_relative_to(Path(root).resolve())


def check_work(work):
    if _inside(work, CLONE):
        raise BuildError("work folder %s is inside the clone %s (BLD-1)" % (work, CLONE))


def check_magick():
    src = Path(CLONE) / "vendor" / "imagemagick"
    missing = [name for name in MAGICK_FILES if not (src / name).is_file()]
    if missing:
        raise BuildError("vendor\\imagemagick lacks %s (%s)" % (", ".join(missing), src))
    return src


def compile_catalogs():
    """`po\\*.po` → `variety\\locale\\<lang>\\LC_MESSAGES\\variety.mo`; returns the count."""
    msgfmt = _msgfmt()
    locale = Path(CLONE) / "variety" / "locale"
    if locale.exists():
        shutil.rmtree(locale)
    files = sorted((Path(CLONE) / "po").glob("*.po"))
    for po in files:
        n = msgfmt.compile_po(po, locale / po.stem / "LC_MESSAGES" / "variety.mo")
        print("catalog %s: %d messages" % (po.stem, n))
    return len(files)


def freeze(work):
    work = Path(work)
    dist = Path(CLONE) / "dist"
    target = dist / "Variety"
    if target.exists():
        shutil.rmtree(target)
    tmp = work / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    argv = [str(Path(CLONE) / "packaging" / "windows" / "variety.spec"),
            "--noconfirm", "--clean",
            "--workpath", str(work / "pyi_work"),
            "--distpath", str(dist)]
    saved = {k: os.environ.get(k) for k in ("TEMP", "TMP", "PYINSTALLER_CONFIG_DIR")}
    saved_tempdir = tempfile.tempdir
    os.environ["TEMP"] = os.environ["TMP"] = str(tmp)
    os.environ["PYINSTALLER_CONFIG_DIR"] = str(work / "pyi_config")
    tempfile.tempdir = None
    try:
        run_pyinstaller(argv)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        tempfile.tempdir = saved_tempdir
    if not target.is_dir():
        raise BuildError("PyInstaller left no %s" % target)
    return target


def copy_magick(src, target):
    dest = Path(target) / "imagemagick"
    shutil.copytree(src, dest)
    missing = [name for name in MAGICK_FILES if not (dest / name).is_file()]
    if missing:
        raise BuildError("%s lacks %s after the copy" % (dest, ", ".join(missing)))
    return dest


def stage1(work):
    work = Path(work).resolve()
    check_work(work)
    src = check_magick()
    n = compile_catalogs()
    target = freeze(work)
    copy_magick(src, target)
    print("stage 1: catalogs %d; bundle %s" % (n, target))
    return target


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stage", default="1", choices=["1"])
    ap.add_argument("--work", required=True)
    args = ap.parse_args(argv)
    try:
        stage1(args.work)
    except BuildError as e:
        print("build error: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
