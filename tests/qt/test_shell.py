"""QSH-01..QSH-03, QSH-05: the Qt shell owner (TP-7.1a; QO-1; W2-SE1 F-2; `variety/qt/app.py`
`run_loop`; `variety/core/ui_port.py` `UIPort`; `variety/host.py` `make_ipc_handler`).

Interface this suite fixes (DECLARED, red stage S3):
- `variety.qt.shell.Shell(facade, ui_port, platform, scheduler, app)`, built on the GUI thread
  after the port. The module binds `ClipboardWatcher`, `Tray` and `QSystemTrayIcon` as module
  names and calls each once: `Shell.watcher` (on `app.clipboard()`), `Shell.tray`,
  `Shell.tray_icon`. It sets `ui_port.tray_icon` to its icon and `ui_port.shell` to itself;
  the `Tray` attaches itself as `ui_port.tray` as before. `Shell.close()` hides the tray icon,
  then closes the watcher; a second call does nothing.
- `Shell` members the port forwards to: `notify(title, message, icon, important)`,
  `refresh_tray(state)`, `alert(title, message, important)`, `add_sources(source_type,
  locations)`, `show_welcome()`, `ask_privacy()`, `show_preferences()`, `quit()`.
- `QtUIPort.shell` is None until a `Shell` attaches (an attribute: UP-01 [members] holds the
  port's public methods at the 15 of `UIPort`). With a `Shell`, each of the 8 members checks the
  GUI thread, calls the `Shell` member once and returns its value. With none, each logs at INFO
  on the `variety` logger and returns its default (`add_sources` 0, `ask_privacy` False).
- `variety.qt.app` binds `Shell`; `run_loop(engine, ui, platform, app, scheduler)` builds
  `Shell(engine, ui, platform, scheduler, app)`, calls `exec_app(app)`, then `shell.close()`.
- `variety.qt._blocking.run_modal(dialog)` returns `dialog.exec()` (harness rule 16, DL-09).
- The rig comes from `tests/qt/_builder.py` (`tests/qt/test_builder.py` holds its interface).
"""

import logging
import threading
import time

import pytest

from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

FORWARDED = ("notify", "refresh_tray", "alert", "add_sources", "show_welcome", "ask_privacy",
             "show_preferences", "quit")
HOLD_S = 0.15  # the modal loop spins this long after the IPC handler has returned


def _shell_mod():
    import variety.qt.shell as shell_mod

    return shell_mod


@pytest.fixture
def rig(tmp_path):
    """The builder's rig: `app`, `scheduler`, `engine`, `platform`, `port`, `shell`."""
    _shell_mod()
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


# ---- QSH-01 -----------------------------------------------------------------------------------

def test_qsh01_parts(tmp_path, monkeypatch):
    """QSH-01 [parts]: `Shell(...)` from the builder calls `ClipboardWatcher`, `Tray` and
    `QSystemTrayIcon` once each and holds the results; the port's tray icon is the Shell's and
    is hidden; the port holds the Shell and its Tray; the Shell has the 8 members the port
    forwards to."""
    shell_mod = _shell_mod()
    from PySide6.QtWidgets import QSystemTrayIcon

    from tests.qt import _builder
    from variety.qt.clipboard import ClipboardWatcher
    from variety.qt.tray import Tray

    built = {"ClipboardWatcher": [], "Tray": [], "QSystemTrayIcon": []}
    for name in built:
        def make(*args, _real=getattr(shell_mod, name), _name=name, **kwargs):
            built[_name].append(_real(*args, **kwargs))
            return built[_name][-1]

        monkeypatch.setattr(shell_mod, name, make)
    r = _builder.build(tmp_path / "profile")
    try:
        shell, port = r.shell, r.port
        assert isinstance(shell, shell_mod.Shell), type(shell)
        assert {name: len(made) for name, made in built.items()} == {
            "ClipboardWatcher": 1, "Tray": 1, "QSystemTrayIcon": 1}, built
        assert shell.watcher is built["ClipboardWatcher"][0]
        assert isinstance(shell.watcher, ClipboardWatcher), type(shell.watcher)
        assert shell.tray is built["Tray"][0] and isinstance(shell.tray, Tray), type(shell.tray)
        assert isinstance(shell.tray_icon, QSystemTrayIcon), type(shell.tray_icon)
        assert shell.tray_icon is built["QSystemTrayIcon"][0]
        assert port.tray_icon is shell.tray_icon and shell.tray.icon is shell.tray_icon
        assert not shell.tray_icon.isVisible()
        assert port.shell is shell and port.tray is shell.tray
        assert shell.tray.facade is r.engine and shell.tray.platform is r.platform
        missing = [m for m in FORWARDED if not callable(getattr(shell, m, None))]
        assert missing == [], missing
    finally:
        r.close()


