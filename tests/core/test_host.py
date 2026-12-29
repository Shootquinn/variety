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

r"""HM-01..HM-05, CB-01, SQ-01: the host lives outside `variety/core`.

`variety.host.run(argv, *, scheduler, make_ui, run_loop) -> int` holds the host order;
`variety/headless.py` supplies `ThreadScheduler`, `HeadlessUIPort` and the Event wait. HM-01,
HM-04 and HM-05 run `host.run` in-process on recorders: a FakePlatform subclass that records
`known_folders`, `acquire_instance`, `ipc_serve`, `ipc_send` and returns lock and server
recorders; a scheduler recorder (`call_soon` records and does not run); `make_ui` and
`run_loop` recorders; `VarietyEngine` replaced on `variety.host` by a constructor recorder (no
engine runs); `set_current` and `get_platform` replaced on `variety.host` and at their source
modules by recorders (the session guard scheduler stays current). `parse_options`,
`set_profile_path` and the profile `makedirs` run for real on a `tmp_path` profile; the
profile globals and the `variety` logger are restored at test end. HM-03 starts
`py -m variety.headless --help` through `tests/_harness/child.py`.

Interfaces this suite fixes:
- `variety.host` binds `VarietyEngine`, `get_platform` and `set_current` as module names (the
  recorders replace them there).
- `variety.headless.wait_loop(engine, quit_event, poll=0.5)`: the Event wait `main` passes to
  `host.run` as `run_loop` (bound to its quit Event); a `KeyboardInterrupt` in the wait calls
  `engine.on_quit()` once (direct or through `engine.scheduler.call_soon`).
- `scripts/checks/core_boundary.py [ROOT]` gains a command line: the AG-01 toolkit scan over
  the boundary files under ROOT (default the clone), the named import-site exclusions printed
  one line each with their reason, exit 1 on a hit.
"""

import ast
import importlib
import importlib.util
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
CORE_BOUNDARY_PY = CLONE / "scripts" / "checks" / "core_boundary.py"
NEW_HOST_FILES = ("variety/host.py", "variety/headless.py", "variety/__init__.py")
TIMEOUT_S = 60

# HM-01: host order as the recorders see it (14 names, `make_ui` included).
# `set_profile_path` is not recorded (it runs for real).
HOST_ORDER = [
    "get_platform", "known_folders", "set_current", "acquire_instance", "make_ui",
    "VarietyEngine", "call_soon", "ipc_serve", "run_loop", "server.close", "engine.stop",
    "scheduler.stop", "set_current(None)", "release",
]


def _host():
    return importlib.import_module("variety.host")


def _headless():
    return importlib.import_module("variety.headless")


# ---------------------------------------------------------------- recorders


class _Lock:
    def __init__(self, rec):
        self._rec = rec

    def release(self):
        self._rec.append("release")


class _Server:
    def __init__(self, rec):
        self._rec = rec

    def close(self):
        self._rec.append("server.close")


class _Scheduler:
    def __init__(self, rec):
        self._rec = rec
        self.soon = []

    def call_soon(self, fn, *args):
        self._rec.append("call_soon")
        self.soon.append((fn, args))

    def call_later(self, delay_ms, fn, *args):
        self._rec.append("call_later")

    def cancel(self, handle):
        self._rec.append("cancel")
        return False

    def owner_thread(self):
        return threading.get_ident()

    def stop(self, timeout=None):
        self._rec.append("scheduler.stop")


def _rec_platform(rec, root, acquire=("lock",), send=None, serve_error=None, seen=None):
    """FakePlatform recorder. `acquire`: results of successive `acquire_instance` calls,
    "lock" or None (the last repeats). `send`: `ipc_send` reply, or an exception to raise.
    `seen` (dict): `ipc_send` stores its argv and the `variety` logger's handler count there."""
    from variety.platform.fake import FakePlatform

    results = list(acquire)

    class RecPlatform(FakePlatform):
        def known_folders(self):
            rec.append("known_folders")
            return super().known_folders()

        def acquire_instance(self, profile):
            rec.append("acquire_instance")
            r = results.pop(0) if len(results) > 1 else results[0]
            return _Lock(rec) if r == "lock" else None

        def ipc_serve(self, profile, handler):
            rec.append("ipc_serve")
            if serve_error is not None:
                raise serve_error
            return _Server(rec)

        def ipc_send(self, profile, argv):
            rec.append("ipc_send")
            if seen is not None:
                seen["argv"] = list(argv)
                seen["handlers"] = len(logging.getLogger("variety").handlers)
            if isinstance(send, BaseException):
                raise send
            return send

    return RecPlatform(root)


