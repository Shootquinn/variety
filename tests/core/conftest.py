"""Fixtures for tests/core (TP-2.1 "Fixture API"). Fixtures only; the fakes live in
tests/_harness/threadcheck.py."""

import pytest

from tests._harness.threadcheck import ThreadCheckingUIPort, thread_checked as _thread_checked
from variety.core.scheduler import ManualScheduler


@pytest.fixture
def scheduler():
    """ManualScheduler owned by the test thread."""
    return ManualScheduler()


@pytest.fixture
def ui(scheduler):
    """ThreadCheckingUIPort bound to `scheduler`."""
    return ThreadCheckingUIPort(scheduler)


@pytest.fixture
def thread_checked(scheduler):
    """Factory `obj -> proxy` that checks every public use against `scheduler`'s owner."""
    return lambda obj: _thread_checked(obj, scheduler)
