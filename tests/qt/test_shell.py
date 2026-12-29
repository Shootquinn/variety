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

"""QSH-01..QSH-03, QSH-05, QSH-06: the Qt shell owner (`variety/qt/app.py` `run_loop`;
`variety/core/ui_port.py` `UIPort`; `variety/host.py` `make_ipc_handler`).

Interface this suite fixes:
- `variety.qt.shell.Shell(facade, ui_port, platform, scheduler, app)`, built on the GUI thread
  after the port. The module binds `ClipboardWatcher`, `Tray` and `QSystemTrayIcon` as module
  names and calls each once: `Shell.watcher` (on `app.clipboard()`), `Shell.tray`,
  `Shell.tray_icon`. It builds `Tray(facade, platform, scheduler, tray_icon, shell)` and sets
  `ui_port.shell` to itself. The `Tray` holds the icon (`Tray.icon`) and the Shell
  (`Tray.shell`) and no port; the port holds no `tray` and no
  `tray_icon`. `Shell.close()` calls `Tray.close()`, which cancels the tray's
  pending scheduler handles and hides the tray icon, then closes the watcher; a second call
  does nothing. After `Shell.close()` no handle that a part posted is pending.
- `Shell` members the port forwards to, one per `UIPort` member (15): `notify(title, message,
  icon, important)`, `refresh_tray(state)`, `alert(title, message, important)`,
  `thumbs_mark_active(file, position)`, `thumbs_add(kind, file, at_front)`,
  `thumbs_remove(file)`, `thumbs_toggle(kind)`, `thumbs_repaint()`, `options_changed()`,
  `server_status_changed()`, `add_sources(source_type, locations)`, `show_welcome()`,
  `ask_privacy()`, `show_preferences()`, `quit()`.
- `Shell` members the tray entries call: `show_preferences(page=None, focus_current=False)`,
  `show_about()`, `thumbs_toggle(kind)`, `thumbs_showing(kind)`.
- `QtUIPort.shell` is None until a `Shell` attaches (an attribute: UP-01 [members] holds the
  port's public methods at the 15 of `UIPort`). With a `Shell`, each of the 15 members checks
  the GUI thread, calls the `Shell` member once and returns its value. With none, each logs at
  INFO on the `variety` logger and returns its default (`add_sources` 0, `ask_privacy` False).
- `variety.qt.app` binds `Shell`; `run_loop(engine, ui, platform, app, scheduler)` builds
  `Shell(engine, ui, platform, scheduler, app)`, calls `exec_app(app)`, then `shell.close()`.
- `variety.qt._blocking.run_modal(dialog)` returns `dialog.exec()` (DL-09).
  `Shell.run_modal(dialog, *, hold_queue=False)` is its one caller in `variety/qt/**`: inside a
  scheduler callback (`QtScheduler.in_callback()` True) it raises `RuntimeError` before the
  dialog shows, unless `hold_queue=True`; it returns the dialog's code (QSH-06).
- The rig comes from `tests/qt/_builder.py` (`tests/qt/test_builder.py` holds its interface).
"""

import logging
import threading
import time
import typing

import pytest

from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

HOLD_S = 0.15  # the modal loop spins this long after the IPC handler has returned


