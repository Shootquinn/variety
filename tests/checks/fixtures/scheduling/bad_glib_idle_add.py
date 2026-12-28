"""RT-02 known-bad: GLib.idle_add. Parsed by the checker, never imported."""
from gi.repository import GLib


def f():
    GLib.idle_add(f)