def test_qsh01_close(rig):
    """QSH-01 [close]: with the icon shown, `close()` hides the tray icon before it closes the
    watcher; a second `close()` calls nothing."""
    shell = rig.shell
    order = []
    watcher_close = shell.watcher.close

    def close():
        order.append(("watcher", shell.tray_icon.isVisible()))
        watcher_close()

    shell.watcher.close = close
    shell.tray_icon.show()
    assert shell.tray_icon.isVisible()
    shell.close()
    assert order == [("watcher", False)], order
    assert not shell.tray_icon.isVisible()
    shell.close()
    assert order == [("watcher", False)], order


# ---- QSH-02 -----------------------------------------------------------------------------------

class _Box:
    """`QMessageBox` stand-in on `variety.qt.ui_port`: no dialog at `f0fece5` or later."""

    calls = []

    @classmethod
    def warning(cls, *args, **kwargs):
        cls.calls.append(("warning", args, kwargs))

    @classmethod
    def information(cls, *args, **kwargs):
        cls.calls.append(("information", args, kwargs))


class _Quit:
    """`QCoreApplication` stand-in on `variety.qt.ui_port`."""

    calls = []

    @classmethod
    def quit(cls):
        cls.calls.append("quit")


class _RecordingShell:
    def __init__(self):
        self.calls = []

    def _record(self, name, *args):
        self.calls.append((name, args, threading.get_ident()))

    def notify(self, title, message="", icon=None, important=False):
        self._record("notify", title, message, icon, important)

    def refresh_tray(self, state):
        self._record("refresh_tray", state)

    def alert(self, title, message, important=False):
        self._record("alert", title, message, important)

    def add_sources(self, source_type, locations):
        self._record("add_sources", source_type, list(locations))
        return 3

    def show_welcome(self):
        self._record("show_welcome")

    def ask_privacy(self):
        self._record("ask_privacy")
        return True

    def show_preferences(self):
        self._record("show_preferences")

    def quit(self):
        self._record("quit")


@pytest.fixture
def port(monkeypatch):
    """A `QtUIPort` on a started `QtScheduler`, no Shell; the module's `QMessageBox` and
    `QCoreApplication` names are stand-ins and `tray_available()` is False."""
    from variety.qt import ui_port as ui_port_mod
    from variety.qt.scheduler import QtScheduler

    _Box.calls, _Quit.calls = [], []
    monkeypatch.setattr(ui_port_mod, "QMessageBox", _Box, raising=False)
    monkeypatch.setattr(ui_port_mod, "QCoreApplication", _Quit, raising=False)
    monkeypatch.setattr(ui_port_mod, "tray_available", lambda: False, raising=False)
    s = QtScheduler()
    s.start()
    yield ui_port_mod.QtUIPort(s)
    s.stop(1)


def _call_all(port, state):
    """Call the 8 forwarded members; returns {member: return value}."""
    return {
        "notify": port.notify("t", "m", "icon.png", True),
        "refresh_tray": port.refresh_tray(state),
        "alert": port.alert("t", "m", warning=True),
        "add_sources": port.add_sources("folder", ["a", "b"]),
        "show_welcome": port.show_welcome(),
        "ask_privacy": port.ask_privacy(),
        "show_preferences": port.show_preferences(),
        "quit": port.quit(),
    }


