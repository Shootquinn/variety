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

"""HL-01..HL-03: the headless host `py -m variety.headless`.

The host (`variety/headless.py` on `variety.host.run`): `--profile <p>`, the usual
command-line flags; order `set_profile_path(p)` → `set_current(s)` (ThreadScheduler) →
`VarietyEngine(None, s, ui, get_platform())` (logging UIPort, no quote renderer) →
`start(argv)`; it logs the platform and scheduler class names, `current() is
engine.scheduler`, `engine.platform is get_platform()` and `profile_key(engine.config_folder)
== profile_key(<--profile>)`; `--quit` → `on_quit` on the owner → loop exits →
`engine.stop()` → `scheduler.stop()`; exit 0 within 15 s (`Util.start_force_exit_thread(15)`).

Every host child starts through `tests/_harness/child.py` (GS-06):
HL-01 and HP-01 as `child.py -c <driver>`, HL-02 and HL-03 as `child.py --net-report <json>
-m <module>`.

HL-01 runs the module as `__main__` through a driver (`runpy`) that wraps every public
Platform member of `get_platform()` with a recorder, so the members called from start to
`--quit` (FakePlatform `calls` plus the unrecorded ones) are written to
`tmp_path / "hl01_platform_members.txt"`; the path is printed (an `-rP` run shows it).
HL-02/HL-03: `child.py --net-report <json> -m <module> [args...]` writes `{"events": []}`
at start, installs a `sys.addaudithook` hook on `socket.getaddrinfo` / `socket.connect` that records each
non-loopback event as `[event, host]`, rewrites the report and raises `GuardBlocked(OSError)`
before the lookup or connect (loopback = `is_loopback` or `localhost`; host None allowed),
runs the module as `__main__` and exits with its code. The driver rewrites the
member file on each new name. No test writes outside tmp_path.

Backstop: `child.py` installs `tests/core/fixtures/net_backstop.py` after its
network hook; it writes `net backstop: <event> <host>` to stderr and raises `BackstopBlocked`
on a non-loopback lookup or connect the hook let through. The HL-03 probe installs it again
behind the hook. HL-01..HL-03 assert `net backstop:` absent.

Desktop backstop: `child.py` calls
`tests._harness.desktop_backstop.install()` after its network layers, so a host child that
reaches a registry write, an SPI set or a blocked process (System32 `convert.exe` through
the bare `convert` fallback) stops and writes `desktop backstop:` to
stderr. HL-01..HL-03 assert the line absent.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
HEADLESS_CONF = FIXTURES / "headless.conf"
CHILD = CLONE / "tests" / "_harness" / "child.py"
TIMEOUT_S = 20

_DRIVER = r'''
import runpy, sys
out = sys.argv[1]  # child.py -c: sys.argv = ["-c", out, host args...]
sys.argv = ["variety.headless"] + sys.argv[2:]
from variety.platform import base, get_platform
platform = get_platform()
import json, os
for key, path in json.loads(os.environ.get("HP01_FOLDERS", "{}")).items():
    platform.set_folder(key, path)  # HP-01: FakePlatform roots under tmp_path
called = set()


def _dump():
    names = called | {c[0] for c in getattr(platform, "calls", [])}
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(names)) + "\n")


def _wrap(name, fn):
    def rec(*args, **kwargs):
        if name not in called:
            called.add(name)
            _dump()  # rewritten on each new name: a force-exit kill skips `finally`
        return fn(*args, **kwargs)
    return rec


for name in dir(base.Platform):
    if not name.startswith("_") and callable(getattr(platform, name, None)):
        setattr(platform, name, _wrap(name, getattr(platform, name)))
code = 0
try:
    runpy.run_module("variety.headless", run_name="__main__", alter_sys=True)
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
finally:
    _dump()
sys.exit(code)
'''


def _profile(tmp_path):
    """Tmp profile: variety.conf from the fixture, `.firstrun`, `.version` = the current
    version (so perform_upgrade is a no-op)."""
    from variety_lib import varietyconfig

    profile = tmp_path / "profile"
    profile.mkdir()
    assert HEADLESS_CONF.is_file(), "fixture missing: %s" % HEADLESS_CONF
    shutil.copyfile(HEADLESS_CONF, profile / "variety.conf")
    (profile / ".firstrun").write_text("", encoding="utf-8")
    (profile / ".version").write_text(varietyconfig.get_version(), encoding="utf-8")
    return profile


def _env(tmp_path):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return dict(os.environ, VARIETY_PLATFORM="fake", USERPROFILE=str(home), HOME=str(home),
                PYTHONPATH=str(CLONE))


def _require_host():
    assert (CLONE / "variety" / "headless.py").is_file(), \
        "No module named 'variety.headless'"


def test_hl01_headless_host(tmp_path):
    """HL-01: the host with `--profile <tmp> --quit`, VARIETY_PLATFORM=fake, exits 0 within
    20 s; the log names FakePlatform and ThreadScheduler and holds the three identity lines
    True; the Platform member record exists and holds no `set_autostart`."""
    _require_host()
    profile = _profile(tmp_path)
    members = tmp_path / "hl01_platform_members.txt"
    r = subprocess.run([sys.executable, str(CHILD), "-c", _DRIVER, str(members),
                        "--profile", str(profile), "--quit"],
                       capture_output=True, text=True, cwd=tmp_path, env=_env(tmp_path),
                       timeout=TIMEOUT_S)
    log = r.stdout + r.stderr
    assert "net backstop:" not in log, log
    assert "desktop backstop:" not in r.stderr, log
    assert r.returncode == 0, log
    for needle in ("FakePlatform", "ThreadScheduler", "current() is engine.scheduler True",
                   "engine.platform is get_platform() True"):
        assert needle in log, (needle, log)
    assert IDENTITY_NEEDLE in log, log
    assert members.is_file(), log
    names = members.read_text(encoding="utf-8").split()
    assert names, "empty member record"
    assert "set_autostart" not in names, names
    print("HL-01 platform members:", members)


# The host's identity line, exact. Its right-hand side reads
# `profile_key(get_profile_path())`, the profile the Platform roots resolve.
IDENTITY_NEEDLE = ("headless: profile_key(engine.config_folder) == "
                   "profile_key(get_profile_path()) True")
PROFILE_LINE = re.compile(r"headless: profile (.+?)'?\s*$", re.MULTILINE)  # log wraps in '


def _profile_files(target):
    """Profile files at `target` (created): variety.conf, `.firstrun`, `.version`."""
    from variety_lib import varietyconfig

    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HEADLESS_CONF, target / "variety.conf")
    (target / ".firstrun").write_text("", encoding="utf-8")
    (target / ".version").write_text(varietyconfig.get_version(), encoding="utf-8")
    return target


@pytest.mark.parametrize("case", ["native_abs", "name", "default"])
def test_hp01_host_profile_roots(case, tmp_path):
    """HP-01: the host resolves `--profile` against the
    Platform's roots. The driver sets FakePlatform `config` and `profiles` under tmp_path.
    [native_abs] `--profile <tmp>\\p` → `<tmp>\\p/`; [name] `--profile work` →
    `<profiles>/work/`; [default] no `--profile` → `<config>/`. Exit 0 within 20 s; the
    logged profile, compared by `profile_key`, is the expected one; identity line True; the
    profile directory exists. The tmp home also holds both upstream-root profiles, so a run
    on the upstream roots stays offline and fails on the logged path."""
    from variety.platform.base import profile_key

    _require_host()
    config = tmp_path / "roots" / "config"
    profiles = tmp_path / "roots" / "variety-profiles"
    env = _env(tmp_path)
    env["HP01_FOLDERS"] = json.dumps({"config": str(config), "profiles": str(profiles)})
    home = Path(env["USERPROFILE"])
    _profile_files(home / ".config" / "variety")
    _profile_files(home / ".config" / "variety-profiles" / "work")
    if case == "native_abs":
        target = _profile_files(tmp_path / "p")
        args = ["--profile", str(target)]
        assert "\\" in args[1] and "/" not in args[1], args
    elif case == "name":
        target = _profile_files(profiles / "work")
        args = ["--profile", "work"]
    else:
        target = _profile_files(config)
        args = []
    members = tmp_path / "hp01_platform_members.txt"
    r = subprocess.run([sys.executable, str(CHILD), "-c", _DRIVER, str(members), *args,
                        "--quit"], capture_output=True, text=True, cwd=tmp_path, env=env,
                       timeout=TIMEOUT_S)
    log = r.stdout + r.stderr
    assert "net backstop:" not in log and "desktop backstop:" not in r.stderr, log
    assert r.returncode == 0, log
    logged = PROFILE_LINE.findall(log)
    assert len(logged) == 1, log
    assert profile_key(logged[0]) == profile_key(str(target)), (logged[0], str(target))
    assert IDENTITY_NEEDLE in log, log
    assert target.is_dir(), target


def _guarded(tmp_path, module, *args):
    assert CHILD.is_file(), "missing: %s" % CHILD
    report = tmp_path / "guard_report.json"
    r = subprocess.run([sys.executable, str(CHILD), "--net-report", str(report), "-m", module,
                        *args], capture_output=True, text=True, cwd=tmp_path,
                       env=_env(tmp_path), timeout=TIMEOUT_S)
    assert report.is_file(), r.stdout + r.stderr
    return r, json.loads(report.read_text(encoding="utf-8"))


def test_hl02_headless_no_network(tmp_path):
    """HL-02: the HL-01 run through child.py --net-report → exit 0, 0 network events."""
    _require_host()
    profile = _profile(tmp_path)
    r, rep = _guarded(tmp_path, "variety.headless", "--profile", str(profile), "--quit")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "desktop backstop:" not in r.stderr, r.stdout + r.stderr
    assert rep["events"] == [], rep


def test_hl03_guard_reports_lookup(tmp_path):
    """HL-03 (known-bad for HL-02): fixture module with `getaddrinfo("example.com",
    80)`, a direct-IP `connect(("192.0.2.1", 80))` and `getaddrinfo("127.0.0.1", 80)` through
    child.py --net-report → events [getaddrinfo example.com, connect 192.0.2.1]; both blocked by the
    guard; the loopback lookup runs; the backstop sees nothing."""
    r, rep = _guarded(tmp_path, "tests.core.fixtures.hl03_net_probe")
    assert rep["events"] == [["socket.getaddrinfo", "example.com"],
                             ["socket.connect", "192.0.2.1"]], (rep, r.stdout, r.stderr)
    for needle in ("lookup blocked: GuardBlocked", "connect blocked: GuardBlocked",
                   "loopback ran"):
        assert needle in r.stdout, (needle, r.stdout + r.stderr)
    assert "net backstop:" not in r.stderr, r.stdout + r.stderr
    assert "desktop backstop:" not in r.stderr, r.stdout + r.stderr
