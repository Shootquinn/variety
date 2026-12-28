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

r"""Windows build: PyInstaller one-folder bundle (stage 1) and Inno Setup installer (stage 2).

Usage: build.py [--stage 1|2|all] --work DIR [--iscc PATH]

Stage 1, in order:
1. refuse a `--work` folder inside the clone;
2. check `vendor\imagemagick\` for `magick.exe`, `LICENSE.txt`, `NOTICE.txt`;
3. compile each `po\<lang>.po` to `variety\locale\<lang>\LC_MESSAGES\variety.mo` with
   `msgfmt.py` (this folder; stdlib only);
4. remove `dist\Variety` (`remove_tree`; read-only entries cleared);
5. run PyInstaller in-process on `variety.spec` (this folder) with `--noconfirm --clean
   --workpath <work>\pyi_work --distpath <clone>\dist`; `TEMP` and `TMP` point to `<work>\tmp`,
   `PYINSTALLER_CONFIG_DIR` to `<work>\pyi_config` and `PATH` to `pyinstaller_path()`
   during the call and are restored after;
6. copy `vendor\imagemagick\` to `dist\Variety\imagemagick\` (the frozen lookup
   `variety/platform/windows/tools.py:50-54`).

Stage 2 (installer), in order:
1. refuse a `--work` folder inside the clone;
2. require `dist\Variety\imagemagick\` with `LICENSE.txt` and `NOTICE.txt`, and each file of
   `EXIV2_FILES` (the exiv2 notice and the exiv2 source-offer file);
3. require the ISCC executable (`--iscc`, else `default_iscc()`);
4. `run_freeze_check(<work>\binaries.txt)`: `scripts\checks\freeze_output.py --list`;
5. `run_notices_map(<same list>)`: `scripts\checks\notices_map.py`, writing
   `dist\Variety\THIRD_PARTY_NOTICES.txt` (the installer's license page and an installed file);
6. `run_iscc(argv, env)`: `[<ISCC.exe>, /DAppVersion=<app_version()>, /O<clone>\dist\installer,
   <clone>\packaging\windows\variety.iss]`, `TEMP` and `TMP` = `<work>\tmp`.
A non-zero exit of steps 4-6 is a `BuildError` naming the step and the code. `--stage all` runs
stage 1, then stage 2, and stops at the first failure.

The version comes from `variety_lib/varietyconfig.py` (`app_version()`, text read); the AppId
from `variety.iss` (`APP_ID`, text read; the GUID is written in the `.iss` only).
`BuildError` names the cause; the command prints `build error: <cause>` and exits 1. Start it
with the venv interpreter from this file.
"""

import argparse
import importlib.util
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLONE = HERE.parents[1]
MAGICK_FILES = ("magick.exe", "LICENSE.txt", "NOTICE.txt")
EXIV2_FILES = ("packaging/windows/notices/exiv2_notice.txt",
               "packaging/windows/notices/exiv2_source_offer.txt")
NOTICES_NAME = "THIRD_PARTY_NOTICES.txt"


class BuildError(Exception):
    """A build step cannot run; the message names the cause."""


def _read_app_id(iss):
    """`{<GUID>}` from the `AppId={{<GUID>}` line of the `.iss` (Inno doubles a literal `{`)."""
    try:
        text = Path(iss).read_text(encoding="utf-8-sig")
    except OSError:
        return None
    m = re.search(r"^AppId=\{(\{[0-9A-Fa-f-]+\})\s*$", text, re.M)
    return m.group(1) if m else None


APP_ID = _read_app_id(HERE / "variety.iss")