def test_qsh02_forward(port):
    """QSH-02 [forward]: with a recording Shell attached, each of the 8 members reaches the
    Shell once with its arguments on the GUI thread; `add_sources` and `ask_privacy` return the
    Shell's values; the port shows no box and does not quit by itself. Known-bad: a call from a
    worker thread raises `AssertionError` and does not reach the Shell."""
    from variety.core.ui_port import TrayState

    shell, state, me = _RecordingShell(), TrayState(), threading.get_ident()
    port.shell = shell
    returned = _call_all(port, state)
    assert shell.calls == [
        ("notify", ("t", "m", "icon.png", True), me),
        ("refresh_tray", (state,), me),
        ("alert", ("t", "m", True), me),
        ("add_sources", ("folder", ["a", "b"]), me),
        ("show_welcome", (), me),
        ("ask_privacy", (), me),
        ("show_preferences", (), me),
        ("quit", (), me),
    ], shell.calls
    assert [name for name, _args, _thread in shell.calls] == list(FORWARDED)
    assert returned["add_sources"] == 3 and returned["ask_privacy"] is True, returned
    assert _Box.calls == [] and _Quit.calls == [], (_Box.calls, _Quit.calls)
    caught = []

    def body():
        try:
            port.show_preferences()
        except BaseException as e:  # noqa: BLE001 (the row reads the type)
            caught.append(e)

    t = threading.Thread(target=body)
    t.start()
    t.join(5)
    assert len(caught) == 1 and isinstance(caught[0], AssertionError), caught
    assert len(shell.calls) == 8, shell.calls


def test_qsh02_unattached(port, caplog):
    """QSH-02 [unattached]: with no Shell each of the 8 members logs at INFO and raises
    nothing; `ask_privacy` returns False, `add_sources` 0; `port.shell` is None; no static
    box is called and `QCoreApplication.quit` is called once."""
    from variety.core.ui_port import TrayState

    silent, returned = [], {}
    state = TrayState()
    calls = {
        "notify": lambda: port.notify("t", "m"),
        "refresh_tray": lambda: port.refresh_tray(state),
        "alert": lambda: port.alert("t", "m"),
        "add_sources": lambda: port.add_sources("folder", ["a"]),
        "show_welcome": port.show_welcome,
        "ask_privacy": port.ask_privacy,
        "show_preferences": port.show_preferences,
        "quit": port.quit,
    }
    assert tuple(calls) == FORWARDED
    with caplog.at_level(logging.INFO, logger="variety"):
        for name, call in calls.items():
            caplog.clear()
            returned[name] = call()
            if not [r for r in caplog.records if r.levelno == logging.INFO]:
                silent.append(name)
    assert silent == [], "members with no INFO record: %r" % silent
    assert returned["ask_privacy"] is False and returned["add_sources"] == 0, returned
    assert port.shell is None
    assert _Box.calls == [], _Box.calls  # S4 FIX-3, C-6: `alert` shows no box
    assert _Quit.calls == ["quit"], _Quit.calls  # and `quit` still ends the loop


# ---- QSH-03 -----------------------------------------------------------------------------------

def test_qsh03_run_loop_builds_one_shell(monkeypatch):
    """QSH-03: with `Shell` replaced by a recorder in `variety.qt.app`, `run_loop` constructs it
    once with `(engine, ui, platform, scheduler, app)`, runs `exec_app(app)`, closes the Shell
    and returns the loop's code; it builds no `Tray` and no `ClipboardWatcher` itself."""
    import variety.qt.app as app_mod

    events = []

    class Recorder:
        def __init__(self, facade, ui_port, platform, scheduler, app):
            events.append(("Shell", (facade, ui_port, platform, scheduler, app)))

        def close(self):
            events.append(("close",))

    def built_here(name):
        def make(*args, **kwargs):
            events.append((name,))
            raise AssertionError("run_loop built a %s itself" % name)

        return make

    monkeypatch.setattr(app_mod, "Shell", Recorder)
    monkeypatch.setattr(app_mod, "Tray", built_here("Tray"), raising=False)
    monkeypatch.setattr(app_mod, "ClipboardWatcher", built_here("ClipboardWatcher"),
                        raising=False)
    monkeypatch.setattr(app_mod, "exec_app", lambda app: events.append(("exec", app)) or 7)
    engine, ui, platform, app, scheduler = (object() for _ in range(5))
    assert app_mod.run_loop(engine, ui, platform, app, scheduler) == 7
    assert events == [("Shell", (engine, ui, platform, scheduler, app)), ("exec", app),
                      ("close",)], events


