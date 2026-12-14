"""Shared helpers for tests/qt (TP-6.3a): event-loop spin and host-state save/restore."""

import logging
import time

import pytest


def spin(pred=lambda: False, timeout=2.0):
    """Process Qt events on this (GUI) thread until `pred()` is true or `timeout` s pass.
    Returns `pred()`."""
    from PySide6.QtCore import QCoreApplication, QEventLoop

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents(QEventLoop.AllEvents, 20)
        if pred():
            return True
        time.sleep(0.002)
    return pred()


@pytest.fixture
def host_state(monkeypatch):
    """Profile globals, the `variety` logger's handlers and level, `Options.folders_provider`
    and the current scheduler are restored at test end (host.run changes them)."""
    from variety import profile as profile_mod
    from variety.core import scheduler as scheduler_mod
    from variety.Options import Options

    for name in ("__profile_path", "__default_path", "__profiles_root"):
        monkeypatch.setattr(profile_mod, name, getattr(profile_mod, name))
    log = logging.getLogger("variety")
    monkeypatch.setattr(log, "handlers", list(log.handlers))
    monkeypatch.setattr(log, "level", log.level)
    monkeypatch.setattr(Options, "folders_provider", Options.folders_provider)
    previous = scheduler_mod.current()
    yield
    scheduler_mod.set_current(previous)