def app_version():
    """`__version__` of `variety_lib/varietyconfig.py` (text read; no import)."""
    text = (Path(CLONE) / "variety_lib" / "varietyconfig.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', text, re.M)
    if not m:
        raise BuildError("no __version__ in variety_lib/varietyconfig.py")
    return m.group(1)


def default_iscc():
    """ISCC.exe of the per-user Inno Setup 6 install."""
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"


def _clear_readonly(func, path, _exc):
    """`shutil.rmtree` handler: clear the read-only attribute and retry the failed call
    (`RemoveDirectoryW` and `DeleteFileW` refuse a read-only entry)."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(path):
    """Delete `path` and everything under it, read-only directories and files included."""
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_clear_readonly)
    else:
        shutil.rmtree(path, onerror=_clear_readonly)


def pyinstaller_path():
    """PATH for the PyInstaller call: venv Scripts, the base interpreter folder and
    its DLLs folder, System32, the Windows folder. No other folder of the caller's PATH, so no
    DLL of an unrelated program on PATH enters the bundle."""
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.pathsep.join([str(Path(sys.prefix) / "Scripts"), str(Path(sys.base_prefix)),
                            str(Path(sys.base_prefix) / "DLLs"),
                            str(Path(root) / "System32"), root])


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
        raise BuildError("work folder %s is inside the clone %s" % (work, CLONE))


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
        remove_tree(locale)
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
        remove_tree(target)
    tmp = work / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    argv = [str(Path(CLONE) / "packaging" / "windows" / "variety.spec"),
            "--noconfirm", "--clean",
            "--workpath", str(work / "pyi_work"),
            "--distpath", str(dist)]
    saved = {k: os.environ.get(k) for k in ("TEMP", "TMP", "PYINSTALLER_CONFIG_DIR", "PATH")}
    saved_tempdir = tempfile.tempdir
    os.environ["TEMP"] = os.environ["TMP"] = str(tmp)
    os.environ["PYINSTALLER_CONFIG_DIR"] = str(work / "pyi_config")
    os.environ["PATH"] = pyinstaller_path()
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


def _script(*parts):
    return [sys.executable, str(Path(CLONE).joinpath(*parts))]


def run_freeze_check(list_path):
    """`freeze_output.py` over `dist\\Variety`, writing the binary list; returns the exit code."""
    argv = _script("scripts", "checks", "freeze_output.py") + [
        "--dist", str(Path(CLONE) / "dist" / "Variety"), "--source", str(CLONE),
        "--list", str(list_path)]
    return subprocess.run(argv, cwd=str(CLONE)).returncode


def run_notices_map(list_path):
    """`notices_map.py` over the list, writing the notices file into the bundle."""
    argv = _script("scripts", "checks", "notices_map.py") + [
        "--list", str(list_path),
        "--map", str(Path(CLONE) / "packaging" / "windows" / "notices_map.csv"),
        "--bundle", str(Path(CLONE) / "dist" / "Variety"),
        "--out", str(Path(CLONE) / "dist" / "Variety" / NOTICES_NAME)]
    return subprocess.run(argv, cwd=str(CLONE)).returncode


def run_iscc(argv, env):
    """The ISCC compile; returns its exit code."""
    return subprocess.run(argv, env=env, cwd=str(CLONE)).returncode


def check_stage2_inputs():
    magick = Path(CLONE) / "dist" / "Variety" / "imagemagick"
    if not magick.is_dir():
        raise BuildError("%s absent (run stage 1)" % magick)
    for name in ("LICENSE.txt", "NOTICE.txt"):
        if not (magick / name).is_file():
            raise BuildError("%s absent" % (magick / name))
    for rel in EXIV2_FILES:
        path = Path(CLONE) / rel
        if not path.is_file():
            raise BuildError("notice file absent: %s" % path)


def stage2(work, iscc=None):
    work = Path(work).resolve()
    check_work(work)
    check_stage2_inputs()
    iscc = Path(iscc) if iscc else default_iscc()
    if not iscc.is_file():
        raise BuildError("ISCC not found: %s" % iscc)
    work.mkdir(parents=True, exist_ok=True)
    list_path = work / "binaries.txt"
    rc = run_freeze_check(list_path)
    if rc:
        raise BuildError("freeze-output check exit %d" % rc)
    rc = run_notices_map(list_path)
    if rc:
        raise BuildError("notices map exit %d" % rc)
    tmp = work / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["TEMP"] = env["TMP"] = str(tmp)
    out = Path(CLONE) / "dist" / "installer"
    argv = [str(iscc), "/DAppVersion=%s" % app_version(), "/O%s" % out,
            str(Path(CLONE) / "packaging" / "windows" / "variety.iss")]
    rc = run_iscc(argv, env)
    if rc:
        raise BuildError("ISCC exit %d" % rc)
    installer = out / ("VarietySetup-%s.exe" % app_version())
    print("stage 2: installer %s" % installer)
    return installer


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stage", default="1", choices=["1", "2", "all"])
    ap.add_argument("--work", required=True)
    ap.add_argument("--iscc")
    args = ap.parse_args(argv)
    try:
        if args.stage in ("1", "all"):
            stage1(args.work)
        if args.stage in ("2", "all"):
            stage2(args.work, args.iscc)
    except BuildError as e:
        print("build error: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
