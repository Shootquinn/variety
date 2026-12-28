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

r"""NET run with the `C:\tmp\variety` capture and clean; the upstream test bodies stay unedited.

Usage: net_run.py --work DIR [--root DIR]

`tests/TestDownloader.py:40-41` sets `target_folder = "/tmp/variety/<class>"`, which lands at
`<drive>\tmp\variety`, and `tests/TestWallhavenDownloader.py:42` opens
`tempfile.TemporaryDirectory()`. The script refuses (exit 2, `refused:`) when
`<root>\tmp\variety` exists before; runs `pytest_argv(work)` from the clone root with `TEMP` and
`TMP` = `<work>\tmp`; then removes `<root>\tmp\variety`, and `<root>\tmp` when this run created
it and it is empty. Exit: the child's code, or 1 with a `left:` line per folder that remains.
The interface is in `tests/checks/test_net_run.py` (docstring).
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]


def pytest_argv(work):
    return [sys.executable, "-m", "pytest", "tests\\TestWallhavenDownloader.py", "-m", "network",
            "--run-network", "-rA", "--basetemp", str(Path(work) / "bt")]


def run_pytest(argv, env, cwd):
    return subprocess.run([str(a) for a in argv], env=env, cwd=str(cwd),
                          stdin=subprocess.DEVNULL).returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--work", required=True)
    ap.add_argument("--root", default="C:\\")
    args = ap.parse_args(argv)
    work = Path(args.work)
    tmp = Path(args.root) / "tmp"
    capture = tmp / "variety"
    if capture.exists():
        print("refused: %s exists before the run" % capture)
        return 2
    tmp_created = not tmp.exists()
    (work / "tmp").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["TEMP"] = env["TMP"] = str(work / "tmp")
    print("net_run: %s; capture %s (tmp created by this run: %s)"
          % (" ".join(pytest_argv(work)), capture, tmp_created))
    sys.stdout.flush()
    rc = run_pytest(pytest_argv(work), env, CLONE)
    print("net_run: child exit %s; capture present after the run: %s" % (rc, capture.exists()))
    if capture.exists():
        files = sorted(str(p.relative_to(capture)) for p in capture.rglob("*") if p.is_file())
        print("net_run: capture files %d: %s" % (len(files), ", ".join(files[:20])))
        shutil.rmtree(capture, ignore_errors=True)
    if tmp_created and tmp.is_dir() and not any(tmp.iterdir()):
        tmp.rmdir()
    left = [p for p in ([capture] + ([tmp] if tmp_created else [])) if p.exists()]
    for p in left:
        print("left: %s" % p)
    print("net_run: %s exists %s; %s exists %s" % (capture, capture.exists(), tmp, tmp.exists()))
    return 1 if left else rc


if __name__ == "__main__":
    sys.exit(main())
