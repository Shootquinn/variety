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

"""Development environment checks 1..7: venv, pip check, Qt, ImageMagick, pytest, metadata, wheels.

Stdlib only; runs on the bare host interpreter (``py -3.14``). Every
interpreter-dependent check runs against ``--python <target>`` in a ``-I``
subprocess (check 2 is the one exception: it runs without ``-I`` so that a
PYTHONPATH control can reach ``pip check``).

    py -3.14 scripts\\env\\check_env.py --python .venv\\Scripts\\python.exe
    py -3.14 scripts\\env\\check_env.py --python <target> --probe   (network; wheel probe)

Output: one line per check, ``CHECK <n> <name>: OK|FAIL <reason>``; check 7
informational differences print ``NOTE``. Exit code = number of FAILs.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
DEFAULT_DECISIONS = CLONE / "scripts" / "env" / "env_decisions.json"
DEFAULT_MAGICK_DIR = CLONE / "vendor" / "imagemagick"
DEFAULT_PROBE_LOG = CLONE / "vendor" / "_probe" / "probe.json"
PROBE_DEST = CLONE / "vendor" / "_probe" / "wheels"
TEST_JPG = CLONE / "tests" / "test.jpg"
VENV_DIR = CLONE / ".venv"
EXIFTOOL = CLONE / "vendor" / "exiftool" / "exiftool.exe"

TIMEOUT = 120

# Wheel probe list. Value = expected result.
PROBE_REQUIRED = {
    "pyinstaller": "wheel",
    "setuptools-gettext": "wheel",
    "winrt-runtime": "wheel",
    "winrt-Windows.System.UserProfile": "wheel",
    "winrt-Windows.Storage": "wheel",
}
PROBE_INFORMATIONAL = {
    "nuitka": "no-wheel",  # sdist only on PyPI
    "pyexiv2": "wheel",  # backend candidate
    "defusedxml": "wheel",  # Pillow getxmp() backend candidate
}
PROBE_LIST = list(PROBE_REQUIRED) + list(PROBE_INFORMATIONAL)

# Metadata backends (Open Question (e)); value = pip package the probe must
# show as a wheel when that backend is chosen, or None (not a pip package).
BACKENDS = {"pyexiv2": "pyexiv2", "pillow": "defusedxml", "exiftool": None}

EXPECTED_SOURCE_NAME = "a"


def run(argv, env=None, timeout=TIMEOUT):
    """Run argv; return (returncode, stdout, stderr). Never raises on failure."""
    try:
        p = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout,
        )
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError as e:
        return -1, "", "not found: %s" % e
    except subprocess.TimeoutExpired:
        return -2, "", "timeout after %ss" % timeout
    except OSError as e:
        return -3, "", "OSError: %s" % e


def target_argv(args, *rest):
    flags = ["-I"]
    if args.no_site:
        flags.append("-S")
    return [args.python, *flags, *rest]


def run_target_code(args, code, *code_args):
    """Run code in the target (-I [-S]); expect one JSON object on stdout."""
    rc, out, err = run(target_argv(args, "-c", code, *code_args))
    if rc != 0:
        return None, "target exit %s: %s" % (rc, last_line(err or out))
    try:
        return json.loads(out.strip().splitlines()[-1]), None
    except (ValueError, IndexError):
        return None, "unparseable target output: %r" % out[-200:]


def last_line(text):
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1].strip() if lines else "(no output)"


def same_path(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def load_decisions(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict):
        raise ValueError("decisions file is not a JSON object")
    return d


# ---------------------------------------------------------------- checks


def check_1_venv_version(args, decisions):
    code = (
        "import json,sys,os;"
        "print(json.dumps({'version':list(sys.version_info[:3]),'raw':sys.version,"
        "'prefix':sys.prefix,'base_prefix':sys.base_prefix,"
        "'prefix_real':os.path.realpath(sys.prefix)}))"
    )
    info, err = run_target_code(args, code)
    if info is None:
        return False, err
    got = ".".join(str(x) for x in info["version"])
    detail = "version %s; prefix %s; base_prefix %s" % (got, info["prefix"], info["base_prefix"])
    reasons = []
    want = decisions.get("python_version")
    if not want:
        reasons.append("python_version not recorded in decisions file")
    elif got != want:
        reasons.append("version %s != recorded %s" % (got, want))
    if same_path(info["prefix"], info["base_prefix"]):
        reasons.append("not a venv (sys.prefix == sys.base_prefix)")
    if not same_path(info["prefix_real"], os.path.realpath(VENV_DIR)):
        reasons.append("sys.prefix is not %s" % VENV_DIR)
    if reasons:
        return False, "; ".join(reasons) + " [" + detail + "]"
    return True, detail


def check_2_pip_check(args, decisions):
    # Exception to -I: PYTHONPATH must apply (planted control K2).
    argv = [args.python] + (["-S"] if args.no_site else []) + ["-m", "pip", "check"]
    rc, out, err = run(argv)
    msg = last_line(out if out.strip() else err)
    # An ambient PYTHONPATH reaches pip check; tag the line so a clean run can be
    # told from one with PYTHONPATH set.
    pp = os.environ.get("PYTHONPATH", "")
    tag = " [PYTHONPATH=%s]" % pp if pp else ""
    if rc == 0:
        return True, msg + tag
    return False, "pip check exit %s: %s%s" % (
        rc, " | ".join((out or err).strip().splitlines()[:5]), tag)


def check_3_qt(args, decisions):
    code = (
        "import json\n"
        "r={}\n"
        "try:\n"
        "    import PySide6.QtWidgets, PySide6\n"
        "    r['qt']=PySide6.__version__\n"
        "except Exception as e:\n"
        "    r['qt_error']=type(e).__name__+': '+str(e)\n"
        "import importlib.metadata as m\n"
        "try:\n"
        "    r['addons']=m.distribution('PySide6_Addons').version\n"
        "except m.PackageNotFoundError:\n"
        "    r['addons']=None\n"
        "print(json.dumps(r))\n"
    )
    info, err = run_target_code(args, code)
    if info is None:
        return False, err
    reasons = []
    if "qt_error" in info:
        reasons.append("import PySide6.QtWidgets failed: %s" % info["qt_error"])
    if info.get("addons"):
        reasons.append("PySide6_Addons %s is installed (the project uses Essentials only)"
                       % info["addons"])
    if reasons:
        return False, "; ".join(reasons)
    return True, "PySide6 %s; PySide6_Addons absent" % info["qt"]


def check_4_magick(args, decisions):
    d = Path(args.magick_dir)
    exe = d / "magick.exe"
    reasons = []
    first = ""
    if not d.is_dir():
        return False, "magick dir absent: %s" % d
    if not exe.is_file():
        reasons.append("magick.exe absent in %s" % d)
    else:
        rc, out, err = run([str(exe), "-version"], timeout=30)
        first = (out.strip().splitlines() or [""])[0]
        if rc != 0:
            reasons.append("magick -version exit %s: %s" % (rc, last_line(err or out)))
        elif "Version: ImageMagick 7." not in out:
            reasons.append("unexpected -version output: %r" % first)
    names = {p.name.lower() for p in d.iterdir() if p.is_file()}
    for req in ("license", "notice"):
        if req not in names and req + ".txt" not in names:
            reasons.append("%s file missing" % req.upper())
    if reasons:
        return False, "; ".join(reasons)
    return True, first


def check_5_pytest(args, decisions):
    code = (
        "import json\n"
        "r={}\n"
        "for n in ('pytest','pytest_timeout'):\n"
        "    try:\n"
        "        mod=__import__(n)\n"
        "        import importlib.metadata as m\n"
        "        r[n]=getattr(mod,'__version__',None) or m.version(n.replace('_','-'))\n"
        "    except Exception as e:\n"
        "        r[n+'_error']=type(e).__name__+': '+str(e)\n"
        "print(json.dumps(r))\n"
    )
    info, err = run_target_code(args, code)
    if info is None:
        return False, err
    errs = [info[k] for k in ("pytest_error", "pytest_timeout_error") if k in info]
    if errs:
        return False, "; ".join(errs)
    return True, "pytest %s, pytest_timeout %s" % (info["pytest"], info["pytest_timeout"])


def _find_key(obj, key):
    """Depth-first search for key in nested dict/list (Pillow getxmp output)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key or k.endswith(":" + key):
                return v
            found = _find_key(v, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_key(v, key)
            if found is not None:
                return found
    return None


PYEXIV2_CODE = (
    "import json,sys\n"
    "import pyexiv2\n"
    "img=pyexiv2.Image(sys.argv[1])\n"
    "try:\n"
    "    v=img.read_xmp().get('Xmp.variety.sourceName')\n"
    "finally:\n"
    "    img.close()\n"
    "print(json.dumps({'value':v}))\n"
)

PILLOW_CODE = (
    "import json,sys\n"
    "from PIL import Image\n"
    "with Image.open(sys.argv[1]) as im:\n"
    "    x=im.getxmp()\n"
    "print(json.dumps({'xmp':x}, default=str))\n"
)


def check_6_metadata(args, decisions):
    backend = decisions.get("metadata_backend")
    if not backend:
        return False, "backend undecided (metadata_backend is null)"
    if backend not in BACKENDS:
        return False, "unknown backend %r (expected one of %s)" % (backend, sorted(BACKENDS))
    if not TEST_JPG.is_file():
        return False, "fixture missing: %s" % TEST_JPG
    if backend == "pyexiv2":
        info, err = run_target_code(args, PYEXIV2_CODE, str(TEST_JPG))
        if info is None:
            return False, "pyexiv2: " + err
        value = info.get("value")
    elif backend == "pillow":
        info, err = run_target_code(args, PILLOW_CODE, str(TEST_JPG))
        if info is None:
            return False, "pillow: " + err
        if not info.get("xmp"):
            return False, "pillow: getxmp() returned nothing (defusedxml missing?)"
        value = _find_key(info["xmp"], "sourceName")
    else:  # exiftool, by explicit path
        if not EXIFTOOL.is_file():
            return False, "exiftool absent: %s" % EXIFTOOL
        rc, out, err = run([str(EXIFTOOL), "-j", "-XMP:all", str(TEST_JPG)], timeout=30)
        if rc != 0:
            return False, "exiftool exit %s: %s" % (rc, last_line(err or out))
        try:
            value = _find_key(json.loads(out), "SourceName")
        except ValueError:
            return False, "exiftool: unparseable JSON"
    if value != EXPECTED_SOURCE_NAME:
        return False, "%s read Xmp.variety.sourceName=%r, expected %r" % (
            backend,
            value,
            EXPECTED_SOURCE_NAME,
        )
    return True, "%s read Xmp.variety.sourceName=%r" % (backend, value)


def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def check_7_probe(args, decisions):
    path = Path(args.probe_log)
    if not path.is_file():
        return False, "probe log absent: %s" % path, []
    try:
        with open(path, encoding="utf-8") as f:
            log = json.load(f)
        entries = {_norm(e["package"]): e for e in log["results"]}
    except (ValueError, KeyError, TypeError) as e:
        return False, "probe log malformed: %s" % e, []
    reasons, notes = [], []
    backend = decisions.get("metadata_backend")
    required = dict(PROBE_REQUIRED)
    if backend in BACKENDS and BACKENDS[backend]:
        required[BACKENDS[backend]] = "wheel"
    for pkg in PROBE_LIST:
        e = entries.get(_norm(pkg))
        if e is None:
            reasons.append("no entry for %s" % pkg)
            continue
        res = e.get("result")
        if res not in ("wheel", "no-wheel"):
            reasons.append("%s: bad result %r" % (pkg, res))
            continue
        if res == "wheel" and not e.get("file"):
            reasons.append("%s: wheel without file name" % pkg)
            continue
        if pkg in required:
            if res != "wheel":
                reasons.append("%s required, probe says %s" % (pkg, res))
        else:
            expected = PROBE_INFORMATIONAL.get(pkg)
            if res != expected:
                notes.append("%s: %s (expected %s; informational)" % (pkg, res, expected))
    if reasons:
        return False, "; ".join(reasons), notes
    n_wheel = sum(1 for e in entries.values() if e.get("result") == "wheel")
    return True, "%d entries, %d wheels; required all wheel" % (len(PROBE_LIST), n_wheel), notes


CHECKS = [
    (1, "venv-python-version", check_1_venv_version),
    (2, "pip-check", check_2_pip_check),
    (3, "qt-essentials", check_3_qt),
    (4, "imagemagick", check_4_magick),
    (5, "pytest", check_5_pytest),
    (6, "metadata-backend", check_6_metadata),
    (7, "wheel-probe", check_7_probe),
]


# ---------------------------------------------------------------- probe


NO_DIST = re.compile(r"(No matching distribution found for [^\r\n]*|"
                     r"Could not find a version that satisfies the requirement [^\r\n]*)")


def index_reachable(args):
    """True if the index answers for a package that always exists (pip).

    pip prints the same "No matching distribution" text for an unreachable
    index as for a missing wheel, so no-wheel also
    needs positive evidence that the index responded.
    """
    rc, out, err = run([args.python, "-I", "-m", "pip", "index", "versions", "pip",
                        "--no-cache-dir", "--disable-pip-version-check"], timeout=300)
    return rc == 0 and "Available versions:" in out, last_line(err or out)


def run_probe(args):
    """pip download --only-binary=:all: for each package; write the probe log."""
    PROBE_DEST.mkdir(parents=True, exist_ok=True)
    results = []
    index = None  # (ok, detail), measured on the first no-matching-distribution
    saved = re.compile(r"(?:Saved|File was already downloaded)\s+(.+?\.whl)\s*$", re.M)
    for pkg in PROBE_LIST:
        argv = [
            args.python, "-I", "-m", "pip", "download", "--only-binary=:all:",
            "--no-deps", "--no-cache-dir", "--dest", str(PROBE_DEST), pkg,
        ]
        rc, out, err = run(argv, timeout=600)
        m = saved.search(out)
        nd = NO_DIST.search(out + "\n" + err)
        if rc == 0 and m:
            results.append({"package": pkg, "result": "wheel", "file": Path(m.group(1)).name})
        elif rc != 0 and nd:
            # no-wheel only on pip's own "no matching distribution",
            # with the index shown reachable.
            if index is None:
                index = index_reachable(args)
            if index[0]:
                results.append({"package": pkg, "result": "no-wheel", "file": None,
                                "pip_exit": rc, "detail": nd.group(0).strip()})
            else:
                results.append({"package": pkg, "result": "error", "file": None,
                                "pip_exit": rc,
                                "detail": "index unreachable (pip index versions pip: %s); %s"
                                % (index[1], nd.group(0).strip())})
                index = None  # re-measure for the next package
        else:
            results.append({"package": pkg, "result": "error", "file": None,
                            "pip_exit": rc, "detail": last_line(err or out)})
        print("PROBE %s: %s %s" % (pkg, results[-1]["result"], results[-1]["file"] or ""))
    log_path = Path(args.probe_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    rc, ver, _ = run([args.python, "-I", "-c", "import sys;print(sys.version)"])
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump({"target": args.python, "target_version": ver.strip(), "results": results},
                  f, indent=2)
    print("probe log written: %s" % log_path)
    return 0


# ---------------------------------------------------------------- main


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--python", required=True, help="target interpreter (python.exe)")
    ap.add_argument("--decisions", default=str(DEFAULT_DECISIONS))
    ap.add_argument("--magick-dir", default=str(DEFAULT_MAGICK_DIR))
    ap.add_argument("--probe-log", default=str(DEFAULT_PROBE_LOG))
    ap.add_argument("--json", help="write per-check results to this file")
    ap.add_argument("--probe", action="store_true", help="run the wheel probe (network)")
    ap.add_argument("--no-site", action="store_true",
                    help="add -S to target runs (control: hides site-packages)")
    args = ap.parse_args(argv)
    args.python = os.path.abspath(args.python)  # checks start it from other folders

    if args.probe:
        return run_probe(args)

    try:
        decisions = load_decisions(args.decisions)
    except (OSError, ValueError) as e:
        print("decisions file unreadable: %s: %s" % (args.decisions, e))
        decisions = {}

    print("target: %s%s" % (args.python, " (-S)" if args.no_site else ""))
    results, fails = [], 0
    for n, name, fn in CHECKS:
        try:
            out = fn(args, decisions)
        except Exception as e:  # a crashing check is a FAIL, never a pass
            out = (False, "check raised %s: %s" % (type(e).__name__, e))
        ok, reason = out[0], out[1]
        notes = out[2] if len(out) > 2 else []
        fails += not ok
        print("CHECK %d %s: %s %s" % (n, name, "OK" if ok else "FAIL", reason))
        for note in notes:
            print("NOTE %d %s: %s" % (n, name, note))
        results.append({"check": n, "name": name, "ok": ok, "reason": reason, "notes": notes})
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"target": args.python, "no_site": args.no_site, "fails": fails,
                       "results": results}, f, indent=2)
    return fails


if __name__ == "__main__":
    sys.exit(main())
