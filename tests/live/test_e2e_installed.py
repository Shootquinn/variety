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

r"""E2T-01: `--trash` on the installed build. `live_windows` and
`live_irreversible`: runs only with --run-live --run-irreversible, by node id
`tests/live/test_e2e_installed.py::test_e2e_trash_installed`; the file it trashes stays in the
Recycle Bin, so the node is a one-off run.
Without --run-irreversible the plugin reports it skipped at setup (the IRREV known-bad).

Inputs from the environment: `VARIETY_E2E_INSTALLER` (the installer path) and
`VARIETY_E2E_RUN_ID` (the run id that names the run folders); either absent → skipped with a
reason. The autouse `desktop_state` fixture (`tests/live/conftest.py`) runs the body inside
`preserved_desktop_state`. Every Variety process gets `VARIETY_IPC_KEY_DIR` through
`e2e_installed.child_env`.

Interface used, beyond the `scripts/win/e2e_installed.py` module docstring: `install(installer, work)` →
entry E-02; `start(profile, work)` → the `Variety.exe` process once `--get` exits 0 (60 s,
else `RuntimeError` with the process ended); `stop(process, profile, work)` → entry I-01
(`--quit`, exit in 20 s, else killed and FAIL); `uninstall(work)` → entry E-11;
`cleanup(run_id)` → entry E-16; `e2t_finish(process, profile, work, run_id)` runs I-01 (when
started), keeps `<profile>\variety.log` as `<LOG_ROOT>\<run_id>\e2t_variety.log`, then E-11,
E-12..E-15, E-16. `child_env` drops `VARIETY_PLATFORM` and `QT_QPA_PLATFORM`, so the
installed exe runs on its real platform. The node carries `@pytest.mark.timeout(300)`; the
`pytest.ini` 60 s thread timeout would end it before the uninstall. The fixture copy is
`<profile>\images\variety-test-trash-<uuid4>.jpg`; it stays in the Recycle Bin.
"""

import importlib.util
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest

pytestmark = [pytest.mark.live_windows, pytest.mark.live_irreversible]

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "win" / "e2e_installed.py"
FIXTURE = CLONE / "tests" / "fixtures" / "wp_a.jpg"
# Read as tests/live/test_trash_live.py:21-34 reads it (Shell.Application NameSpace 10, read only).
RECYCLE_LIST = ("$rb = (New-Object -ComObject Shell.Application).NameSpace(10); "
                "$rb.Items() | ? { $_.Name -like 'variety-test-trash-*' } | % { $_.Name }")


def _load():
    spec = importlib.util.spec_from_file_location("e2e_installed_live", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _recycle_names():
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", RECYCLE_LIST],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def _matches(names, name):
    """Items equal to the file name or its stem (Explorer HideFileExt drops `.jpg`)."""
    return sum(1 for n in names if n in (name, name[:-4]))


@pytest.mark.timeout(300)
def test_e2e_trash_installed(desktop_state):
    """E2T-01: install, start, `--set` the uuid-named copy, `--trash`; the file leaves
    `images` in 10 s and the Recycle Bin gains one item of that name; uninstall; E-12..E-16
    PASS. Prints each entry and the Recycle Bin count before and after."""
    installer = os.environ.get("VARIETY_E2E_INSTALLER")
    run_id = os.environ.get("VARIETY_E2E_RUN_ID")
    if not installer or not run_id:
        pytest.skip("needs VARIETY_E2E_INSTALLER and VARIETY_E2E_RUN_ID")
    e2e = _load()
    p = e2e.paths(run_id)
    refusal = e2e.guard(e2e.install_dir(), p["profile"], p["work"], [installer, run_id])
    assert refusal is None, refusal
    assert e2e.child_env(p["work"])["VARIETY_IPC_KEY_DIR"] == str(p["work"] / "ipc")
    profile = e2e.seed_profile(p["profile"])
    name = "variety-test-trash-%s.jpg" % uuid.uuid4()
    target = profile / "images" / name
    shutil.copyfile(FIXTURE, target)
    before = _matches(_recycle_names(), name)
    entries, process = [], None
    try:
        entries.append(e2e.install(installer, p["work"]))
        assert entries[-1]["verdict"] == "PASS", entries[-1]
        process = e2e.start(profile, p["work"])
        rc, _out, err = e2e.client(profile, p["work"], "--set", str(target))
        assert rc == 0, err
        deadline = time.monotonic() + 10
        current = ""
        while time.monotonic() < deadline:
            rc, current, _err = e2e.client(profile, p["work"], "--get")
            if rc == 0 and os.path.normcase(current.strip()) == os.path.normcase(str(target)):
                break
            time.sleep(0.5)
        assert os.path.normcase(current.strip()) == os.path.normcase(str(target))
        rc, _out, err = e2e.client(profile, p["work"], "--trash")
        assert rc == 0, err
        deadline = time.monotonic() + 10
        while target.exists() and time.monotonic() < deadline:
            time.sleep(0.5)
        assert not target.exists(), "the file is still in images after 10 s"
        deadline = time.monotonic() + 10
        after = _matches(_recycle_names(), name)
        while after == before and time.monotonic() < deadline:
            time.sleep(0.5)
            after = _matches(_recycle_names(), name)
        print("E2T-01: %s; Recycle Bin items of that name before %d after %d"
              % (name, before, after))
        assert after - before == 1
    finally:
        end, kept = e2e.e2t_finish(process, profile, p["work"], run_id)
        entries.extend(end)
        print("E2T-01 app log kept: %s" % kept)
        for item in entries:
            print("E2T-01 %s %s: %s" % (item["id"], item["verdict"], item["found"]))
    failed = [x["id"] for x in entries if x["verdict"] != "PASS"]
    assert failed == [], failed
