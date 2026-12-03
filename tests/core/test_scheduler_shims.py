"""SH-01..SH-04: the Util shims delegate to the current Scheduler; no silent default (TP-2.2b; header rule 8).

`variety.core.scheduler.set_current(s)` / `current()` is the process-wide
injection point (module global `_current`). Tests set it through
monkeypatch, which restores the session's guard scheduler afterwards
(rule 8). Modules under test are imported inside each test so that a missing
name fails its own case.
"""

import importlib
import re
import threading

import pytest

from tests.harness._support import CLONE, pytester_env


def _sched_mod():
    return importlib.import_module("variety.core.scheduler")


def _use(monkeypatch, s):
    monkeypatch.setattr(_sched_mod(), "_current", s, raising=False)
    return s


def _check_deferred_once(scheduler, call):
    """`call(f, 1, 2)` runs nothing; `run_pending()` then runs f(1, 2) once, on the owner thread."""
    ran = []

    def f(*args):
        ran.append((args, threading.get_ident()))

    call(f, 1, 2)
    assert ran == []
    scheduler.run_pending()
    assert ran == [((1, 2), scheduler.owner_thread())]
    scheduler.run_pending()
    assert len(ran) == 1


def test_sh01_add_mainloop_task_delegates(monkeypatch):
    """SH-01: with a ManualScheduler current, `Util.add_mainloop_task(f, 1, 2)` defers f(1, 2) to it."""
    from variety.Util import Util
    s = _use(monkeypatch, _sched_mod().ManualScheduler())
    _check_deferred_once(s, Util.add_mainloop_task)


@pytest.mark.parametrize("decorator", ["on_gtk", "on_owner"])
def test_sh02_decorators_delegate(decorator, monkeypatch):
    """SH-02: a function decorated with `Util.on_gtk` / `scheduler.on_owner` runs on the scheduler, deferred."""
    if decorator == "on_gtk":
        deco = importlib.import_module("variety.Util").on_gtk
    else:
        deco = _sched_mod().on_owner
    s = _use(monkeypatch, _sched_mod().ManualScheduler())
    _check_deferred_once(s, lambda f, *a: deco(f)(*a))


def test_sh03_no_silent_default(monkeypatch):
    """SH-03: with `_current` None, `current()` raises NoScheduler (a RuntimeError)."""
    mod = _sched_mod()
    _use(monkeypatch, None)
    assert issubclass(mod.NoScheduler, RuntimeError)
    with pytest.raises(mod.NoScheduler):
        mod.current()


_INNER_SWALLOWED_NO_SCHEDULER = """
from variety.Util import Util


def test_no_scheduler_swallowed():
    try:
        Util.add_mainloop_task(lambda: None)
    except:  # noqa: E722  bare, as upstream VarietyWindow.py swallows
        pass
"""


def test_sh04_guard_scheduler_fails_swallowed_call(pytester, monkeypatch):
    """SH-04 (known-bad, rule 8): with no scheduler set, a swallowed `add_mainloop_task` fails its test with SchedulerMissing."""
    pytester_env(monkeypatch)
    pytester.makeconftest((CLONE / "tests" / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(test_inner=_INNER_SWALLOWED_NO_SCHEDULER)
    r = pytester.runpytest_subprocess("-rA", "-vv")
    out = r.stdout.str() + r.stderr.str()
    assert re.search(r"^FAILED test_inner\.py::test_no_scheduler_swallowed\b.*$", out, re.M), out
    assert "SchedulerMissing" in out, out
    assert re.search(r"\bscheduler: ", out), out
