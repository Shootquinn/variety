"""RT-02 known-bad: GLib.timeout_add_seconds (S8 FIX-E). Parsed by the checker, never imported."""
from gi.repository import GLib


def f():
    GLib.timeout_add_seconds(1, f)