def _members():
    """The 15 `UIPort` members, sorted."""
    from variety.core.ui_port import UIPort

    return sorted(typing.get_protocol_members(UIPort))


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
    `QSystemTrayIcon` once each and holds the results; the tray icon is hidden; the `Tray`
    holds that icon and the Shell and has no `ui_port` attribute; the port holds the Shell and
    no `tray` attribute; the Shell has the 15 members the port forwards to.
    The tray entries reach the Shell: Preferences `show_preferences()`, Quote Preferences
    `show_preferences(page="quotes_box")`, Where is it from?
    `show_preferences(focus_current=True)`, Donate `show_preferences(page="donate_box")` and
    `platform.open_url`, About `show_about()`, History `thumbs_toggle("history")` with the
    check mark from `thumbs_showing`. The seven members that only log take the port's
    arguments."""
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
    # `build_prefs`: `show_preferences` builds the dialog, which reads the
    # `variety.conf` of the process profile
    r = _builder.build_prefs(tmp_path / "profile", dialog=False)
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
        tray = shell.tray
        assert tray.icon is shell.tray_icon and tray.shell is shell
        assert not hasattr(tray, "ui_port"), tray.ui_port
        assert not shell.tray_icon.isVisible()
        assert port.shell is shell and not hasattr(port, "tray"), vars(port)
        assert not hasattr(port, "tray_icon"), vars(port)  # the Shell holds the tray icon
        assert tray.facade is r.engine and tray.platform is r.platform
        assert tray.scheduler is r.scheduler
        missing = [m for m in _members() if not callable(getattr(shell, m, None))]
        assert missing == [], missing

        calls, showing = [], {"history": True}
        monkeypatch.setattr(shell, "show_preferences",
                            lambda page=None, focus_current=False: calls.append(
                                ("show_preferences", page, focus_current)))
        monkeypatch.setattr(shell, "show_about", lambda: calls.append(("show_about",)))
        monkeypatch.setattr(shell, "thumbs_toggle",
                            lambda kind: calls.append(("thumbs_toggle", kind)))
        monkeypatch.setattr(shell, "thumbs_showing", lambda kind: showing.get(kind, False))
        for name in ("preferences", "quotes_preferences", "focus", "donate", "about", "history",
                     "selector"):
            tray.actions[name].trigger()
        assert calls == [("show_preferences", None, False),
                         ("show_preferences", "quotes_box", False),
                         ("show_preferences", None, True),
                         ("show_preferences", "donate_box", False),
                         ("show_about",), ("thumbs_toggle", "history"),
                         ("thumbs_toggle", "selector")], calls
        assert tray.actions["history"].isChecked() and not tray.actions["selector"].isChecked()
        assert len([c for c in r.platform.calls if c[0] == "open_url"]) == 1, r.platform.calls
        monkeypatch.undo()
        assert shell.thumbs_showing("history") is False
        shell.show_preferences()
        shell.show_preferences(page="quotes_box", focus_current=True)
        shell.show_about()
        port.thumbs_mark_active("f.jpg", 3)
        port.thumbs_add("history", "f.jpg", at_front=True)
        port.thumbs_remove("f.jpg")
        port.thumbs_toggle("history")
        port.thumbs_repaint()
        port.options_changed()
        port.server_status_changed()
    finally:
        r.close()


def test_qsh01_close(rig, monkeypatch):
    """QSH-01 [close]: a refresh with `auto_changed` and the icon option "None",
    then a notification, leave two pending handles (the 2 s re-enable and the hold release)
    and a visible icon. `close()` leaves none of the collected handles pending and hides the
    tray icon before it closes the watcher; a second `close()` calls nothing."""
    from variety.core.ui_port import TrayState

    shell = rig.shell
    monkeypatch.setattr(_shell_mod(), "tray_available", lambda: True)
    monkeypatch.setattr(shell.tray_icon, "showMessage", lambda *args, **kwargs: None)
    handles, call_later = [], rig.scheduler.call_later

    def collecting(*args, **kwargs):
        handles.append(call_later(*args, **kwargs))
        return handles[-1]

    monkeypatch.setattr(rig.scheduler, "call_later", collecting)
    order = []
    watcher_close = shell.watcher.close

    def close():
        order.append(("watcher", shell.tray_icon.isVisible()))
        watcher_close()

    shell.watcher.close = close
    shell.refresh_tray(TrayState(icon=None, auto_changed=True))
    shell.notify("t", "m")
    assert len(handles) == 2 and all(h.pending for h in handles), handles
    assert shell.tray_icon.isVisible()
    shell.close()
    assert [h for h in handles if h.pending] == [], handles
    assert order == [("watcher", False)], order
    assert not shell.tray_icon.isVisible()
    hides, cancels = [], []
    monkeypatch.setattr(shell.tray_icon, "hide", lambda: hides.append(1))
    monkeypatch.setattr(rig.scheduler, "cancel", lambda handle: cancels.append(handle))
    shell.close()
    assert (order, hides, cancels) == ([("watcher", False)], [], []), (order, hides, cancels)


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
    """One method per `UIPort` member, with the signature of the `Shell` member."""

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

    def thumbs_mark_active(self, file, position=None):
        self._record("thumbs_mark_active", file, position)

    def thumbs_add(self, kind, file, at_front=False):
        self._record("thumbs_add", kind, file, at_front)

    def thumbs_remove(self, file):
        self._record("thumbs_remove", file)

    def thumbs_toggle(self, kind):
        self._record("thumbs_toggle", kind)

    def thumbs_repaint(self):
        self._record("thumbs_repaint")

    def options_changed(self):
        self._record("options_changed")

    def server_status_changed(self):
        self._record("server_status_changed")

    def add_sources(self, source_type, locations):
        self._record("add_sources", source_type, list(locations))
        return 3

    def show_welcome(self):
        self._record("show_welcome")

    def ask_privacy(self):
        self._record("ask_privacy")
        return True

    def show_preferences(self, page=None, focus_current=False):
        self._record("show_preferences", page, focus_current)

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


def _port_calls(port, state):
    """{member: (call through the port, what the Shell member receives)} for the 15 members."""
    return {
        "notify": (lambda: port.notify("t", "m", "icon.png", True), ("t", "m", "icon.png", True)),
        "refresh_tray": (lambda: port.refresh_tray(state), (state,)),
        "alert": (lambda: port.alert("t", "m", warning=True), ("t", "m", True)),
        "thumbs_mark_active": (lambda: port.thumbs_mark_active("f.jpg", 3), ("f.jpg", 3)),
        "thumbs_add": (lambda: port.thumbs_add("history", "f.jpg", at_front=True),
                       ("history", "f.jpg", True)),
        "thumbs_remove": (lambda: port.thumbs_remove("f.jpg"), ("f.jpg",)),
        "thumbs_toggle": (lambda: port.thumbs_toggle("history"), ("history",)),
        "thumbs_repaint": (port.thumbs_repaint, ()),
        "options_changed": (port.options_changed, ()),
        "server_status_changed": (port.server_status_changed, ()),
        "add_sources": (lambda: port.add_sources("folder", ["a", "b"]), ("folder", ["a", "b"])),
        "show_welcome": (port.show_welcome, ()),
        "ask_privacy": (port.ask_privacy, ()),
        "show_preferences": (port.show_preferences, (None, False)),
        "quit": (port.quit, ()),
    }


def test_qsh02_forward(port):
    """QSH-02 [forward]: with a recording Shell attached, each member of
    `typing.get_protocol_members(UIPort)` (15) reaches the Shell once with
    its arguments on the GUI thread; `add_sources` and `ask_privacy` return the Shell's
    values; the port shows no box and does not quit by itself. Known-bad: a call from a
    worker thread raises `AssertionError` and does not reach the Shell."""
    from variety.core.ui_port import TrayState

    shell, state, me = _RecordingShell(), TrayState(), threading.get_ident()
    port.shell = shell
    table = _port_calls(port, state)
    assert sorted(table) == _members() and len(table) == 15, sorted(table)
    returned = {}
    for name in _members():
        call, received = table[name]
        del shell.calls[:]
        returned[name] = call()
        assert shell.calls == [(name, received, me)], (name, shell.calls)
    assert returned["add_sources"] == 3 and returned["ask_privacy"] is True, returned
    assert [n for n, v in returned.items()
            if v is not None and n not in ("add_sources", "ask_privacy")] == [], returned
    assert _Box.calls == [] and _Quit.calls == [], (_Box.calls, _Quit.calls)
    caught = []
    del shell.calls[:]

    def body():
        for name in _members():
            try:
                table[name][0]()
            except BaseException as e:  # noqa: BLE001 (the row reads the type)
                caught.append(e)

    t = threading.Thread(target=body)
    t.start()
    t.join(5)
    assert len(caught) == 15 and all(isinstance(e, AssertionError) for e in caught), caught
    assert shell.calls == [], shell.calls


def test_qsh02_unattached(port, caplog):
    """QSH-02 [unattached]: with no Shell each of the 15 members logs at INFO and raises
    nothing; `ask_privacy` returns False, `add_sources` 0; `port.shell` is None; no static
    box is called and `QCoreApplication.quit` is called once."""
    from variety.core.ui_port import TrayState

    silent, returned = [], {}
    table = _port_calls(port, TrayState())
    assert sorted(table) == _members()
    with caplog.at_level(logging.INFO, logger="variety"):
        for name in _members():
            caplog.clear()
            returned[name] = table[name][0]()
            if not [r for r in caplog.records if r.levelno == logging.INFO]:
                silent.append(name)
    assert silent == [], "members with no INFO record: %r" % silent
    assert returned["ask_privacy"] is False and returned["add_sources"] == 0, returned
    assert port.shell is None
    assert _Box.calls == [], _Box.calls  # `alert` shows no box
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


# ---- QSH-06 -----------------------------------------------------------------------------------

def test_qsh06_run_modal(rig, watchdog):  # noqa: F811
    """QSH-06: `Shell.run_modal(dialog)` inside a posted callback raises `RuntimeError` and the
    dialog is never visible; with `hold_queue=True` inside a posted callback it runs and
    returns the dialog's code (accepted by timer); from a Qt signal handler with no callback
    running it runs (rejected by timer); `QtScheduler.in_callback()` is True inside a callback
    and False outside. Known-bad (`s7_noguard`): with no guard the dialog opens inside the
    callback."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialog

    shell, scheduler = rig.shell, rig.scheduler
    assert scheduler.in_callback() is False
    out, seen = {}, []
    blocked = QDialog()
    poll = QTimer()
    poll.setInterval(10)

    def on_poll():  # a dialog that opened after all is seen, then rejected
        if blocked.isVisible():
            seen.append(True)
            blocked.reject()

    poll.timeout.connect(on_poll)

    def a():
        out["a_in_callback"] = scheduler.in_callback()
        poll.start()
        try:
            out["a"] = shell.run_modal(blocked)
        except RuntimeError as error:
            out["a"] = error

    scheduler.call_soon(a)
    assert spin(lambda: "a" in out), out
    spin(timeout=0.05)
    poll.stop()
    assert isinstance(out["a"], RuntimeError), out
    assert seen == [] and not blocked.isVisible(), seen
    assert out["a_in_callback"] is True

    held = QDialog()

    def b():
        QTimer.singleShot(50, lambda: (out.setdefault("b_visible", held.isVisible()),
                                       held.accept()))
        out["b"] = shell.run_modal(held, hold_queue=True)

    scheduler.call_soon(b)
    assert spin(lambda: "b" in out), out
    assert out["b"] == QDialog.DialogCode.Accepted and out["b_visible"] is True, out

    plain = QDialog()

    def on_signal():
        out["c_in_callback"] = scheduler.in_callback()
        QTimer.singleShot(50, lambda: (out.setdefault("c_visible", plain.isVisible()),
                                       plain.reject()))
        out["c"] = shell.run_modal(plain)

    QTimer.singleShot(0, on_signal)
    assert spin(lambda: "c" in out), out
    assert out["c"] == QDialog.DialogCode.Rejected and out["c_visible"] is True, out
    assert out["c_in_callback"] is False and scheduler.in_callback() is False


