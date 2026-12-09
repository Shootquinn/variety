"""RT-02 known-bad: GObject.timeout_add. Parsed by the checker, never imported."""
from gi.repository import GObject


def f():
    GObject.timeout_add(1000, f)
