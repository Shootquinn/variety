"""RT-02 known-bad: Util.add_mainloop_task. Parsed by the checker, never imported."""
from variety.Util import Util


def f():
    Util.add_mainloop_task(f)