# ---- SD-01 ------------------------------------------------------------------------------------

class _Window:
    """A stand-in for a window of `Shell._windows`: records each call in `log`."""

    def __init__(self, name, log):
        self.name, self.log = name, log

    def shutdown(self):
        self.log.append((self.name, "shutdown"))

    def hide(self):
        self.log.append((self.name, "hide"))

    def deleteLater(self):
        self.log.append((self.name, "deleteLater"))


def _sd01_deadline(tmp_path, caplog, monkeypatch):
    """SD-01 [deadline]. `THUMBS_STOP_MS` 200 and one
    decode held on an event that a `threading.Timer` sets after 3.0 s."""
    import gc

    from PySide6.QtCore import QThreadPool

    import variety.qt.thumbs.loader as loader_mod
    from tests.qt import _builder, _thumbs

    shell_mod = _shell_mod()
    started, release, order = threading.Event(), threading.Event(), []
    decode = loader_mod.Loader.decode

    def held(self, path, breadth, horizontal):
        started.set()
        release.wait(10.0)
        return decode(self, path, breadth, horizontal)

    monkeypatch.setattr(loader_mod.Loader, "decode", held)
    monkeypatch.setattr(shell_mod, "THUMBS_STOP_MS", 200)
    r = _builder.build(tmp_path / "profile")
    app, scheduler = r.app, r.scheduler
    try:
        assert r.shell.pool.parent() is app  # known-bad `pool_unparented` fails here
        assert r.shell.pool.maxThreadCount() == shell_mod.THUMBS_THREADS == 4
        _thumbs.equip(r.engine, r.profile, used=_thumbs.images(tmp_path / "walls", 1))
        r.shell.thumbs_toggle("history")
        assert _thumbs.pump(r.scheduler, started.is_set)
        tray_close, wait = r.shell.tray.close, r.shell.pool.waitForDone
        r.shell.tray.close = lambda: (order.append("tray.close"), tray_close())[1]
        r.shell.pool.waitForDone = lambda *args: (order.append(("waitForDone",) + args),
                                                  wait(*args))[1]
        threading.Timer(3.0, release.set).start()
        with caplog.at_level(logging.DEBUG, logger="variety"):
            caplog.clear()  # the `ui.conf` default lines of the first show
            begin = time.monotonic()
            r.shell.close()
            took = time.monotonic() - begin
        assert took < 2.0, took  # known-bad `close_unbounded`
        assert order == ["tray.close", ("waitForDone", 200)], order  # `tray_after_wait`
        warnings = [rec for rec in caplog.records if rec.levelno >= logging.WARNING]
        assert len(warnings) == 1 and warnings[0].levelno == logging.WARNING \
            and 1 in warnings[0].args, [(rec.levelname, rec.getMessage()) for rec in warnings]
        assert not release.is_set()
        # the release of the Shell object while the job still runs
        del r.shell.tray.close, r.shell.pool.waitForDone, tray_close, wait
        _builder.SHELLS.remove(r.shell)
        r.port.shell = None
        begin = time.monotonic()
        del r
        gc.collect()
        released = time.monotonic() - begin
        pools = [p for p in app.findChildren(QThreadPool) if p.activeThreadCount() == 1]
        assert released < 0.5 and len(pools) == 1 and not release.is_set(), (released, pools)
        assert release.wait(10.0) and pools[0].waitForDone(10000)
    finally:
        release.set()
        for pool in app.findChildren(QThreadPool):  # the join, then the pool goes
            pool.waitForDone(10000)
            pool.deleteLater()
        _thumbs.settle(scheduler)
        scheduler.stop(1)


