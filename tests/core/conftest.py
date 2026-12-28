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

"""Fixtures for tests/core. Fixtures only; the fakes live in
tests/_harness/threadcheck.py."""

import pytest

from tests._harness.threadcheck import ThreadCheckingUIPort, thread_checked as _thread_checked
from variety.core import scheduler as _scheduler_module
from variety.core.scheduler import ManualScheduler, ThreadScheduler


@pytest.fixture
def scheduler(monkeypatch):
    """ManualScheduler owned by the test thread; also the current scheduler for the test
    (monkeypatch restores the session's guard)."""
    s = ManualScheduler()
    monkeypatch.setattr(_scheduler_module, "_current", s)
    return s


@pytest.fixture
def ui(scheduler):
    """ThreadCheckingUIPort bound to `scheduler`."""
    return ThreadCheckingUIPort(scheduler)


@pytest.fixture
def thread_checked(scheduler):
    """Factory `obj -> proxy` that checks every public use against `scheduler`'s owner."""
    return lambda obj: _thread_checked(obj, scheduler)


@pytest.fixture
def owner():
    """Started ThreadScheduler: its loop thread is the owner; stopped in teardown."""
    s = ThreadScheduler(name="engine-owner")
    s.start()
    yield s
    s.stop(2.0)
