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

"""SC-01..SC-09: the Scheduler contract.

SC-01..SC-07 run on both schedulers (`manual`, `thread`); the parity is the
zero control. Delays are milliseconds, upstream `GObject.timeout_add`'s unit.
The scheduler module is imported inside the fixture, so a missing module fails
each case on its own.
"""

import importlib
import logging
import threading
import time

import pytest

WAIT_S = 5.0


def _module():
    return importlib.import_module("variety.core.scheduler")


class _Driver:
    """Runs a scheduler's due work the same way for both kinds."""

    def __init__(self, kind, sched):
        self.kind = kind
        self.s = sched

    def drain(self, ms=0):
        """Manual: advance the clock by `ms` and run what is due. Thread: let `ms` pass."""
        if self.kind == "manual":
            self.s.advance(ms)
            self.s.run_pending()
        elif ms:
            time.sleep(ms / 1000.0)

    def flush(self):
        """Wait until every callback submitted before this call has run (FIFO tail)."""
        if self.kind == "manual":
            self.s.run_pending()
            return
        done = threading.Event()
        self.s.call_soon(done.set)
        assert done.wait(WAIT_S), "ThreadScheduler did not run a call_soon within %.0f s" % WAIT_S

    def wait_for(self, cond, ms_budget=0):
        if self.kind == "manual":
            self.drain(ms_budget)
            return cond()
        deadline = time.monotonic() + WAIT_S + ms_budget / 1000.0
        while time.monotonic() < deadline:
            if cond():
                return True
            time.sleep(0.005)
        return cond()


@pytest.fixture(params=["manual", "thread"])
def drv(request):
    mod = _module()
    if request.param == "manual":
        yield _Driver("manual", mod.ManualScheduler())
        return
    s = mod.ThreadScheduler()
    s.start()
    try:
        yield _Driver("thread", s)
    finally:
        s.stop(2.0)


def test_sc01_call_soon_runs_on_owner(drv):
    """SC-01: call_soon runs fn(*args) once, on the owner thread."""
    got = []
    drv.s.call_soon(lambda a, b: got.append((a, b, threading.get_ident())), 1, "x")
    drv.flush()
    drv.flush()  # a second flush: still exactly one call
    assert got == [(1, "x", drv.s.owner_thread())]


def test_sc02_call_soon_fifo(drv):
    """SC-02: call_soon callbacks run in submission order."""
    order = []
    for i in range(20):
        drv.s.call_soon(order.append, i)
    drv.flush()
    assert order == list(range(20))


def test_sc03_call_later_due_order(drv):
    """SC-03: call_later orders by due time; equal due times keep submission order."""
    order = []
    drv.s.call_later(40, order.append, "late-1")
    drv.s.call_later(10, order.append, "early")
    drv.s.call_later(40, order.append, "late-2")
    drv.s.call_later(20, order.append, "middle")
    assert drv.wait_for(lambda: len(order) == 4, ms_budget=40), order
    assert order == ["early", "middle", "late-1", "late-2"]


def test_sc04_cancel(drv):
    """SC-04: cancel before run -> never runs, True; after run -> False, no error."""
    ran = []
    h = drv.s.call_later(50, ran.append, "cancelled")
    assert drv.s.cancel(h) is True
    drv.drain(100)
    drv.flush()
    if drv.kind == "thread":
        time.sleep(0.1)
        drv.flush()
    assert ran == []

    h2 = drv.s.call_soon(ran.append, "ran")
    drv.flush()
    assert ran == ["ran"]
    assert drv.s.cancel(h2) is False


def test_sc05_foreign_thread_submission(drv):
    """SC-05: call_soon from a threading.Thread runs on the owner thread."""
    got = []
    t = threading.Thread(target=lambda: drv.s.call_soon(lambda: got.append(threading.get_ident())))
    t.start()
    t.join(WAIT_S)
    assert not t.is_alive()
    assert drv.wait_for(lambda: len(got) == 1), got
    assert got == [drv.s.owner_thread()]
    assert got[0] != t.ident


def test_sc06_raising_callback_logged_and_loop_continues(drv, caplog):
    """SC-06: a raising callback is logged; later callbacks still run."""

    def boom():
        raise ValueError("sc06-boom")

    after = []
    with caplog.at_level(logging.DEBUG):
        drv.s.call_soon(boom)
        drv.s.call_soon(after.append, "after")
        drv.flush()
        assert drv.wait_for(lambda: after == ["after"]), after
    logged = [r for r in caplog.records
              if r.levelno >= logging.ERROR
              and ((r.exc_info and r.exc_info[0] is ValueError) or "sc06-boom" in r.getMessage())]
    assert logged, "raising callback not logged at ERROR: %r" % [r.getMessage() for r in caplog.records]


