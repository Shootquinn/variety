"""RT-03 zero: scheduling through the Scheduler. Parsed by the checker, never imported."""
from variety.core import scheduler


def f():
    scheduler.current().call_later(1000, f)
    scheduler.current().call_soon(f)
