"""RT-02 known-bad: Gdk.threads_add_idle. Parsed by the checker, never imported."""
from gi.repository import Gdk, GLib


def f():
    Gdk.threads_add_idle(GLib.PRIORITY_DEFAULT, f, None)
