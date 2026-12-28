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

"""QS-01: `variety.qt.scheduler.QtScheduler` (the contract of
`variety/core/scheduler.py` `Scheduler`, `Handle`, `SchedulerStopped`, `ThreadScheduler`).

Interface this suite fixes: `QtScheduler()` is built on the GUI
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
    millisecond-granular; `QtScheduler` uses `PreciseTimer` for short delays)."""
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


# ---- QS-02: drain reentrancy guard -------------------------------------------------------------
# Interface this suite fixes: `QtScheduler._drain` holds `_draining`
# (False outside a drain). A wake or a timer shot that arrives while it is True returns at once.
# The outer drain runs every handle that fell due while a callback ran (`_run_due`), arms the
# timer for the next one and clears the flag in a `finally`; it posts a wake only when an
# exception ended it before the timer was armed and handles are left. Drains that
# pass the guard = submissions + timer shots + at most one per such exception (QS-02 [idle]).

def _nest(ms):
    """Spin a nested `QEventLoop` for `ms` (driven: a single-shot timer quits it)."""
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def test_qs02_nested(sched):
    """QS-02 [nested]: A posts B with `call_soon`, then spins a nested `QEventLoop` for 50 ms →
    order `A-enter, A-exit, B` (without the guard: `A-enter, B, A-exit`)."""
    order = []

    def a():
        order.append("A-enter")
        sched.call_soon(lambda: order.append("B"))
        _nest(50)
        order.append("A-exit")

    sched.call_soon(a)
    assert spin(lambda: len(order) == 3), order
    assert order == ["A-enter", "A-exit", "B"], order


def test_qs02_nested_later(sched):
    """QS-02 [nested_later]: `call_later(10, B)` falls due inside A's 50 ms nested loop → B runs
    after A-exit; `call_later(120, C)` posted inside A, due after A returns, still runs, no
    earlier than 119 ms after its post (the timer is armed again by the outer drain)."""
    order, at = [], {}

    def a():
        order.append("A-enter")
        at["post"] = time.monotonic()
        sched.call_later(10, lambda: order.append("B"))
        sched.call_later(120, lambda: (order.append("C"), at.setdefault("C", time.monotonic())))
        _nest(50)
        order.append("A-exit")

    sched.call_soon(a)
    assert spin(lambda: len(order) == 4), order
    assert order == ["A-enter", "A-exit", "B", "C"], order
    assert at["C"] - at["post"] >= 0.119, at


class _Escape(BaseException):
    """Passes `_Queue._run`, which catches `Exception` (`variety/core/scheduler.py:157-162`)."""


def test_qs02_raises(sched):
    """QS-02 [raises] (zero): A raises inside the drain → B, posted behind it, still runs and a
    later C runs; `_draining` is False. Then A2 raises a `BaseException` that leaves `_drain`
    through its `finally` → B2 still runs; `_draining` is False."""
    order = []

    def a():
        order.append("A")
        raise RuntimeError("QS-02 [raises]")

    sched.call_soon(a)
    sched.call_soon(lambda: order.append("B"))
    assert spin(lambda: len(order) == 2), order
    sched.call_soon(lambda: order.append("C"))
    assert spin(lambda: len(order) == 3), order
    assert order == ["A", "B", "C"], order
    assert sched._draining is False

    def a2():
        order.append("A2")
        raise _Escape("QS-02 [raises]")

    sched.call_soon(a2)
    sched.call_soon(lambda: order.append("B2"))
    assert spin(lambda: len(order) == 5), order
    assert order[3:] == ["A2", "B2"], order
    assert sched._draining is False


def test_qs02_idle(sched, monkeypatch):
    """QS-02 [idle]: one handle 10 s ahead and
    nothing due → in 300 ms at most 3 drains pass the guard (1 as built: the submission).
    Known-bad: a wake after every drain with a handle pending gives 21,330 drains.
    The handle is then cancelled."""
    from variety.qt.scheduler import QtScheduler

    drains, real = [], QtScheduler._run_due

    def counted(self):
        drains.append(time.monotonic())
        return real(self)

    monkeypatch.setattr(QtScheduler, "_run_due", counted)  # `_drain` calls it through `self`
    handle = sched.call_later(10000, lambda: None)
    spin(timeout=0.3)
    print("QS-02 [idle] drains in 300 ms: %d" % len(drains))
    assert 1 <= len(drains) <= 3, len(drains)
    assert sched.cancel(handle) is True


def test_qs03_timer_type(sched):
    """QS-03 (timer type; known-bad: `PreciseTimer` for both): one handle 2,000 ms ahead →
    the scheduler's one `QTimer` is active with type `CoarseTimer`; that handle cancelled,
    then one handle 50 ms ahead → after the drain the timer's type is `PreciseTimer`, and
    the callback runs no earlier than 49 ms after the post (the bound of QS-01 [later]).
    The rule: `PreciseTimer` for a handle less than 1,000 ms ahead, `CoarseTimer`
    otherwise."""
    from PySide6.QtCore import Qt

    timer = sched._waker.timer
    far = sched.call_later(2000, lambda: None)
    assert spin(timer.isActive, 1.0), "timer not armed for the 2,000 ms handle"
    assert timer.timerType() == Qt.TimerType.CoarseTimer, timer.timerType()
    assert timer.remainingTime() > 1000, timer.remainingTime()
    assert sched.cancel(far) is True
    ran = []
    t0 = time.monotonic()
    sched.call_later(50, lambda: ran.append(time.monotonic() - t0))
    assert spin(lambda: timer.isActive() and timer.interval() <= 50, 1.0), timer.interval()
    assert timer.timerType() == Qt.TimerType.PreciseTimer, timer.timerType()
    assert spin(lambda: ran), "call_later(50) did not run within 2 s"
    print("QS-03 elapsed %.4f s" % ran[0])
    assert ran[0] >= 0.049, ran
