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

r"""LI-01: live IPC round trip against the headless host (profile of LC-01). Live:
`--run-live` only; every case runs inside `preserved_desktop_state` (autouse `desktop_state`, tests/live/conftest.py).

Each case starts its own host, `child.py -m variety.headless --profile <tmp>` on the real
WindowsPlatform, under the lift token the plugin issues to this `live_windows` item (GS-05), so
the host child can set the wallpaper. The profile is LC-01's (`live_variety.conf`, `.firstrun`,
`.version`; one folder source holding a copy of `tests/fixtures/wp_a.jpg`).
`VARIETY_IPC_KEY_DIR` = `tmp_path`, so the run writes nothing under `%LOCALAPPDATA%`. Clients
are second `child.py -m variety.headless --profile <tmp> <args>` processes. Each case ends
with `--quit` and waits for the host to exit.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.live_windows

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
WP_A = CLONE / "tests" / "fixtures" / "wp_a.jpg"
HOST_EXIT_S = 20
CLIENT_S = 30


class _Host:
    def __init__(self, tmp_path):
        from tests.live._profile import make_live_profile

        assert CHILD.is_file(), CHILD
        assert os.environ.get("VARIETY_TEST_LIFT"), "no lift token: run under --run-live"
        self.images = tmp_path / "images"
        self.images.mkdir()
        shutil.copyfile(WP_A, self.images / "wp_a.jpg")
        self.profile = make_live_profile(tmp_path, self.images)
        self.env = dict(os.environ, VARIETY_IPC_KEY_DIR=str(tmp_path), PYTHONPATH=str(CLONE))
        self.env.pop("VARIETY_PLATFORM", None)
        self.log = tmp_path / "host.log"
        self._log_f = open(self.log, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, str(CHILD), "-m", "variety.headless", "--profile",
             str(self.profile)], stdout=self._log_f, stderr=subprocess.STDOUT,
            cwd=str(tmp_path), env=self.env)

    def send(self, *args):
        r = subprocess.run([sys.executable, str(CHILD), "-m", "variety.headless", "--profile",
                            str(self.profile), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=str(self.profile.parent),
                           env=self.env, timeout=CLIENT_S)
        assert "desktop backstop:" not in r.stderr and "net backstop:" not in r.stderr, r.stderr
        assert r.returncode == 0, (args, r.returncode, r.stdout, r.stderr)
        return r.stdout.strip()

    def text(self):
        self._log_f.flush()
        return self.log.read_text(encoding="utf-8", errors="replace")

    def wait_log(self, needle, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if needle in self.text():
                return True
            time.sleep(0.2)
        return False

    def quit(self):
        if self.proc.poll() is None:
            self.send("--quit")
        try:
            return self.proc.wait(HOST_EXIT_S)
        finally:
            self._log_f.close()


@pytest.fixture
def live_host(tmp_path):
    h = _Host(tmp_path)
    try:
        assert h.wait_log("headless: profile_key(engine.config_folder)", 30), h.text()
        yield h
    finally:
        if h.proc.poll() is None:
            try:
                h.quit()
            except Exception:
                h.proc.kill()
                h.proc.wait(10)


def _mutex_gone(profile):
    from variety.platform.windows import instance

    return not instance.mutex_exists(str(profile))


@pytest.mark.parametrize("case", ["get", "next", "set_option_pause_resume", "quit"])
def test_li01_live_round_trip(case, live_host, desktop_state):
    r"""LI-01: [get] `--get` prints the desktop wallpaper the host read at start (with
    `change_on_start` false the engine's `current` is `get_desktop_wallpaper()`, engine.py
    `self.current = current`, as upstream; the reply equals SPI_GETDESKWALLPAPER); [next]
    `--next` returns "" and the host log gains `Calling set_wallpaper with <images>\wp_a.jpg`
    (engine `set_wallpaper` INFO line) within 20 s; [set_option_pause_resume]
    `--set-option change_on_start false`, `--pause`, `--resume` each return "" and the host
    log shows each dispatch; [quit] `--quit` → the host exits within 20 s with 0 and the mutex
    is gone."""
    h = live_host
    if case == "get":
        out = h.send("--get")
        assert out == desktop_state["wallpaper"], (out, desktop_state["wallpaper"])
    elif case == "next":
        needle = "Calling set_wallpaper with " + str(h.images / "wp_a.jpg")
        before = h.text().count(needle)
        assert h.send("--next") == ""
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if h.text().count(needle) > before:
                break
            time.sleep(0.2)
        else:
            pytest.fail("no wallpaper set within 20 s of --next:\n" + h.text())
    elif case == "set_option_pause_resume":
        for args in (["--set-option", "change_on_start", "false"], ["--pause"], ["--resume"]):
            assert h.send(*args) == "", args
            assert h.wait_log(args[0], 10), (args, h.text())
    else:
        assert h.quit() == 0, h.text()
        assert _mutex_gone(h.profile), "mutex still present after the host exited"
