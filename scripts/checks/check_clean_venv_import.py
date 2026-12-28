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

r"""Clean-venv import check: the Core boundary imports without a toolkit. Stdlib only.

Usage: check_clean_venv_import.py [--requirements PATH] [--wheelhouse DIR] [--extra-import MOD]...

1. Refuses a requirements file naming pygobject, pycairo, dbus-python, PySide6*, shiboken6
   or winrt* (exit 1, `refused: <name>`), before any install.
2. Wheelhouse (default vendor\wheelhouse) missing or holding no wheel: exit 2 with
   `wheelhouse missing: <dir>` and the `pip download` line for a fresh clone.
3. Creates a transient venv in a temp dir (deleted at exit), runs
   `pip install --no-index --find-links <wheelhouse> -r <requirements>` and `pip check`.
4. In the venv's `python -I`, with VARIETY_PLATFORM=fake, imports every Core-boundary module
   (`boundary_modules()` from the sibling core_boundary.py; QuoteWriter and helpers are not
   on the list) and each --extra-import. Exit 1 on: a module that fails to import outside
   `KNOWN_IMPORT_FAILURES`; a known failure that imports (`known failure now imports: <m>`)
   or fails with anything but an ImportError; a toolkit or winrt root in sys.modules;
   a platform other than FakePlatform; an install or `pip check` failure. Else exit 0.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_boundary import CLONE, KNOWN_IMPORT_FAILURES, boundary_modules  # sibling module

FORBIDDEN = ("pygobject", "pycairo", "dbus-python")
FORBIDDEN_PREFIX = ("pyside6", "shiboken6", "winrt")
ROOTS = ("gi", "dbus", "cairo", "PySide6", "shiboken6", "winrt")

_PROBE = r'''
import importlib, json, sys
sys.path.insert(0, sys.argv[1])
mods = json.loads(sys.argv[2])
failed = {}
for m in mods:
    try:
        importlib.import_module(m)
    except BaseException as e:
        failed[m] = "%s: %s" % (type(e).__name__, e)
roots = json.loads(sys.argv[3])
found = sorted({k.split(".")[0] for k in sys.modules if k.split(".")[0] in roots})
platform = None
if "variety.platform" in sys.modules:
    from variety.platform import get_platform
    platform = type(get_platform()).__name__
print(json.dumps({"failed": failed, "found": found, "platform": platform,
                  "windows_backend": "variety.platform.windows" in sys.modules}))
'''


def requirement_names(path):
    names = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.append(re.split(r"[\s<>=!~;\[]", line, maxsplit=1)[0].lower())
    return names


def _run(cmd, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--requirements", default=str(CLONE / "requirements-core.txt"))
    ap.add_argument("--wheelhouse", default=str(CLONE / "vendor" / "wheelhouse"))
    ap.add_argument("--extra-import", action="append", default=[], metavar="MOD")
    a = ap.parse_args(argv)

    refused = [n for n in requirement_names(a.requirements)
               if n in FORBIDDEN or n.startswith(FORBIDDEN_PREFIX)]
    if refused:
        for n in refused:
            print("refused: %s (%s)" % (n, a.requirements))
        return 1

    wheelhouse = Path(a.wheelhouse)
    if not wheelhouse.is_dir() or not any(wheelhouse.glob("*.whl")):
        print("wheelhouse missing: %s" % a.wheelhouse)
        print("fresh clone: py -m pip download -r requirements-core.txt -d vendor\\wheelhouse"
              " --only-binary :all:")
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="variety_clean_venv_"))
    try:
        print("transient venv: %s" % tmp, flush=True)
        venv.EnvBuilder(with_pip=True, clear=True).create(tmp)
        vpy = tmp / "Scripts" / "python.exe"
        if not vpy.is_file():
            vpy = tmp / "bin" / "python"
        env = dict(os.environ, PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1",
                   PIP_CONFIG_FILE=os.devnull, PYTHONNOUSERSITE="1")
        env.pop("PYTHONPATH", None)
        r = _run([vpy, "-m", "pip", "install", "--no-index", "--find-links", str(wheelhouse),
                  "-r", a.requirements], env=env)
        print(r.stdout[-3000:], r.stderr[-3000:])
        if r.returncode != 0:
            print("FAIL: pip install exit %d" % r.returncode)
            return 1
        r = _run([vpy, "-m", "pip", "check"], env=env)
        print(r.stdout.strip(), r.stderr.strip())
        if r.returncode != 0:
            print("FAIL: pip check exit %d" % r.returncode)
            return 1
        r = _run([vpy, "-m", "pip", "list", "--format=freeze"], env=env)
        print("venv packages:", " ".join(r.stdout.split()))

        mods = list(boundary_modules()) + list(a.extra_import)
        r = _run([vpy, "-I", "-c", _PROBE, str(CLONE), json.dumps(mods), json.dumps(ROOTS)],
                 env=dict(env, VARIETY_PLATFORM="fake"), timeout=600)
        if r.returncode != 0:
            print("FAIL: import probe exit %d\n%s" % (r.returncode, r.stderr[-3000:]))
            return 1
        out = json.loads(r.stdout.strip().splitlines()[-1])
        failed = out["failed"]
        problems = []
        for m, err in sorted(failed.items()):
            if m not in KNOWN_IMPORT_FAILURES:
                problems.append("import failed: %s: %s" % (m, err))
            elif not err.startswith("ImportError"):
                problems.append("known failure %s failed otherwise: %s" % (m, err))
        for m in sorted(KNOWN_IMPORT_FAILURES):
            if m in mods and m not in failed:
                problems.append("known failure now imports: %s" % m)
        if out["found"]:
            problems.append("forbidden roots in sys.modules: %s" % out["found"])
        if out["platform"] != "FakePlatform" or out["windows_backend"]:
            problems.append("platform %s, windows backend %s"
                            % (out["platform"], out["windows_backend"]))
        print("imported %d of %d module(s); known failures %d"
              % (len(mods) - len(failed), len(mods), len(set(failed) & set(KNOWN_IMPORT_FAILURES))))
        for p in problems:
            print("FAIL: " + p)
        if not problems:
            print("OK: clean venv imports the core and the Core-boundary list")
        return 1 if problems else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        print("transient venv removed: %s" % (not tmp.exists()))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
