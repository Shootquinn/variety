"""RT-02 known-bad: GLib.timeout_add. Parsed by the checker, never imported."""
from gi.repository import GLib


def f():
    GLib.timeout_add(1000, f)
