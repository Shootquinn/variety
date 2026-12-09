"""HL-01..HL-03: the headless host `py -m variety.core.headless` (TP-3.3; SE F-1; W2-SE F-1,
F-5, N-6; W2-SE1 F-4, F-5, N-5).

The host (3.3b production, `variety/core/headless.py`): `--profile <p>`, the usual
command-line flags; order `set_profile_path(p)` → `set_current(s)` (ThreadScheduler) →
`VarietyEngine(None, s, ui, get_platform())` (logging UIPort, no quote renderer) →
`start(argv)`; it logs the platform and scheduler class names, `current() is
engine.scheduler`, `engine.platform is get_platform()` and `profile_key(engine.config_folder)
== profile_key(<--profile>)`; `--quit` → `on_quit` on the owner → loop exits →
`engine.stop()` → `scheduler.stop()`; exit 0 within 15 s (`Util.start_force_exit_thread(15)`).

HL-01 runs the module as `__main__` through a driver (`runpy`) that wraps every public
Platform member of `get_platform()` with a recorder, so the members called from start to
`--quit` (FakePlatform `calls` plus the unrecorded ones) are written to
`tmp_path / "hl01_platform_members.txt"`; the path is printed (`-rP` evidence run copies
it to cr_scratch\\step3_logs\\hl01_platform_members.txt, the Step 4 open input).
HL-02/HL-03 run through `tests/core/fixtures/run_guarded.py` (3.3b production):
`run_guarded.py --report <json> -m <module> [args...]` writes `{"events": []}` at start,
installs a `sys.addaudithook` hook on `socket.getaddrinfo` / `socket.connect` that records
each non-loopback event as `[event, host]`, rewrites the report and raises
`GuardBlocked(OSError)` before the lookup or connect (loopback = `is_loopback` or
`localhost`; host None allowed), runs the module as `__main__` and exits with its code
(S14 C-53). The driver rewrites the member file on each new name. No test writes outside
tmp_path.

Backstop (S16 F-26, C-61): `tests/core/fixtures/net_backstop.py` `install()` adds an audit
hook that writes `net backstop: <event> <host>` to stderr and raises `BackstopBlocked` on a
non-loopback lookup or connect. The HL-01 driver installs it before `run_module` (HL-01 runs
outside the guard); the HL-03 probe installs it behind the guard. Both tests assert
`net backstop:` absent.

Desktop backstop (TP-4.0 rule 10, S4 FIX-5): the HL-01 driver and `run_guarded.py` call
`tests._harness.desktop_backstop.install()` after their network hook, so a host child that
reaches a registry write, an SPI set or a blocked process (System32 `convert.exe` through
the bare `convert` fallback, ER-4 §0 correction 3) stops and writes `desktop backstop:` to
stderr. HL-01..HL-03 assert the line absent.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
HEADLESS_CONF = FIXTURES / "headless.conf"
RUN_GUARDED = FIXTURES / "run_guarded.py"
TIMEOUT_S = 20

_DRIVER = r'''
import runpy, sys
clone, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, clone)
sys.argv = ["variety.core.headless"] + sys.argv[3:]
from tests.core.fixtures.net_backstop import install
install()
from tests._harness import desktop_backstop
desktop_backstop.install()
from variety.platform import base, get_platform
platform = get_platform()
called = set()


def _dump():
    names = called | {c[0] for c in getattr(platform, "calls", [])}
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(names)) + "\n")


def _wrap(name, fn):
    def rec(*args, **kwargs):
        if name not in called:
            called.add(name)
            _dump()  # rewritten on each new name: a force-exit kill skips `finally` (C-53)
        return fn(*args, **kwargs)
    return rec


for name in dir(base.Platform):
    if not name.startswith("_") and callable(getattr(platform, name, None)):
        setattr(platform, name, _wrap(name, getattr(platform, name)))
code = 0
try:
    runpy.run_module("variety.core.headless", run_name="__main__", alter_sys=True)
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
finally:
    _dump()
sys.exit(code)
'''


def _profile(tmp_path):
    """Tmp profile: variety.conf from the fixture, `.firstrun`, `.version` = the current
    version (so perform_upgrade is a no-op; S6r W2-SE1 F-4)."""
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
    assert (CLONE / "variety" / "core" / "headless.py").is_file(), \
        "No module named 'variety.core.headless' (3.3b)"


def test_hl01_headless_host(tmp_path):
    """HL-01: the host with `--profile <tmp> --quit`, VARIETY_PLATFORM=fake, exits 0 within
    20 s; the log names FakePlatform and ThreadScheduler and holds the three identity lines
    True; the Platform member record exists and holds no `set_autostart`."""
    _require_host()
    profile = _profile(tmp_path)
    members = tmp_path / "hl01_platform_members.txt"
    r = subprocess.run([sys.executable, "-c", _DRIVER, str(CLONE), str(members),
                        "--profile", str(profile), "--quit"],
                       capture_output=True, text=True, cwd=tmp_path, env=_env(tmp_path),
                       timeout=TIMEOUT_S)
    log = r.stdout + r.stderr
    assert "net backstop:" not in log, log
    assert "desktop backstop:" not in r.stderr, log
    assert r.returncode == 0, log
    for needle in ("FakePlatform", "ThreadScheduler", "current() is engine.scheduler True",
                   "engine.platform is get_platform() True",
                   "profile_key(engine.config_folder) == profile_key(--profile) True"):
        assert needle in log, (needle, log)
    assert members.is_file(), log
    names = members.read_text(encoding="utf-8").split()
    assert names, "empty member record"
    assert "set_autostart" not in names, names
    print("HL-01 platform members:", members)


def _guarded(tmp_path, module, *args):
    assert RUN_GUARDED.is_file(), "fixture missing: %s (3.3b)" % RUN_GUARDED
    report = tmp_path / "guard_report.json"
    r = subprocess.run([sys.executable, str(RUN_GUARDED), "--report", str(report), "-m", module,
                        *args], capture_output=True, text=True, cwd=tmp_path,
                       env=_env(tmp_path), timeout=TIMEOUT_S)
    assert report.is_file(), r.stdout + r.stderr
    return r, json.loads(report.read_text(encoding="utf-8"))


def test_hl02_headless_no_network(tmp_path):
    """HL-02: the HL-01 run through run_guarded.py → exit 0, 0 network events."""
    _require_host()
    profile = _profile(tmp_path)
    r, rep = _guarded(tmp_path, "variety.core.headless", "--profile", str(profile), "--quit")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "desktop backstop:" not in r.stderr, r.stdout + r.stderr
    assert rep["events"] == [], rep


def test_hl03_guard_reports_lookup(tmp_path):
    """HL-03 (known-bad for HL-02; S14 F-23): fixture module with `getaddrinfo("example.com",
    80)`, a direct-IP `connect(("192.0.2.1", 80))` and `getaddrinfo("127.0.0.1", 80)` through
    run_guarded.py → events [getaddrinfo example.com, connect 192.0.2.1]; both blocked by the
    guard; the loopback lookup runs; the backstop (S16 F-26) sees nothing."""
    r, rep = _guarded(tmp_path, "tests.core.fixtures.hl03_net_probe")
    assert rep["events"] == [["socket.getaddrinfo", "example.com"],
                             ["socket.connect", "192.0.2.1"]], (rep, r.stdout, r.stderr)
    for needle in ("lookup blocked: GuardBlocked", "connect blocked: GuardBlocked",
                   "loopback ran"):
        assert needle in r.stdout, (needle, r.stdout + r.stderr)
    assert "net backstop:" not in r.stderr, r.stdout + r.stderr
    assert "desktop backstop:" not in r.stderr, r.stdout + r.stderr
