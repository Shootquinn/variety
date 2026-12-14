"""QS-01: `variety.qt.scheduler.QtScheduler` (TP-6.3a a1; Threading rule;
`variety/core/scheduler.py` `Scheduler`, `Handle`, `SchedulerStopped`, `ThreadScheduler`).

Interface this suite fixes (DECLARED, red stage S9b): `QtScheduler()` is built on the GUI
thread; `start()` makes the calling thread the owner; `call_soon`, `call_later(delay_ms, ...)`
from any thread post to a `QObject` on the GUI thread by a queued signal; callbacks run when
the GUI thread processes events (`_util.spin`).
"""

import threading
import time

import pytest

from tests.qt._util import spin


@pytest.fixture
def sched():
    from variety.qt.scheduler import QtScheduler

    s = QtScheduler()
    s.start()
    yield s
    s.stop(1)


def test_qs01_order(sched):
    """QS-01 [order]: three `call_soon` run in order on the GUI thread."""
    out = []
    for i in range(3):
        sched.call_soon(lambda i=i: out.append((i, threading.get_ident())))
    assert spin(lambda: len(out) == 3), out
    assert [i for i, _ in out] == [0, 1, 2], out
    assert {t for _, t in out} == {threading.get_ident()} == {sched.owner_thread()}, out


def test_qs01_later(sched):
    """QS-01 [later]: `call_later(50, f)` runs no earlier than 49 ms (monotonic; Qt timers are
    millisecond-granular; `QtScheduler` uses `PreciseTimer`, S10 FIX-2)."""
    ran = []
    t0 = time.monotonic()
    sched.call_later(50, lambda: ran.append(time.monotonic() - t0))
    assert spin(lambda: ran), "call_later(50) did not run within 2 s"
    print("QS-01 [later] elapsed %.4f s" % ran[0])
    assert ran[0] >= 0.049, ran


def test_qs01_cancel(sched):
    """QS-01 [cancel]: a cancelled handle never runs; `cancel` True, then False."""
    ran = []
    h = sched.call_soon(lambda: ran.append(1))
    assert sched.cancel(h) is True
    assert sched.cancel(h) is False
    spin(timeout=0.2)
    assert ran == [], ran


def test_qs01_cross_thread(sched):
    """QS-01 [cross_thread]: `call_soon` from a `threading.Thread` runs `f` on the owner."""
    ran = []
    t = threading.Thread(target=lambda: sched.call_soon(lambda: ran.append(threading.get_ident())))
    t.start()
    t.join(5)
    assert spin(lambda: ran), "cross-thread call_soon did not run within 2 s"
    assert ran == [sched.owner_thread()] == [threading.get_ident()], ran


def test_qs01_stop(sched):
    """QS-01 [stop]: `stop(1)` drops pending handles; a later `call_soon` raises
    `SchedulerStopped`."""
    from variety.core.scheduler import SchedulerStopped

    ran = []
    sched.call_soon(lambda: ran.append("soon"))
    sched.call_later(50, lambda: ran.append("later"))
    sched.stop(1)
    spin(timeout=0.3)
    assert ran == [], ran
    with pytest.raises(SchedulerStopped):
        sched.call_soon(lambda: ran.append("after"))
