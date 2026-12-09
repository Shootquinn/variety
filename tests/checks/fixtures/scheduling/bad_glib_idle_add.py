"""RT-02 known-bad: GLib.idle_add (S8 FIX-E). Parsed by the checker, never imported."""
from gi.repository import GLib


def f():
    GLib.idle_add(f)