SD01_EXIT_STDERR = ("Fatal Python error", "QThread: Destroyed",
                    "Timers cannot be stopped from another thread", "Traceback")


def _sd01_exit(tmp_path):
    """SD-01 [exit]: one child run of
    `tests/qt/fixtures/sd01_exit.py` through `tests/_harness/child.py` (offscreen)."""
    import subprocess
    import sys
    from pathlib import Path

    clone = Path(__file__).resolve().parents[2]
    record = tmp_path / "record.txt"
    begin = time.monotonic()
    r = subprocess.run([sys.executable, str(clone / "tests" / "_harness" / "child.py"),
                        str(clone / "tests" / "qt" / "fixtures" / "sd01_exit.py"),
                        str(tmp_path / "profile"), str(record)],
                       capture_output=True, text=True, timeout=60, cwd=str(clone))
    wall = time.monotonic() - begin
    text = record.read_text(encoding="utf-8") if record.exists() else ""
    told = (r.returncode, wall, text, r.stderr[-3000:])
    assert r.returncode == 3, told
    stamps = dict(line.split(" ", 1) for line in text.splitlines())
    assert sorted(stamps) == ["close", "decode_end", "exit", "list_end"], told
    assert float(stamps["close"]) < 2.0, told
    # the process waited for both jobs after `sys.exit`: the red check `hard` writes neither
    assert float(stamps["decode_end"]) > float(stamps["exit"]), told
    assert float(stamps["list_end"]) > float(stamps["exit"]), told
    assert [line for line in SD01_EXIT_STDERR if line in r.stderr] == [], told
    assert wall < 30.0, told