@pytest.fixture
def host_rig(tmp_path, monkeypatch):
    """(run, rec): `run(argv=None, **platform_kw)` calls `host.run` on the recorders and returns
    its result (argv default `["--profile", <tmp>/p]`); `rec` is the shared call record."""
    import variety.platform as platform_pkg
    from variety import profile as profile_mod
    from variety.core import scheduler as scheduler_mod

    host = _host()
    for name in ("__profile_path", "__default_path", "__profiles_root"):
        monkeypatch.setattr(profile_mod, name, getattr(profile_mod, name))
    log = logging.getLogger("variety")
    monkeypatch.setattr(log, "handlers", list(log.handlers))
    monkeypatch.setattr(log, "level", log.level)
    rec = []

    def run(argv=None, *, loop=None, host_kw=None, **platform_kw):
        platform = _rec_platform(rec, tmp_path / "fake", **platform_kw)
        run.platforms.append(platform)

        def get_platform():
            # Recorded once: the host calls it again for the identity line
            # `engine.platform is get_platform()`, which is a log check, not an order step.
            if "get_platform" not in rec:
                rec.append("get_platform")
            return platform

        def set_current(s):
            rec.append("set_current(None)" if s is None else "set_current")

        class EngineRec:
            def __init__(self, options, scheduler, ui, plat, *, quote_renderer=None):
                rec.append("VarietyEngine")
                self.scheduler, self.platform, self.config_folder = scheduler, plat, None
                self.quote_renderer = quote_renderer  # QW-09

            def start(self, argv):
                rec.append("engine.start")

            def stop(self, timeout=None):
                rec.append("engine.stop")
                return []

            def on_quit(self):
                rec.append("on_quit")

        for target, attr, value in ((host, "get_platform", get_platform),
                                    (platform_pkg, "get_platform", get_platform),
                                    (host, "set_current", set_current),
                                    (scheduler_mod, "set_current", set_current),
                                    (host, "VarietyEngine", EngineRec)):
            assert target is not host or hasattr(host, attr), "variety.host binds no %s" % attr
            monkeypatch.setattr(target, attr, value)

        def make_ui(*args, **kwargs):
            rec.append("make_ui")
            run.uis.append(object())
            return run.uis[-1]

        def run_loop(engine, ui, platform):
            rec.append("run_loop")
            run.loop_args.append((engine, ui, platform))
            if loop is not None:  # OF-01 [host]
                loop(engine)

        if argv is None:
            argv = ["--profile", str(tmp_path / "p")]
        return host.run(argv, scheduler=_Scheduler(rec),
                        make_ui=make_ui, run_loop=run_loop, **(host_kw or {}))

    run.platforms, run.uis, run.loop_args = [], [], []  # what run_loop received
    return run, rec


# ---------------------------------------------------------------- HM-01


def test_hm01_host_order(host_rig):
    """HM-01: primary instance → the recorded sequence equals `HOST_ORDER` exactly; return 0.
    `run_loop` received (engine, the `make_ui()` result, the platform)."""
    run, rec = host_rig
    assert run() == 0, rec
    assert rec == HOST_ORDER, rec
    (engine, ui, platform), = run.loop_args
    assert type(engine).__name__ == "EngineRec", engine
    assert ui is run.uis[0] and platform is run.platforms[0], run.loop_args


# ---------------------------------------------------------------- HM-02


class _EngineStub:
    def __init__(self, ui=None):
        self.ui, self.quits = ui, 0
        self.scheduler = self

    def call_soon(self, fn, *args):
        fn(*args)

    def on_quit(self):
        self.quits += 1
        if self.ui is not None:
            self.ui.quit()


