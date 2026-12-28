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

"""The Scheduler seam and the threading rule.

One owner thread runs every callback. Any thread may submit work with
`call_soon` / `call_later`; the owner runs it. UIPort and EngineFacade
callbacks run only on the owner thread.

Run to completion: a callback runs to completion before the next
callback starts. `ThreadScheduler` runs one loop thread; `QtScheduler._drain`
is non-reentrant; `ManualScheduler` runs callbacks only from `advance` and
`run_pending`, which a callback must not call.

Delays are milliseconds, the unit of upstream `GObject.timeout_add`.

- `ManualScheduler`: virtual clock, runs nothing until `advance(ms)` or
  `run_pending()`; owner = the constructing thread. For tests and for
  synchronous drivers.
- `ThreadScheduler`: a loop thread; owner = that thread.

Injection: `set_current(s)` / `current()` is the one process-wide
current scheduler (module global `_current`), used only by the `Util` shims
and set by `variety/host.py`; engine code gets its
Scheduler by constructor. `current()` with none set raises `NoScheduler`.
`on_owner(f)`: calls to `f(*args)` are deferred to `current().call_soon`.

Both keep one queue ordered by `(due, seq)`; `call_soon` is due now, so FIFO
among `call_soon` and submission order among equal due times. A raising
callback is logged at ERROR with `exc_info` on this module's logger and the
loop continues (GLib drops a raising idle callback and goes on).
"""

import functools
import heapq
import itertools
import logging
import threading
import time
from typing import Any, Callable, Protocol, runtime_checkable

logger = logging.getLogger(__name__)

__all__ = ["Handle", "Scheduler", "ManualScheduler", "ThreadScheduler", "SchedulerStopped",
           "NoScheduler", "set_current", "current", "on_owner"]

_current = None


class NoScheduler(RuntimeError):
    """`current()` was called with no scheduler set."""


def set_current(scheduler):
    """Make `scheduler` the process-wide current scheduler (None clears it). Returns the previous one."""
    global _current
    previous, _current = _current, scheduler
    return previous


def current():
    """The current scheduler. Raises NoScheduler when none is set."""
    s = _current
    if s is None:
        raise NoScheduler("no current scheduler: call variety.core.scheduler.set_current() first")
    return s


def on_owner(f):
    """Decorator: a call `f(*args)` is deferred to `current().call_soon(f, *args)` and returns None."""

    @functools.wraps(f)
    def wrapped(*args):
        current().call_soon(f, *args)

    return wrapped


def _callback_name(fn):
    """A callback's name for a log line: its `__qualname__`, else its type's name. Never its
    `repr`: the `repr` of a bound method of a deleted `QObject` raises."""
    name = getattr(fn, "__qualname__", None)
    return name if isinstance(name, str) else type(fn).__name__


class SchedulerStopped(RuntimeError):
    """Work was submitted to a stopped ThreadScheduler."""


class Handle:
    """A scheduled call. Pass it to `Scheduler.cancel`."""

    __slots__ = ("due", "seq", "fn", "args", "_state")

    _PENDING, _RAN, _CANCELLED = 0, 1, 2

    def __init__(self, due, seq, fn, args):
        self.due = due
        self.seq = seq
        self.fn = fn
        self.args = args
        self._state = Handle._PENDING

    def __lt__(self, other):
        return (self.due, self.seq) < (other.due, other.seq)

    @property
    def pending(self):
        return self._state == Handle._PENDING

    def __repr__(self):
        state = ("pending", "ran", "cancelled")[self._state]
        return "<Handle #%d due=%r %s %s>" % (self.seq, self.due, getattr(self.fn, "__qualname__", self.fn), state)


@runtime_checkable
class Scheduler(Protocol):
    def call_soon(self, fn: Callable[..., Any], *args: Any) -> Handle:
        """Run `fn(*args)` on the owner thread as soon as possible, after every callback
        that is running or already due has returned. Callable from any thread."""
        ...

    def call_later(self, delay_ms: int, fn: Callable[..., Any], *args: Any) -> Handle:
        """Run `fn(*args)` on the owner thread after `delay_ms` milliseconds; never inside
        another callback."""
        ...

    def cancel(self, handle: Handle) -> bool:
        """Cancel a call that has not run. True if cancelled; False if it ran or was cancelled."""
        ...

    def owner_thread(self) -> int:
        """`threading.get_ident()` of the thread that runs callbacks."""
        ...


