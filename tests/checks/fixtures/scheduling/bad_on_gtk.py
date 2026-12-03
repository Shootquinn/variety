"""RT-02 known-bad: @on_gtk. Parsed by the checker, never imported."""
from variety.Util import on_gtk


@on_gtk
def f():
    pass