def test_hm02_quit_event():
    """HM-02 [quit_event]: `engine.on_quit` → `HeadlessUIPort.quit` sets the Event;
    `wait_loop` returns within 1 s."""
    headless = _headless()
    ev = threading.Event()
    engine = _EngineStub(headless.HeadlessUIPort(ev))
    t = threading.Thread(target=headless.wait_loop, args=(engine, ev), daemon=True)
    t.start()
    time.sleep(0.1)
    engine.on_quit()
    t.join(1.0)
    assert not t.is_alive(), "wait_loop still waiting 1 s after on_quit"
    assert ev.is_set()


def test_hm02_keyboard_interrupt():
    """HM-02 [keyboard_interrupt]: a `KeyboardInterrupt` raised in the wait calls
    `engine.on_quit()` once; `wait_loop` returns."""
    headless = _headless()

    class InterruptOnce(threading.Event):
        raised = False

        def wait(self, timeout=None):
            if not InterruptOnce.raised:
                InterruptOnce.raised = True
                raise KeyboardInterrupt
            return True

    ev = InterruptOnce()
    engine = _EngineStub()
    headless.wait_loop(engine, ev)
    assert engine.quits == 1, engine.quits


def test_hm02_ui_port():
    """HM-02 [ui_port]: `HeadlessUIPort` defines exactly the 15 `UIPort` methods
    (`variety/core/ui_port.py`)."""
    from variety.core.ui_port import UIPort

    def methods(cls):
        return {n for n, v in vars(cls).items() if callable(v) and not n.startswith("_")}

    port = methods(UIPort)
    assert len(port) == 15, sorted(port)
    assert methods(_headless().HeadlessUIPort) == port


# ---------------------------------------------------------------- HM-03


def test_hm03_headless_help(tmp_path):
    """HM-03: `child.py -m variety.headless --help` → exit 0, the parser usage on
    stdout (`--profile` listed), no backstop line."""
    assert CHILD.is_file(), "missing: %s" % CHILD
    env = dict(os.environ, VARIETY_PLATFORM="fake", USERPROFILE=str(tmp_path),
               HOME=str(tmp_path), PYTHONPATH=str(CLONE))
    env.pop("VARIETY_TEST_LIFT", None)
    r = subprocess.run([sys.executable, str(CHILD), "-m", "variety.headless", "--help"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(tmp_path), env=env, timeout=TIMEOUT_S)
    log = r.stdout + r.stderr
    assert "net backstop:" not in log and "desktop backstop:" not in r.stderr, log
    assert r.returncode == 0, log
    assert "--profile" in r.stdout, log


# ---------------------------------------------------------------- HM-04


@pytest.mark.parametrize("case", ["forward", "no_instance", "no_server"])
def test_hm04_instance_check(case, host_rig, capsys):
    """HM-04: [forward] `acquire_instance` → None, `ipc_send` → "x": stdout `x`,
    return 0, `VarietyEngine` never constructed, `ipc_serve` never called; [no_instance]
    `acquire_instance` → None then a lock on the retry, `ipc_send` raises `NoInstance`: engine
    constructed once, `ipc_serve` called once; [no_server] `acquire_instance` →
    None twice, `ipc_send` raises `NoInstance`: return 2, stderr `no running instance`,
    `VarietyEngine` and `ipc_serve` never called."""
    from variety.platform.base import NoInstance

    run, rec = host_rig
    if case == "forward":
        code = run(acquire=(None,), send="x")
        assert code == 0, rec
        assert "x" in capsys.readouterr().out.splitlines(), rec
        assert "VarietyEngine" not in rec and "ipc_serve" not in rec, rec
        assert rec.count("ipc_send") == 1, rec
    elif case == "no_server":
        code = run(acquire=(None,), send=NoInstance("none"))
        assert code == 2, rec
        assert "no running instance" in capsys.readouterr().err, rec
        assert rec.count("acquire_instance") == 2, rec
        assert "VarietyEngine" not in rec and "ipc_serve" not in rec, rec
    else:
        run(acquire=(None, "lock"), send=NoInstance("none"))
        assert rec.count("acquire_instance") == 2, rec
        assert rec.count("ipc_send") == 1, rec
        assert rec.count("VarietyEngine") == 1, rec
        assert rec.count("ipc_serve") == 1, rec


# ---------------------------------------------------------------- HM-05


def test_hm05_ipc_serve_failure(host_rig, caplog):
    """HM-05: `ipc_serve` raises `OSError` → a WARNING naming it, `run_loop` called,
    teardown runs (`engine.stop`, `scheduler.stop`, `release`) without `server.close`."""
    run, rec = host_rig
    caplog.set_level(logging.WARNING, logger="variety")
    run(serve_error=OSError("gs5-pipe-busy"))
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING
                and "gs5-pipe-busy" in (r.getMessage() + str(r.exc_info and r.exc_info[1]))]
    assert warnings, [(r.levelname, r.getMessage()) for r in caplog.records]
    assert "run_loop" in rec, rec
    assert "server.close" not in rec, rec
    for step in ("engine.stop", "scheduler.stop", "set_current(None)", "release"):
        assert step in rec, (step, rec)
    assert rec.index("run_loop") < rec.index("engine.stop"), rec


