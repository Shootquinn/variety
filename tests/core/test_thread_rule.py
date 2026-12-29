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

"""TR-01..TR-05: the threading rule.

UIPort and EngineFacade callbacks run only on the thread that owns the
Scheduler. `ThreadCheckingUIPort` and `thread_checked` live in
tests/_harness/threadcheck.py; tests/core/conftest.py exposes them
as fixtures: `scheduler` (ManualScheduler, owner = the test thread), `ui`
(ThreadCheckingUIPort bound to it), `thread_checked` (factory:
`thread_checked(obj)` returns a proxy that checks the calling thread against
the scheduler owner). Violations are `ThreadRuleViolation(HarnessViolation)`,
logged with kind `thread`.
"""

import importlib
import inspect
import re
import threading
import typing

from tests.harness._support import PLUGIN, pytester_env

WAIT_S = 5.0


def _violations():
    return importlib.import_module("tests._harness.violations")


def _uiport_members():
    UIPort = importlib.import_module("variety.core.ui_port").UIPort
    return UIPort, sorted(typing.get_protocol_members(UIPort))


def _dummy_args(fn):
    """None for every required positional parameter of a protocol member."""
    args = []
    for p in inspect.signature(fn).parameters.values():
        if p.name == "self":
            continue
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty:
            args.append(None)
    return args


def _in_thread(fn, *args):
    """Run fn in a threading.Thread; return the BaseException it raised, or None."""
    box = []

    def body():
        try:
            fn(*args)
        except BaseException as e:  # the violation is a BaseException by design
            box.append(e)

    t = threading.Thread(target=body)
    t.start()
    t.join(WAIT_S)
    assert not t.is_alive()
    return box[0] if box else None


def test_tr01_owner_thread_call_no_violation(scheduler, ui):
    """TR-01 (zero): a UIPort call on the owner thread logs nothing."""
    assert threading.get_ident() == scheduler.owner_thread()
    ui.notify("title", "message")
    assert [e for e in _violations().entries() if e[0] == "thread"] == []
    assert [c[0] for c in ui.calls] == ["notify"]


_INNER_SWALLOWED_THREAD = """
import threading

from tests._harness.threadcheck import ThreadCheckingUIPort
from variety.core.scheduler import ManualScheduler


def test_foreign_thread_notify():
    ui = ThreadCheckingUIPort(ManualScheduler())

    def worker():
        try:
            ui.notify("title", "from a worker")
        except:  # noqa: E722  bare, as upstream QuoteWriter.py:75, Util.py:131
            pass

    t = threading.Thread(target=worker)
    t.start()
    t.join(5)
"""


def test_tr02_foreign_thread_notify_fails_test(pytester, monkeypatch):
    """TR-02 (known-bad): ui.notify from a thread that swallows everything fails its test (a swallowed violation still fails)."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_SWALLOWED_THREAD)
    r = pytester.runpytest_subprocess(
        "-p", PLUGIN, "-rA", "-vv", "-W", "error::pytest.PytestUnhandledThreadExceptionWarning")
    out = r.stdout.str() + r.stderr.str()
    line = re.search(r"^FAILED test_inner\.py::test_foreign_thread_notify\b.*$", out, re.M)
    assert line, out
    assert "swallowed by the code under test" in out, out
    assert re.search(r"\bthread: ", out), out


def test_tr03_worker_routes_through_scheduler(scheduler, ui):
    """TR-03: worker -> scheduler.call_soon(ui.notify, ...) runs on the owner, no violation."""
    t = threading.Thread(target=lambda: scheduler.call_soon(ui.notify, "title", "via scheduler"))
    t.start()
    t.join(WAIT_S)
    assert not t.is_alive()
    assert ui.calls == []  # nothing ran on the worker
    scheduler.run_pending()
    assert [(c[0], tuple(c[1])) for c in ui.calls] == [("notify", ("title", "via scheduler"))]
    assert [e for e in _violations().entries() if e[0] == "thread"] == []


def test_tr04_thread_checking_uiport_covers_protocol(scheduler, ui, expect_violation):
    """TR-04: ThreadCheckingUIPort has every UIPort member; each one checks the thread."""
    UIPort, members = _uiport_members()
    assert members, "UIPort has no members"
    missing = [m for m in members if not callable(getattr(ui, m, None))]
    assert missing == [], "ThreadCheckingUIPort lacks %s" % missing
    vcls = _violations().ThreadRuleViolation
    unchecked = []
    for m in members:
        args = _dummy_args(getattr(UIPort, m))
        with expect_violation("thread"):
            exc = _in_thread(getattr(ui, m), *args)
        if not isinstance(exc, vcls):
            unchecked.append((m, type(exc).__name__ if exc else None))
    assert unchecked == [], "members not raising ThreadRuleViolation off the owner thread: %s" % unchecked


class _FacadeFake:
    def __init__(self):
        self.seen = []

    def size_ok(self, path):
        self.seen.append(path)
        return True


def test_tr05_thread_checked_facade(scheduler, thread_checked, expect_violation):
    """TR-05: thread_checked(facade) logs a violation off the owner thread, none on it."""
    fake = _FacadeFake()
    proxy = thread_checked(fake)
    assert proxy.size_ok("a.jpg") is True
    assert [e for e in _violations().entries() if e[0] == "thread"] == []
    with expect_violation("thread"):
        exc = _in_thread(proxy.size_ok, "b.jpg")
    assert isinstance(exc, _violations().ThreadRuleViolation), exc
    assert fake.seen == ["a.jpg"]
