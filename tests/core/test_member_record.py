r"""MR-01, MR-02: Platform member record over start → next → quit (TP-4.1b, `[4.1b2]`;
W2-SE2 F-4 (b); ER-4 §0 probe 3e).

MR-01 runs the headless host in a subprocess (HL-01 driver pattern) on FakePlatform
(`VARIETY_PLATFORM=fake`) with a profile from `tests/live/_profile.py::make_live_profile`
holding one image (a `tmp_path` copy of `tests/fixtures/wp_a.jpg`). The driver runs as
`tests/_harness/child.py -c <driver>` (TP-5.1a, rule 13 (c); child.py installs its network
hook, `net_backstop` and `desktop_backstop`), wraps every public Platform member, and wraps
`VarietyEngine.start` so that after start it posts `next_wallpaper(manual=True)` to the owner,
waits up to 15 s for FakePlatform `_apply_wallpaper`, then posts `on_quit` (engine calls; no
IPC). The record is the wrapped names plus `FakePlatform.calls` names, written under
`tmp_path` and printed (the `-rP` evidence run copies it to
`cr_scratch\step4_logs\member_record_4_1b.txt`).

MR-02 reads the same record (one host run per module) and checks every recorded name
resolves on `WindowsPlatform` to a function with a body: not a sole `_todo(...)` call, not a
sole `raise NotImplementedError`, not a docstring alone (an inherited base body counts, as
for `resolve_hook`).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests._harness.member_body import has_body

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
WP_A = CLONE / "tests" / "fixtures" / "wp_a.jpg"
TIMEOUT_S = 30
REQUIRED = {"known_folders", "get_wallpaper", "resolve_hook", "set_wallpaper",
            "display_geometry", "_apply_wallpaper"}
FORBIDDEN = {"tool_path", "subprocess_kwargs", "run_hook", "set_lock_screen"}
# Members the host calls from [5.1b] whose Windows bodies land at [5.1c1] (MR-02).
PENDING_5_1C1 = frozenset({"acquire_instance", "ipc_serve", "ipc_send"})

_DRIVER = r'''
import runpy, sys, threading, time
out = sys.argv[1]  # child.py -c: sys.argv = ["-c", out, host args...]
sys.argv = ["variety.headless"] + sys.argv[2:]
from variety.platform import base, get_platform
from variety.core import engine as engmod
platform = get_platform()
called = set()


def _names():
    return called | {c[0] for c in getattr(platform, "calls", [])}


def _dump():
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(_names())) + "\n")


def _wrap(name, fn):
    def rec(*args, **kwargs):
        if name not in called:
            called.add(name)
            _dump()
        return fn(*args, **kwargs)
    return rec


for name in dir(base.Platform):
    if not name.startswith("_") and callable(getattr(platform, name, None)):
        setattr(platform, name, _wrap(name, getattr(platform, name)))

_orig_start = engmod.VarietyEngine.start


def _start(self, argv):
    r = _orig_start(self, argv)

    def drive():
        self.scheduler.call_soon(lambda: self.next_wallpaper(manual=True))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and "_apply_wallpaper" not in _names():
            time.sleep(0.1)
        print("MR-01: _apply_wallpaper seen %s" % ("_apply_wallpaper" in _names()), flush=True)
        self.scheduler.call_soon(self.on_quit)
    threading.Thread(target=drive, name="mr01-driver", daemon=True).start()
    return r


engmod.VarietyEngine.start = _start
code = 0
try:
    runpy.run_module("variety.headless", run_name="__main__", alter_sys=True)
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
finally:
    _dump()
sys.exit(code)
'''


@pytest.fixture(scope="module")
def member_run(tmp_path_factory):
    """One host run per module: (CompletedProcess, record path, log text)."""
    from tests.live._profile import make_live_profile

    tmp = tmp_path_factory.mktemp("mr01")
    images = tmp / "images"
    images.mkdir()
    assert WP_A.is_file(), "fixture missing: %s" % WP_A
    shutil.copyfile(WP_A, images / "wp_a.jpg")
    prof = make_live_profile(tmp, images)
    home = tmp / "home"
    home.mkdir()
    env = dict(os.environ, VARIETY_PLATFORM="fake", USERPROFILE=str(home), HOME=str(home),
               PYTHONPATH=str(CLONE))
    record = tmp / "member_record_4_1b.txt"
    r = subprocess.run([sys.executable, str(CHILD), "-c", _DRIVER, str(record),
                        "--profile", str(prof)], capture_output=True, text=True, cwd=tmp,
                       env=env, timeout=TIMEOUT_S)
    return r, record, r.stdout + r.stderr


def _record(member_run):
    r, record, log = member_run
    assert record.is_file(), log
    return set(record.read_text(encoding="utf-8").split())


def test_mr01_member_record(member_run):
    """MR-01 (RED-B: helper absent): exit 0 within 30 s; the host logs `engine.platform is
    get_platform() True` (one cached instance, so the `Util` delegates reach the wrapped
    object; S8 FIX-5); record ⊇ REQUIRED and ∩ FORBIDDEN empty; no backstop line in stderr."""
    r, record, log = member_run
    assert "net backstop:" not in log and "desktop backstop:" not in r.stderr, log
    assert r.returncode == 0, log
    assert "engine.platform is get_platform() True" in log, log
    names = _record(member_run)
    print("MR-01 member record (%s):\n%s" % (record, "\n".join(sorted(names))))
    assert REQUIRED <= names, (sorted(REQUIRED - names), log)
    assert not (names & FORBIDDEN), (sorted(names & FORBIDDEN), log)


def test_mr02_recorded_members_have_windows_bodies(member_run):
    """MR-02 (RED-B: display_geometry and _apply_wallpaper skeleton or base raise): every
    recorded name resolves on WindowsPlatform to a function with a body."""
    from variety.platform.windows import WindowsPlatform

    missing = []
    for name in sorted(_record(member_run)):
        fn = getattr(WindowsPlatform, name, None)
        if fn is None or not callable(fn) or not has_body(fn):
            missing.append(name)
    # [5.1b] wires the instance check and the IPC server into variety.host.run; their Windows
    # bodies land at [5.1c1] (TP-5.1c). Each pending name must still lack a body, so [5.1c1]
    # has to empty this set (ER-5 §1b, S7 correction).
    pending = [n for n in missing if n in PENDING_5_1C1]
    assert missing == pending, missing
    stale = [n for n in PENDING_5_1C1 if has_body(getattr(WindowsPlatform, n))]
    assert stale == [], "PENDING_5_1C1 names with a body (drop them): %s" % stale
