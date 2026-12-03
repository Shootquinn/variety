"""RT-02 known-bad: GObject.idle_add. Parsed by the checker, never imported."""
from gi.repository import GObject


def f():
    GObject.idle_add(f)
