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

"""AP-01 and the engine start order: `variety.qt.app.main` on `variety.host.run` (`variety/host.py` `run`).

Interface this suite fixes: `variety.qt.app` binds `host` (the
`variety.host` module) and has `main(argv=None)`, `run_loop(engine, ui, platform, app,
scheduler)` (builds the parts that need the engine, then `exec_app(app)`; `host.run` calls its
`run_loop` argument as `run_loop(engine, ui, platform)`) and `exec_app(app)`
(`app.exec()`; the rows replace it). `main` reuses `QApplication.instance()` when one exists,
starts a `QtScheduler`, calls
`host.run(argv, scheduler=..., make_ui=..., run_loop=..., quiet_stream=True)` and leaves by
`sys.exit` with its result. In-process runs replace `variety.Util.Util.start_force_exit_thread`
(the engine's 15 s `os.kill`; the class `engine.py` imports) with a no-op.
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
    `make_ui()` → `QtUIPort`, `quiet_stream=True`; `run_loop(object(), <that port>,
    <FakePlatform>)` builds a `Shell` on that port, which holds the `Tray`, and calls `exec_app`
    once; `main` exits 0."""
    app_mod = _app()
    from variety.platform import get_platform
    from variety.qt.scheduler import QtScheduler
    from variety.qt.tray import Tray
    from variety.qt.ui_port import QtUIPort

    calls, execs, ports = [], [], []

    def run(argv, **kw):
        calls.append((list(argv), kw))
        s = kw["scheduler"]
        assert isinstance(s, QtScheduler), type(s)
        assert s.owner_thread() == threading.get_ident()
        ports.append(kw["make_ui"]())
        assert isinstance(ports[0], QtUIPort)
        assert ports[0].shell is None
        kw["run_loop"](object(), ports[0], get_platform())
        return 0

    monkeypatch.setattr(app_mod.host, "run", run)
    monkeypatch.setattr(app_mod, "exec_app", lambda app: execs.append(app) or 0)
    with pytest.raises(SystemExit) as ex:
        app_mod.main(["--profile", "x"])
    assert ex.value.code == 0, ex.value.code
    assert len(calls) == 1, calls
    assert calls[0][0] == ["--profile", "x"] and calls[0][1].get("quiet_stream") is True, calls
    assert len(execs) == 1, execs
    assert isinstance(ports[0].shell.tray, Tray), ports[0].shell  # no `port.tray`


@pytest.fixture
def live_main(tmp_path, monkeypatch, host_state):  # noqa: F811
    """`go(order)`: `app.main(["--profile", <tmp>])` in-process on FakePlatform; `run_loop`
    arms `QTimer.singleShot(500, engine.on_quit)`; `order` records run_loop, exec and
    engine.start. Returns (exit code, seconds, engine.stop results, new threads alive). The
    profile holds `.firstrun` before the start: a new profile opens the Welcome and Privacy Notice dialogs inside `engine.start`; the first
    run through the host is DL-03 [reject_host]."""
    from PySide6.QtCore import QTimer

    from variety.Util import Util
    from variety.core.engine import VarietyEngine

    app_mod = _app()
    monkeypatch.setattr(Util, "start_force_exit_thread", lambda delay: None)
    real_run_loop, real_exec, real_start = app_mod.run_loop, app_mod.exec_app, VarietyEngine.start
    real_stop = VarietyEngine.stop
    state = {"order": [], "stops": []}

    def run_loop(engine, ui, platform, app, scheduler):
        state["order"].append("run_loop")
        state["engine"] = engine
        QTimer.singleShot(500, engine.on_quit)
        try:
            return real_run_loop(engine, ui, platform, app, scheduler)
        finally:  # the tray the engine's port holds, as run_loop leaves it
            tray = engine.ui_port.shell.tray  # the port holds the Shell, no part
            state["tray"] = (tray, tray is not None and tray.icon.isVisible())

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
        (tmp_path / "p").mkdir()
        (tmp_path / "p" / ".firstrun").write_text("", encoding="utf-8")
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
    `engine.on_quit`; `engine.stop()` ran; no thread the run started is alive. The engine's
    port holds a `Tray` whose icon is hidden when `run_loop` returns."""
    from variety.qt.tray import Tray

    code, took, state, alive = live_main()
    print("AP-01 [start_quit] %.2f s, stops %r" % (took, state["stops"]))
    assert code == 0, (code, state)
    assert took <= START_QUIT_S, took
    assert len(state["stops"]) == 1, state
    assert alive == [], alive
    tray, icon_visible = state["tray"]
    assert isinstance(tray, Tray), tray
    assert icon_visible is False


def test_n201_engine_start_inside_exec(live_main):
    """Engine start order: run_loop, exec, engine.start."""
    code, _took, state, _alive = live_main()
    assert state["order"][:3] == ["run_loop", "exec", "engine.start"], state["order"]
    assert code == 0, (code, state)
