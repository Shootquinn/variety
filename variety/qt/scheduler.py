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

"""`QtScheduler`: the Scheduler on the Qt GUI thread (QS-01; Threading rule;
`variety/core/scheduler.py` `Scheduler`, `Handle`, `SchedulerStopped`).

Build it on the GUI thread; `start()` makes the calling thread the owner. `call_soon` and
`call_later(delay_ms, ...)` from any thread push a `Handle` onto the `(due, seq)` queue shared
with `ThreadScheduler` and emit a queued signal to a `QObject` on the GUI thread. The slot runs
every due handle in `(due, seq)` order, then arms one single-shot `QTimer` for the next due
handle: `Qt.TimerType.PreciseTimer` when it is less than `PRECISE_BELOW_MS` (1,000) ahead (the
default `CoarseTimer` fired a 50 ms timer at 48.5 ms), `CoarseTimer` otherwise
(QS-03; Qt registers a `PreciseTimer` on Windows as a 1 ms multimedia
timer whatever the interval, `qeventdispatcher_win.cpp:364-368`, and the 2 s text-size poll
keeps one handle pending for the life of the process). The type is set at each arming; a
timer that fires before the due time re-arms. `cancel` marks the
handle; it never runs. `stop(timeout)` drops every pending handle; later posts raise
`SchedulerStopped`. A raising callback is logged and the loop goes on (`_Queue._run`).

Run to completion (QS-02): the drain is not reentrant. While a callback runs,
`_draining` is True; a wake or a timer shot delivered by a nested event loop (a modal `exec`
inside the callback) returns at once, and the handles it would have run wait for the callback
to return. The outer drain then runs every due handle and arms the timer. `_draining` is
cleared in a `finally`; a drain that an exception ends before the timer is armed posts one
wake when the queue is not empty. Count rule (QS-02 [idle]): the drains that pass
the guard = submissions + timer shots + at most one per such exception; an idle queue with
a handle 10 s ahead runs no drain. `in_callback()` returns `_draining` (a method of this
class; the `Scheduler` Protocol has no such member): `Shell.run_modal` reads it (QSH-06).
"""

import math
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from variety.core.scheduler import SchedulerStopped, _Queue

PRECISE_BELOW_MS = 1000  # a nearer handle arms a `PreciseTimer`, any other a `CoarseTimer`


class _Waker(QObject):
    """Lives on the GUI thread; `wake` is delivered there by queued connection."""

    wake = Signal()

    def __init__(self, drain):
        super().__init__()
        self._drain = drain
        self.wake.connect(self._on_wake, Qt.ConnectionType.QueuedConnection)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._on_wake)

    @Slot()
    def _on_wake(self):
        self._drain()


class QtScheduler(_Queue):
    """Scheduler whose owner is the Qt GUI thread (the thread that calls `start()`)."""

    def __init__(self):
        super().__init__()
        self._owner = None
        self._stopped = False
        self._draining = False
        self._waker = _Waker(self._drain)

    def owner_thread(self):
        return self._owner

    def in_callback(self):
        """True while a scheduler callback runs on the GUI thread."""
        return self._draining

    def start(self):
        with self._cond:
            if self._stopped:
                raise SchedulerStopped("scheduler was stopped")
            if self._owner is not None:
                raise RuntimeError("scheduler already started")
            self._owner = threading.get_ident()

    def stop(self, timeout=None):
        """Drop every pending handle and refuse later posts. True (no thread to join)."""
        with self._cond:
            self._stopped = True
            for h in self._heap:
                h._state = h._CANCELLED
            self._heap.clear()
        if threading.get_ident() == self._owner:
            self._waker.timer.stop()
        else:
            self._waker.wake.emit()  # the owner's drain stops the timer
        return True

    def _submit(self, delay_ms, fn, args):
        with self._cond:
            if self._stopped:
                raise SchedulerStopped("scheduler was stopped")
            h = self._push(time.monotonic() + max(0, delay_ms) / 1000.0, fn, args)
        self._waker.wake.emit()
        return h

    def call_soon(self, fn, *args):
        return self._submit(0, fn, args)

    def call_later(self, delay_ms, fn, *args):
        return self._submit(delay_ms, fn, args)

    def _drain(self):
        """GUI thread: one drain at a time. A call that arrives while a callback runs
        returns; the running drain picks up what it would have run."""
        if self._draining:
            return
        self._draining = True
        armed = False
        try:
            self._run_due()
            armed = True
        finally:
            self._draining = False
            if not armed:
                with self._cond:
                    pending = bool(self._heap) and not self._stopped
                if pending:
                    self._waker.wake.emit()

    def _run_due(self):
        """Run the due handles in order, then arm the timer for the next one."""
        while True:
            with self._cond:
                if self._stopped:
                    self._waker.timer.stop()
                    return
                now = time.monotonic()
                h = self._pop_due(now)
                if h is None:
                    nxt = self._heap[0].due if self._heap else None
                    break
            self._run(h)
        if nxt is None:
            self._waker.timer.stop()
        else:
            ms = max(0, math.ceil((nxt - now) * 1000.0))
            self._waker.timer.setTimerType(Qt.TimerType.PreciseTimer if ms < PRECISE_BELOW_MS
                                           else Qt.TimerType.CoarseTimer)
            self._waker.timer.start(ms)
