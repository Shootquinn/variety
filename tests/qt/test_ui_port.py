"""UP-01: `variety.qt.ui_port.QtUIPort` (TP-6.3a a1; gameplan 6.3; Threading rule).

Interface this suite fixes (DECLARED, red stage S9b): `QtUIPort(scheduler)` (no engine,
W2-SE1 N-2); every member asserts `threading.get_ident() == scheduler.owner_thread()`. From
7.1a2 the module binds no `QMessageBox` (the alert box is `Shell.alert`'s, QAL-01); the
stand-in is still set on the module, so a static box call that came back would be recorded.
"""

import threading

import pytest


class _Box:
    """`QMessageBox` stand-in: records `warning` / `information` calls; no dialog."""

    calls = []

    @classmethod
    def warning(cls, *args, **kwargs):
        cls.calls.append(("warning", args, kwargs))

    @classmethod
    def information(cls, *args, **kwargs):
        cls.calls.append(("information", args, kwargs))


@pytest.fixture
def port(monkeypatch):
    from variety.qt import ui_port as ui_port_mod
    from variety.qt.scheduler import QtScheduler

    _Box.calls = []
    monkeypatch.setattr(ui_port_mod, "QMessageBox", _Box, raising=False)
    s = QtScheduler()
    s.start()
    yield ui_port_mod.QtUIPort(s)
    s.stop(1)


def _methods(cls):
    return {n for n, v in vars(cls).items() if callable(v) and not n.startswith("_")}


def test_up01_members():
    """UP-01 [members]: public members equal the `UIPort` protocol's 15 (HM-02 rule)."""
    from variety.core.ui_port import UIPort
    from variety.qt.ui_port import QtUIPort

    want = _methods(UIPort)
    assert len(want) == 15, sorted(want)
    assert _methods(QtUIPort) == want, sorted(_methods(QtUIPort) ^ want)


def test_up01_gui_thread(port):
    """UP-01 [gui_thread] (zero): `notify` on the GUI thread raises nothing."""
    port.notify("Variety", "message")


def test_up01_worker(port):
    """UP-01 [worker] (known-bad): `alert` from a worker thread → `AssertionError` naming the
    thread rule; no dialog call."""
    caught = []

    def body():
        try:
            port.alert("Copy failed", "m", warning=True)
        except BaseException as e:  # noqa: BLE001 (the row reads the type)
            caught.append(e)

    t = threading.Thread(target=body)
    t.start()
    t.join(5)
    assert len(caught) == 1 and isinstance(caught[0], AssertionError), caught
    assert "thread" in str(caught[0]).lower(), str(caught[0])
    assert _Box.calls == [], _Box.calls