# ---------------------------------------------------------------- HM-06, HM-07


@pytest.mark.parametrize("case", ["empty", "profile_only"])
def test_hm06_second_instance_default_argv(case, host_rig, tmp_path):
    """HM-06: with the instance held elsewhere, [empty] argv `[]` and
    [profile_only] argv `["--profile", <p>]` forward `["--preferences"]` (upstream
    `gtk_main.py:260-261`)."""
    run, rec = host_rig
    seen = {}
    argv = [] if case == "empty" else ["--profile", str(tmp_path / "p")]
    assert run(argv=argv, acquire=(None,), send="", seen=seen) == 0, rec
    assert seen["argv"] == ["--preferences"], seen


@pytest.mark.parametrize("case", ["primary", "secondary"])
def test_hm07_logging_after_instance_check(case, host_rig, tmp_path):
    """HM-07: [primary] the host writes
    `<profile>/variety.log` holding the `headless: profile` line, and its stream handler passes
    INFO (HL-01..HL-03, LI-01 read INFO from stderr); [secondary] a forwarding run creates no
    `variety.log` and the `variety` logger has no added handler when `ipc_send` runs."""
    run, rec = host_rig
    log = logging.getLogger("variety")
    before = list(log.handlers)
    profile = tmp_path / "p"
    if case == "primary":
        during = []  # read inside run_loop: the host removes the handlers at teardown (HC-01)
        assert run(loop=lambda engine: during.extend(log.handlers)) == 0, rec
        text = (profile / "variety.log").read_text(encoding="utf-8")
        assert "headless: profile" in text, text
        added = [h for h in during if h not in before]
        streams = [h for h in added if type(h) is logging.StreamHandler]
        assert len(streams) == 1, added
        assert streams[0].level <= logging.INFO, streams[0].level
        assert log.getEffectiveLevel() == logging.INFO, log.getEffectiveLevel()
    else:
        seen = {}
        assert run(acquire=(None,), send="x", seen=seen) == 0, rec
        assert not (profile / "variety.log").exists(), list(profile.iterdir())
        assert seen["handlers"] == len(before), (seen, before)


# ---------------------------------------------------------------- CB-01


