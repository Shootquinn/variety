"""AP-01, N2-01: `variety.qt.app.main` on `variety.host.run` (TP-6.3a a1; gameplan 6.3;
W2-SE1 N-2; `variety/host.py` `run`).

Interface this suite fixes (DECLARED, red stage S9b): `variety.qt.app` binds `host` (the
`variety.host` module) and has `main(argv=None)`, `run_loop(engine, app)` (builds the parts
that need the engine, then `exec_app(app)`) and `exec_app(app)` (`app.exec()`; the rows replace
it). `main` reuses `QApplication.instance()` when one exists, starts a `QtScheduler`, calls
`host.run(argv, scheduler=..., make_ui=..., run_loop=..., quiet_stream=True)` and leaves by
`sys.exit` with its result. In-process runs replace `variety.Util.Util.start_force_exit_thread`
(the engine's 15 s `os.kill`; the class `engine.py` imports) with a no-op (S10 FIX-1).
"""

import threading
import time

import pytest

from tests.qt._util import host_state  # noqa: F401 (fixture)

START_QUIT_S = 20


def _app():
    import variety.qt.app as app_mod

    return app_mod


def test_ap01_order(monkeypatch):
    """AP-01 [order]: `host.run` once with a `QtScheduler` started on the GUI thread,
    `make_ui()` → `QtUIPort`, `quiet_stream=True`; `run_loop(engine)` calls `exec_app` once;
    `main` exits 0."""
    app_mod = _app()
    from variety.qt.scheduler import QtScheduler
    from variety.qt.ui_port import QtUIPort

    calls, execs = [], []

    def run(argv, **kw):
        calls.append((list(argv), kw))
        s = kw["scheduler"]
        assert isinstance(s, QtScheduler), type(s)
        assert s.owner_thread() == threading.get_ident()
        assert isinstance(kw["make_ui"](), QtUIPort)
        kw["run_loop"](object())
        return 0

    monkeypatch.setattr(app_mod.host, "run", run)
    monkeypatch.setattr(app_mod, "exec_app", lambda app: execs.append(app) or 0)
    with pytest.raises(SystemExit) as ex:
        app_mod.main(["--profile", "x"])
    assert ex.value.code == 0, ex.value.code
    assert len(calls) == 1, calls
    assert calls[0][0] == ["--profile", "x"] and calls[0][1].get("quiet_stream") is True, calls
    assert len(execs) == 1, execs


@pytest.fixture
def live_main(tmp_path, monkeypatch, host_state):  # noqa: F811
    """`go(order)`: `app.main(["--profile", <tmp>])` in-process on FakePlatform; `run_loop`
    arms `QTimer.singleShot(500, engine.on_quit)`; `order` records run_loop, exec and
    engine.start. Returns (exit code, seconds, engine.stop results, new threads alive)."""
    from PySide6.QtCore import QTimer

    from variety.Util import Util
    from variety.core.engine import VarietyEngine

    app_mod = _app()
    monkeypatch.setattr(Util, "start_force_exit_thread", lambda delay: None)
    real_run_loop, real_exec, real_start = app_mod.run_loop, app_mod.exec_app, VarietyEngine.start
    real_stop = VarietyEngine.stop
    state = {"order": [], "stops": []}

    def run_loop(engine, app):
        state["order"].append("run_loop")
        QTimer.singleShot(500, engine.on_quit)
        return real_run_loop(engine, app)

    def exec_app(app):
        state["order"].append("exec")
        return real_exec(app)

    def start(self, *a, **k):
        state["order"].append("engine.start")
        return real_start(self, *a, **k)

    def stop(self, *a, **k):
        r = real_stop(self, *a, **k)
        state["stops"].append(r)
        return r

    monkeypatch.setattr(app_mod, "run_loop", run_loop)
    monkeypatch.setattr(app_mod, "exec_app", exec_app)
    monkeypatch.setattr(VarietyEngine, "start", start)
    monkeypatch.setattr(VarietyEngine, "stop", stop)

    def go():
        before = set(threading.enumerate())
        t0 = time.monotonic()
        with pytest.raises(SystemExit) as ex:
            app_mod.main(["--profile", str(tmp_path / "p")])
        took = time.monotonic() - t0
        end = time.monotonic() + 5
        while time.monotonic() < end:
            alive = [t for t in set(threading.enumerate()) - before if t.is_alive()]
            if not alive:
                break
            time.sleep(0.05)
        return ex.value.code, took, state, alive

    return go


def test_ap01_start_quit(live_main):
    """AP-01 [start_quit]: `main` exits 0 (`SystemExit(0)`) ≤ 20 s after
    `engine.on_quit`; `engine.stop()` ran; no thread the run started is alive."""
    code, took, state, alive = live_main()
    print("AP-01 [start_quit] %.2f s, stops %r" % (took, state["stops"]))
    assert code == 0, (code, state)
    assert took <= START_QUIT_S, took
    assert len(state["stops"]) == 1, state
    assert alive == [], alive


def test_n201_engine_start_inside_exec(live_main):
    """N2-01 (W2-SE1 N-2): order run_loop, exec, engine.start."""
    code, _took, state, _alive = live_main()
    assert state["order"][:3] == ["run_loop", "exec", "engine.start"], state["order"]
    assert code == 0, (code, state)