@pytest.mark.parametrize("case", ["shutdown", "no_handles", "deadline", "exit"])
def test_sd01_shutdown(case, tmp_path, caplog, monkeypatch):
    """SD-01. [shutdown] `BaseDialog.shutdown()` exists and returns None;
    `PreferencesDialog.shutdown()` calls `binder.close()` once; `Shell.close()` calls
    `shutdown()`, then `hide()`, then `deleteLater()`, once each, on every window of
    `_windows` (two stand-ins and the Preferences dialog); the source of `Shell.close`
    holds no `preferences` name, attribute or string. [no_handles] `Shell.close()` during
    a History load of 40 files (with the pointer inside the strip and a
    hover handle pending): the window's pool has no active thread, the
    scheduler holds no pending handle (the loader's and the binder's among them), no
    delivery and no ERROR record arrives after. Known-bad `shutdown_skipped`
    (`Shell.close` without the `shutdown()` call) fails [no_handles].
    [deadline] with `THUMBS_STOP_MS` 200 and one decode held for
    3.0 s: the Shell's pool is a child of the application; `Shell.close()` returns in under
    2 s; `tray.close` ran before the one `pool.waitForDone(200)`; one WARNING record whose
    arguments hold the active thread count 1; the Shell's references dropped and
    `gc.collect()` return in under 0.5 s with the job still running on a pool the
    application holds; the node then joins that pool and deletes it. Known-bads
    `close_unbounded`, `pool_unparented`, `tray_after_wait`.
    [exit] (invariant) a child process with
    `THUMBS_STOP_MS` 200 and one `DecodeJob` and one `ListJob` both held for 2.0 s: the
    deadline passes, the child stops its scheduler and calls `sys.exit(3)`. The exit code is
    3; `Shell.close()` took under 2 s; each job wrote its end stamp after the stamp written
    before `sys.exit` (the process end waits for both jobs); stderr holds none of
    `SD01_EXIT_STDERR`; the child's wall time is under 30 s. Red check: the fixture with
    `hard` (`os._exit(3)`) writes no end stamp. Known-bad `post_unguarded`."""
    import ast
    import inspect
    import textwrap

    from tests.qt import _builder, _thumbs

    if case == "deadline":
        _sd01_deadline(tmp_path, caplog, monkeypatch)
        return
    if case == "exit":
        _sd01_exit(tmp_path)
        return
    shell_mod = _shell_mod()
    if case == "shutdown":
        from variety.qt.dialogs._parts import BaseDialog

        plain = BaseDialog("sd01", "SD-01")
        assert plain.shutdown() is None
        plain.deleteLater()
        r = _builder.build_prefs(tmp_path / "profile")
        try:
            log, prefs = [], r.prefs
            binder_close = prefs.binder.close
            prefs.binder.close = lambda: (log.append(("binder", "close")), binder_close())[1]
            prefs.shutdown()
            assert log == [("binder", "close")]
            del log[:]
            real = {name: getattr(prefs, name) for name in ("shutdown", "hide")}
            for name, call in real.items():
                setattr(prefs, name, lambda name=name, call=call: (
                    log.append(("preferences", name)), call())[1])
            r.shell._windows["sd01_a"] = _Window("a", log)
            r.shell._windows["sd01_b"] = _Window("b", log)
            r.shell.close()
            for name in ("a", "b"):
                assert [step for who, step in log if who == name] == [
                    "shutdown", "hide", "deleteLater"], log
            assert [step for who, step in log if who == "preferences"] == ["shutdown", "hide"]
            assert log.index(("binder", "close")) > log.index(("preferences", "shutdown"))
            assert r.shell._windows == {}
        finally:
            r.close()
        tree = ast.parse(textwrap.dedent(inspect.getsource(shell_mod.Shell.close)))
        named = [n for n in ast.walk(tree)
                 if (isinstance(n, ast.Name) and "preferences" in n.id)
                 or (isinstance(n, ast.Attribute) and "preferences" in n.attr)
                 or (isinstance(n, ast.Constant) and isinstance(n.value, str)
                     and "preferences" in n.value)]
        assert named == [], [ast.dump(n) for n in named]
        return
    r = _builder.build(tmp_path / "profile")
    try:
        files = _thumbs.images(tmp_path / "walls", 40)
        _thumbs.equip(r.engine, r.profile, used=files)
        r.shell.thumbs_toggle("history")
        assert _thumbs.pump(r.scheduler, lambda: _thumbs.window(r.shell) is not None)
        win = _thumbs.window(r.shell)
        pool, delivered = r.shell.pool, []  # the Shell's pool
        assert win.loader.pool is pool
        win.model.dataChanged.connect(lambda *args: delivered.append(args[0].row()))
        # The pointer inside the strip, one hover handle of the
        # window pending at the close
        _thumbs.pointer(win, "enter", 0.9)
        _thumbs.pointer(win, "move", 0.9)
        assert len(_thumbs.owned(r.scheduler, win)) == 1, _thumbs.pending(r.scheduler)
        with caplog.at_level(logging.DEBUG):
            r.shell.close()
            assert pool.activeThreadCount() == 0 and pool.waitForDone(0)
            assert _thumbs.pending(r.scheduler) == []
            at_close = len(delivered)
            _thumbs.settle(r.scheduler)
        assert len(delivered) == at_close, (at_close, len(delivered))
        assert _thumbs.pending(r.scheduler) == []
        assert [rec.getMessage() for rec in caplog.records
                if rec.levelno >= logging.ERROR] == []
    finally:
        r.close()