def _core_boundary():
    spec = importlib.util.spec_from_file_location("core_boundary_cb01", CORE_BOUNDARY_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cb_cli(*args):
    return subprocess.run([sys.executable, str(CORE_BOUNDARY_PY), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", cwd=str(CLONE),
                          timeout=TIMEOUT_S)


def test_cb01_boundary_membership(tmp_path):
    """CB-01: `CORE_BOUNDARY` lists the three host files and `boundary_files()` holds them;
    `core_boundary.py` exits 0 and prints no `excluded:` line (the `variety/__init__.py`
    `gtk_main` exclusion left with the GTK host); control: a scratch root whose
    `variety/__init__.py` has `import gi` at module top → exit 1 naming it."""
    cb = _core_boundary()
    missing = [f for f in NEW_HOST_FILES if f not in cb.CORE_BOUNDARY]
    assert missing == [], "CORE_BOUNDARY lacks %s" % missing
    rels = {Path(p).resolve().relative_to(CLONE).as_posix() for p in cb.boundary_files()}
    assert set(NEW_HOST_FILES) <= rels, sorted(set(NEW_HOST_FILES) - rels)
    r = _cb_cli()
    assert r.returncode == 0, r.stdout + r.stderr
    assert cb.IMPORT_SITE_EXCLUSIONS == {}, cb.IMPORT_SITE_EXCLUSIONS
    assert [ln for ln in r.stdout.splitlines() if ln.startswith("excluded:")] == [], r.stdout
    scratch = tmp_path / "root"
    (scratch / "variety").mkdir(parents=True)
    (scratch / "variety" / "__init__.py").write_text("import gi\n", encoding="utf-8")
    bad = _cb_cli(str(scratch))
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "variety/__init__.py" in bad.stdout.replace("\\", "/") and "gi" in bad.stdout, \
        bad.stdout


# ---------------------------------------------------------------- SQ-01


def test_sq01_no_sigquit():
    """SQ-01: `variety/host.py`, `variety/headless.py`,
    `variety/__init__.py` exist and hold no attribute `SIGQUIT` (AST)."""
    hits = []
    for rel in NEW_HOST_FILES:
        path = CLONE / rel
        assert path.is_file(), "missing: %s" % rel
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        hits += ["%s:%d" % (rel, n.lineno) for n in ast.walk(tree)
                 if isinstance(n, ast.Attribute) and n.attr == "SIGQUIT"]
    assert hits == [], hits


# ---------------------------------------------------------------- HQ-01


@pytest.fixture
def hq_rig(tmp_path, monkeypatch):
    """`start(argv)` runs `host.run` in a thread on a FakePlatform whose instance check is a
    lock recorder and whose `ipc_serve` / `ipc_send` are the Windows `ipc.py` members (real
    pipe; SID replaced; key dir `tmp_path`; mutex reported present). `VarietyEngine` is a
    FakeEngine: `query` → "", `dispatch` recorded, `--quit` → `ui.quit()`. Real
    `ThreadScheduler`, `HeadlessUIPort` and `wait_loop`."""
    import variety.platform as platform_pkg
    from variety import profile as profile_mod
    from variety.core import scheduler as scheduler_mod
    from variety.core.scheduler import ThreadScheduler
    from variety.platform.fake import FakePlatform
    from variety.platform.windows import WindowsPlatform, instance

    host, headless = _host(), _headless()
    for name in ("__profile_path", "__default_path", "__profiles_root"):
        monkeypatch.setattr(profile_mod, name, getattr(profile_mod, name))
    log = logging.getLogger("variety")
    monkeypatch.setattr(log, "handlers", list(log.handlers))
    monkeypatch.setattr(log, "level", log.level)
    keys = tmp_path / "keys"
    keys.mkdir()
    monkeypatch.setenv("VARIETY_IPC_KEY_DIR", str(keys))
    monkeypatch.setattr(instance, "user_sid", lambda: "S-1-5-21-1-2-3-1001")
    monkeypatch.setattr(instance, "mutex_exists", lambda profile: True)
    win = WindowsPlatform()
    state = {"locks": ["lock"], "released": 0, "close_s": None, "dispatched": [],
             "served": threading.Event()}

    class Lock:
        def release(self):
            state["released"] += 1

    class HQPlatform(FakePlatform):
        def acquire_instance(self, profile):
            return Lock() if state["locks"].pop(0) == "lock" else None

        def ipc_serve(self, profile, handler):
            server = win.ipc_serve(profile, handler)
            state["served"].set()  # the first host serves before anyone sends
            real_close = server.close

            def close():
                t = time.monotonic()
                real_close()
                state["close_s"] = time.monotonic() - t
            server.close = close
            return server

        def ipc_send(self, profile, argv):
            return win.ipc_send(profile, argv)

    plat = HQPlatform(tmp_path / "fake")

    class FakeEngine:
        def __init__(self, options, scheduler, ui, platform, *, quote_renderer=None):
            self.scheduler, self.ui, self.platform, self.config_folder = (
                scheduler, ui, platform, None)

        def start(self, argv):
            pass

        def stop(self, timeout=None):
            return []

        def on_quit(self):
            self.ui.quit()

        def query(self, argv):
            return ""

        def dispatch(self, argv, initial_run):
            state["dispatched"].append(list(argv))
            if "--quit" in argv:
                self.scheduler.call_soon(self.on_quit)

    for target, attr, value in ((host, "get_platform", lambda: plat),
                                (platform_pkg, "get_platform", lambda: plat),
                                (host, "set_current", lambda s: None),
                                (scheduler_mod, "set_current", lambda s: None),
                                (host, "VarietyEngine", FakeEngine)):
        monkeypatch.setattr(target, attr, value)
    profile = str(tmp_path / "p")

    def start(*extra):
        result = {}
        sched = ThreadScheduler()
        sched.start()
        ev = threading.Event()

        def body():
            result["code"] = host.run(["--profile", profile, *extra], scheduler=sched,
                                      make_ui=lambda: headless.HeadlessUIPort(ev),
                                      run_loop=lambda e, u, p: headless.wait_loop(e, ev, poll=0.05))
        t = threading.Thread(target=body, daemon=True)
        t.start()
        return t, result

    return start, state, plat, profile


@pytest.mark.parametrize("case", ["quit", "forward"])
def test_hq01_quit_through_host(case, hq_rig, capsys):
    """HQ-01: [quit] `ipc_send(profile, ["--quit"])` → `run_loop` returns, `server.close()`
    completes in ≤ 2 s, `release()` called; [forward] a second `host.run([... "--next"])` with
    `acquire_instance` → None prints the reply and returns 0; the first host's dispatch records
    the `--next` argv within 5 s (it is posted to the scheduler)."""
    start, state, plat, profile = hq_rig
    first, res1 = start()
    try:
        assert state["served"].wait(5), "first host not serving within 5 s"
        if case == "forward":
            state["locks"].append(None)
            second, res2 = start("--next")
            second.join(10)
            assert not second.is_alive() and res2.get("code") == 0, res2
            # the handler posts `dispatch` with `call_soon` (`host.py:109`) and replies at once:
            # the record lands on the owner thread after the second host has returned
            end = time.monotonic() + 5
            while not state["dispatched"] and time.monotonic() < end:
                time.sleep(0.01)
            assert any("--next" in a for a in state["dispatched"]), state
        plat.ipc_send(profile, ["--quit"])
        first.join(10)
        assert not first.is_alive(), "host still running 10 s after --quit"
        assert res1.get("code") == 0, res1
        assert state["close_s"] is not None and state["close_s"] <= 2.0, state
        assert state["released"] == 1, state
    finally:
        if first.is_alive():
            try:
                plat.ipc_send(profile, ["--quit"])
            except Exception:
                pass


# ---------------------------------------------------------------- LV-01, HC-01


def _stream_threshold(handlers, before, log):
    """The level the run's added `StreamHandler` passes: max(handler level, logger level)."""
    streams = [h for h in handlers if h not in before and type(h) is logging.StreamHandler]
    assert len(streams) == 1, handlers
    return max(streams[0].level, log.getEffectiveLevel())


@pytest.mark.parametrize("case", ["quiet", "verbose", "headless"])
def test_lv01_stream_level(case, host_rig, tmp_path):
    """LV-01: [quiet] `quiet_stream=True`, no `-v` → the stream handler
    `run` added passes WARNING; [verbose] `quiet_stream=True`, `-v` → INFO; [headless] default
    → INFO (HL-01..HL-03 unchanged)."""
    run, rec = host_rig
    log = logging.getLogger("variety")
    before = list(log.handlers)
    seen = {}
    argv = ["--profile", str(tmp_path / "p")] + (["-v"] if case == "verbose" else [])
    kw = {} if case == "headless" else {"quiet_stream": True}
    loop = lambda engine: seen.setdefault("level", _stream_threshold(log.handlers, before, log))
    assert run(argv=argv, loop=loop, host_kw=kw) == 0, rec
    want = logging.WARNING if case == "quiet" else logging.INFO
    assert seen["level"] == want, (case, seen)


def test_hc01_handlers_restored(host_rig, tmp_path):
    """HC-01: after `run` returns, the `variety` logger's handlers equal
    the list before the call; no `FileHandler` on `<profile>/variety.log` remains."""
    run, rec = host_rig
    log = logging.getLogger("variety")
    before = list(log.handlers)
    assert run() == 0, rec
    assert log.handlers == before, (log.handlers, before)
    target = os.path.normcase(str(tmp_path / "p" / "variety.log"))
    left = [h for h in log.handlers if isinstance(h, logging.FileHandler)
            and os.path.normcase(h.baseFilename) == target]
    assert left == [], left
