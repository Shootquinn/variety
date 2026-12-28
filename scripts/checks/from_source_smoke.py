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

r"""From-source smoke for the Qt shell (SM-01).

Usage: from_source_smoke.py [--no-path-fix]

1. `<python> tests\_harness\child.py -m variety --version` with cwd = the clone → exit 0
and stdout `variety <version>` (`variety_lib/varietyconfig.py`). Under `--no-path-fix` (the
SM-01 [not_importable] known-bad only) step 1 runs a bare `<python> -m variety --version` with no
`child.py`, no cwd and no `PYTHONPATH` change, so `variety` imports only from the caller's
working directory (`child.py` puts the clone first on `sys.path` in every child).
2. `child.py -c <driver>` with `VARIETY_PLATFORM=fake`, `QT_QPA_PLATFORM=offscreen`: the
driver creates the `QApplication`, arms `QTimer.singleShot(2000, QApplication.quit)` and calls
`variety.qt.app.main(["--profile", <temp profile>])` → exit 0 within 60 s and `variety.log` in
the temp profile (removed afterwards). The profile holds `.firstrun` before the start, so the
run opens no first-run dialog (`variety/core/engine.py` `start`).
Prints `step <n>: ok|FAIL <detail>` per step; exit 0 when both pass, else 1. Stdlib only.
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
STEP1_S = 30
STEP2_S = 60

DRIVER = r"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
app = QApplication([sys.argv[0], "-platform", "offscreen"])
QTimer.singleShot(2000, QApplication.quit)
import variety.qt.app
variety.qt.app.main(["--profile", sys.argv[1]])
"""


def _env():
    env = dict(os.environ, VARIETY_PLATFORM="fake", QT_QPA_PLATFORM="offscreen")
    env.pop("VARIETY_TEST_LIFT", None)
    return env


def _version():
    text = (CLONE / "variety_lib" / "varietyconfig.py").read_text(encoding="utf-8")
    return re.search(r'^__version__ = "([^"]+)"', text, re.M).group(1)


def _tail(text, n=6):
    return " | ".join(text.strip().splitlines()[-n:])


def step1(path_fix):
    try:
        if path_fix:
            r = subprocess.run([sys.executable, str(CHILD), "-m", "variety", "--version"],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", cwd=str(CLONE), env=_env(), timeout=STEP1_S)
        else:
            # SM-01 [not_importable] known-bad: bare interpreter, no child.py, no
            # cwd; `variety` resolves from the caller's working directory only.
            r = subprocess.run([sys.executable, "-m", "variety", "--version"],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=_env(), timeout=STEP1_S)
    except subprocess.TimeoutExpired:
        return False, "timeout after %d s" % STEP1_S
    version = _version()
    if r.returncode != 0:
        return False, "exit %d: %s" % (r.returncode, _tail(r.stderr or r.stdout))
    if r.stdout.strip() != "variety %s" % version:
        return False, "stdout is not 'variety %s': %r" % (version, r.stdout.strip())
    return True, r.stdout.strip()


def step2():
    with tempfile.TemporaryDirectory(prefix="variety-smoke-") as tmp:
        profile = os.path.join(tmp, "profile")
        os.makedirs(profile)
        with open(os.path.join(profile, ".firstrun"), "w", encoding="utf-8"):
            pass
        try:
            r = subprocess.run([sys.executable, str(CHILD), "-c", DRIVER, profile],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", cwd=str(CLONE), env=_env(), timeout=STEP2_S)
        except subprocess.TimeoutExpired:
            return False, "timeout after %d s" % STEP2_S
        if r.returncode != 0:
            return False, "exit %d: %s" % (r.returncode, _tail(r.stderr or r.stdout))
        if not os.path.isfile(os.path.join(profile, "variety.log")):
            return False, "no variety.log in the temp profile"
        return True, "exit 0, variety.log written"


def main(argv):
    if argv not in ([], ["--no-path-fix"]):
        print("usage: from_source_smoke.py [--no-path-fix]", file=sys.stderr)
        return 2
    ok1, detail1 = step1(path_fix=not argv)
    print("step 1: %s %s" % ("ok" if ok1 else "FAIL", detail1))
    ok2, detail2 = step2()
    print("step 2: %s %s" % ("ok" if ok2 else "FAIL", detail2))
    return 0 if ok1 and ok2 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
