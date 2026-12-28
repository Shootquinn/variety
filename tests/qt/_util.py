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

"""Shared helpers for tests/qt: event-loop spin and host-state save/restore."""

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
    level = log.level
    monkeypatch.setattr(Options, "folders_provider", Options.folders_provider)
    previous = scheduler_mod.current()
    yield
    scheduler_mod.set_current(previous)
    # `setLevel` clears the logger's `isEnabledFor` cache; an attribute patch of
    # `level` leaves the answer a test cached (`b86b6ae`)
    log.setLevel(level)


def offscreen_screen_args(config):
    """The `child.py` argv tail that gives a child the offscreen screen of `config`
    (CS-13 [config_path]): `["-platform", "offscreen:configfile=<config>"]`.
    `config` is a path relative to the clone. A path that holds a colon raises `ValueError`:
    a drive-letter path kills the process with exit 0xC0000409 and no output."""
    config = str(config)
    if ":" in config:
        raise ValueError("offscreen config path %r holds a colon; pass a path relative to "
                         "the clone" % config)
    return ["-platform", "offscreen:configfile=" + config]


def _luminance(color):
    """WCAG 2 relative luminance of a `QColor`."""
    parts = []
    for value in (color.redF(), color.greenF(), color.blueF()):
        parts.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    """WCAG 2 contrast ratio of two `QColor`s, 1.0 .. 21.0."""
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def best_row_contrast(image, background):
    """The contrast against the `QColor` `background` of the best pixel row of the
    `QImage` `image`: per row the lowest ratio over the middle half of the columns, then
    the highest row."""
    columns = range(image.width() // 4, max(image.width() * 3 // 4, image.width() // 4 + 1))
    return max(min(contrast(image.pixelColor(x, y), background) for x in columns)
               for y in range(image.height()))


WATCHDOG_MS = 5000


@pytest.fixture
def watchdog():
    """Armed before any row that reaches `exec` or leaves
    a dialog open. A `QTimer` rejects every visible top-level each 5 s (a second modal opened
    after the first shot is rejected by the next one); the test then fails at teardown with the
    class names it found. Teardown also closes any top-level a row left visible."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    fired = []

    def _visible():
        return [w for w in QApplication.topLevelWidgets() if w.isVisible()]

    def _reject_all():
        tops = _visible()
        if tops:
            fired.append([type(w).__name__ for w in tops])
        for w in tops:
            getattr(w, "reject", w.close)()

    timer = QTimer()
    timer.timeout.connect(_reject_all)
    timer.start(WATCHDOG_MS)
    yield timer
    timer.stop()
    for w in _visible():
        w.close()
    if fired:
        pytest.fail("watchdog: top-levels still open after %d ms: %r" % (WATCHDOG_MS, fired),
                    pytrace=False)