def test_sc07_delay_unit_is_ms(drv):
    """SC-07: delays are milliseconds."""
    if drv.kind == "manual":
        ran = []
        drv.s.call_later(3000, ran.append, 1)
        drv.drain(2999)
        assert ran == []
        drv.drain(1)
        assert ran == [1]
        return
    stamps = []
    t0 = time.monotonic()
    drv.s.call_later(30, lambda: stamps.append(time.monotonic()))
    assert drv.wait_for(lambda: len(stamps) == 1, ms_budget=30), stamps
    assert stamps[0] - t0 >= 0.030, "ran %.4f s after submission" % (stamps[0] - t0)
    assert stamps[0] - t0 < 3.0, "a 30 ms delay took %.2f s (seconds, not ms?)" % (stamps[0] - t0)


def test_sc08_manual_is_inert():
    """SC-08: ManualScheduler runs nothing without advance/run_pending."""
    s = _module().ManualScheduler()
    ran = []
    s.call_soon(ran.append, "soon")
    s.call_later(0, ran.append, "later0")
    time.sleep(0.05)
    assert ran == []
    assert len(s.pending()) == 2
    s.run_pending()
    assert ran == ["soon", "later0"]


def test_sc09_thread_scheduler_shutdown():
    """SC-09: stop(2.0) joins the loop thread; call_soon after stop raises SchedulerStopped."""
    mod = _module()
    before = set(threading.enumerate())
    s = mod.ThreadScheduler()
    s.start()
    try:
        loop = [t for t in threading.enumerate() if t not in before]
        assert len(loop) == 1, loop
        assert loop[0].ident == s.owner_thread()
    finally:
        s.stop(2.0)
    assert not loop[0].is_alive()
    assert set(threading.enumerate()) <= before
    with pytest.raises(mod.SchedulerStopped):
        s.call_soon(lambda: None)


class _DeadReceiver:
    """The shape of a deleted `QObject`: its `repr` raises, and so does
    the `repr` of its bound methods."""

    def __repr__(self):
        raise RuntimeError("Internal C++ object (Receiver) already deleted.")

    def receive(self):
        raise ValueError("sc10-boom")


class _StrictHandler(logging.Handler):
    """Formats each record and catches nothing (a stock handler prints `--- Logging error
    ---` and drops the record)."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.messages = []
        self.records = []

    def handle(self, record):
        self.records.append(record)
        self.messages.append(record.getMessage())


@pytest.mark.parametrize("case", ["repr_raises"])
def test_sc10_error_line_of_a_raising_callback(case):
    """SC-10 [repr_raises] (`variety/core/scheduler.py:180-184`; with the old line form a
    deleted receiver lost every error record). Control first (known-bad `repr_in_log`): a
    record built with the line's old form, `%r` of the bound method, raises `RuntimeError` in
    `getMessage()`. Then on a `ManualScheduler`: the callback raises `ValueError`; a
    handler that formats the record and catches nothing raises nothing; one ERROR record,
    whose message holds the method's `__qualname__` and whose `exc_info` holds the
    `ValueError`; the handle posted after it runs."""
    mod = _module()
    dead = _DeadReceiver()
    old = logging.LogRecord(mod.logger.name, logging.ERROR, __file__, 0,
                            "scheduled callback %r raised", (dead.receive,), None)
    with pytest.raises(RuntimeError):
        old.getMessage()
    handler, after = _StrictHandler(), []
    s = mod.ManualScheduler()
    mod.logger.addHandler(handler)
    level = mod.logger.level
    mod.logger.setLevel(logging.DEBUG)
    try:
        s.call_soon(dead.receive)
        s.call_soon(after.append, "after")
        assert s.run_pending() == 2
    finally:
        mod.logger.removeHandler(handler)
        mod.logger.setLevel(level)
    assert after == ["after"]
    errors = [r for r in handler.records if r.levelno >= logging.ERROR]
    assert len(errors) == 1, handler.messages
    assert _DeadReceiver.receive.__qualname__ in errors[0].getMessage(), handler.messages
    assert errors[0].exc_info and errors[0].exc_info[0] is ValueError, errors[0].exc_info