# ---- QSH-05 -----------------------------------------------------------------------------------

def _ipc_during_modal(argvs):
    """A scheduler callback (the stand-in for `engine.start`) runs a fixture `QDialog` through
    `_blocking.run_modal`. Once the dialog is visible a thread calls the `make_ipc_handler`
    handler with each of `argvs`; `HOLD_S` after the thread has ended the dialog is accepted.
    Returns `(order, facts)`: `order` holds `("start-enter",)`, `("start-exit",)` and one
    `("dispatch", argv, initial_run, thread)` per dispatch; `facts` holds `while_open` (the
    dispatches seen just before the accept), `visible`, `replies` and `result`."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialog

    from variety.qt import _blocking

    from tests.qt import _builder
    from variety import host
    from variety.qt.scheduler import QtScheduler

    s = QtScheduler()
    s.start()
    order, facts, state = [], {}, {"thread": None, "ended": None}
    engine = _builder.FakeEngine(scheduler=s)
    engine.query = lambda argv: ""
    engine.dispatch = lambda argv, initial_run: order.append(
        ("dispatch", list(argv), initial_run, threading.get_ident()))
    handler = host.make_ipc_handler(engine)
    dialog = QDialog()
    poll = QTimer()
    poll.setInterval(10)

    def on_poll():
        if state["thread"] is None:
            if dialog.isVisible():
                state["thread"] = threading.Thread(
                    target=lambda: facts.update(replies=[handler(list(a)) for a in argvs]))
                state["thread"].start()
        elif state["thread"].is_alive():
            return
        elif state["ended"] is None:
            state["ended"] = time.monotonic()
        elif time.monotonic() - state["ended"] >= HOLD_S:
            poll.stop()
            facts["while_open"] = [e for e in order if e[0] == "dispatch"]
            facts["visible"] = dialog.isVisible()
            dialog.accept()

    def start():
        order.append(("start-enter",))
        poll.start()
        facts["result"] = _blocking.run_modal(dialog)
        order.append(("start-exit",))

    poll.timeout.connect(on_poll)
    try:
        s.call_soon(start)
        spin(lambda: ("start-exit",) in order and len(order) == 2 + len(argvs), timeout=4)
    finally:
        poll.stop()
        s.stop(1)
    return order, facts


def test_qsh05_welcome(watchdog):  # noqa: F811
    """QSH-05 [welcome]: a handler call with `["--next"]` while the modal dialog is open →
    0 dispatches while it is open; 1 after the callback returns, on the GUI thread, with
    `initial_run` False; the handler's reply is `""`."""
    from PySide6.QtWidgets import QDialog

    order, facts = _ipc_during_modal([["--next"]])
    assert facts.get("visible") is True and facts.get("replies") == [""], facts
    assert facts["while_open"] == [], facts
    assert order == [("start-enter",), ("start-exit",),
                     ("dispatch", ["--next"], False, threading.get_ident())], order
    assert facts["result"] == QDialog.DialogCode.Accepted, facts


def test_qsh05_order(watchdog):  # noqa: F811
    """QSH-05 [order]: two handler calls while the dialog is open → both dispatched after the
    callback returns, in call order."""
    order, facts = _ipc_during_modal([["--next"], ["--previous"]])
    assert facts.get("visible") is True and facts.get("replies") == ["", ""], facts
    assert facts["while_open"] == [], facts
    assert [e[:2] for e in order] == [("start-enter",), ("start-exit",),
                                      ("dispatch", ["--next"]),
                                      ("dispatch", ["--previous"])], order