class _Queue:
    """The `(due, seq)` queue both schedulers share. Guarded by `self._cond`."""

    def __init__(self):
        self._cond = threading.Condition(threading.Lock())
        self._heap = []
        self._seq = itertools.count()

    def _push(self, due, fn, args):
        if not callable(fn):
            raise TypeError("%r is not callable" % (fn,))
        h = Handle(due, next(self._seq), fn, args)
        heapq.heappush(self._heap, h)
        return h

    def _pop_due(self, now):
        """Pop the first pending handle with due <= now, or None. Caller holds the lock."""
        while self._heap:
            h = self._heap[0]
            if h._state != Handle._PENDING:
                heapq.heappop(self._heap)
                continue
            if h.due > now:
                return None
            heapq.heappop(self._heap)
            h._state = Handle._RAN
            return h
        return None

    def cancel(self, handle):
        with self._cond:
            if handle._state != Handle._PENDING:
                return False
            handle._state = Handle._CANCELLED
            self._cond.notify_all()
            return True

    @staticmethod
    def _run(h):
        try:
            h.fn(*h.args)
        except Exception:
            logger.error("scheduled callback %s raised", _callback_name(h.fn), exc_info=True)


class ManualScheduler(_Queue):
    """Virtual-clock scheduler. Owner = the constructing thread. Inert until driven."""

    def __init__(self):
        super().__init__()
        self._now = 0
        self._owner = threading.get_ident()

    def owner_thread(self):
        return self._owner

    def now(self):
        """Virtual time in ms."""
        return self._now

    def call_soon(self, fn, *args):
        with self._cond:
            return self._push(self._now, fn, args)

    def call_later(self, delay_ms, fn, *args):
        with self._cond:
            return self._push(self._now + max(0, delay_ms), fn, args)

    def pending(self):
        """Pending handles in run order."""
        with self._cond:
            return sorted(h for h in self._heap if h._state == Handle._PENDING)

    def run_pending(self):
        """Run every call due at the current clock, including calls they add that are due now.

        Returns the number run.
        """
        n = 0
        while True:
            with self._cond:
                h = self._pop_due(self._now)
            if h is None:
                return n
            self._run(h)
            n += 1

    def advance(self, ms):
        """Move the clock by `ms`, running calls in due order as the clock passes them.

        The clock stands at each call's due time while it runs, so a call it
        schedules with `call_later(d)` is due `d` ms after it. Returns the number run.
        """
        if ms < 0:
            raise ValueError("cannot move the clock back")
        target = self._now + ms
        n = 0
        while True:
            with self._cond:
                h = self._pop_due(target)
                if h is None:
                    self._now = target
                    return n
                self._now = max(self._now, h.due)
            self._run(h)
            n += 1


class ThreadScheduler(_Queue):
    """A loop thread runs the queue. Owner = the loop thread (set by `start()`)."""

    def __init__(self, name="variety-scheduler"):
        super().__init__()
        self._name = name
        self._thread = None
        self._stopped = False

    def owner_thread(self):
        t = self._thread
        return t.ident if t is not None else None

    def start(self):
        with self._cond:
            if self._stopped:
                raise SchedulerStopped("scheduler was stopped")
            if self._thread is not None:
                raise RuntimeError("scheduler already started")
            self._thread = threading.Thread(target=self._loop, name=self._name, daemon=True)
        self._thread.start()

    def stop(self, timeout=None):
        """Stop the loop (pending calls are dropped) and join its thread. True if it exited."""
        with self._cond:
            self._stopped = True
            self._cond.notify_all()
        t = self._thread
        if t is None or t.ident == threading.get_ident():
            return True
        t.join(timeout)
        return not t.is_alive()

    def _submit(self, delay_ms, fn, args):
        with self._cond:
            if self._stopped:
                raise SchedulerStopped("scheduler was stopped")
            h = self._push(time.monotonic() + max(0, delay_ms) / 1000.0, fn, args)
            self._cond.notify_all()
            return h

    def call_soon(self, fn, *args):
        return self._submit(0, fn, args)

    def call_later(self, delay_ms, fn, *args):
        return self._submit(delay_ms, fn, args)

    def _loop(self):
        while True:
            with self._cond:
                while True:
                    if self._stopped:
                        return
                    # A Condition.wait timeout may return early: recheck due time on every wake.
                    now = time.monotonic()
                    h = self._pop_due(now)
                    if h is not None:
                        break
                    # _pop_due left a pending handle (not yet due) on top, or an empty heap.
                    nxt = self._heap[0].due if self._heap else None
                    self._cond.wait(None if nxt is None else max(0.0, nxt - now))
            self._run(h)
