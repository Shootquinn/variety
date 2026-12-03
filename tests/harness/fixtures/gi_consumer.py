"""Fixture consumer of the gi stub surface (TP-1.2 H-02..H-04; SE F-1).

Mirrors the three import-time and runtime uses of gi that the stub proofs
exercise, without binding them to upstream modules Phase 1 moves:

- a `Gtk.Window` subclass at import time (VarietyWindow.py:87);
- the format set read from `GdkPixbuf.Pixbuf.get_formats()` at import time
  (Util.py:61);
- `GdkPixbuf.Pixbuf.get_file_info(path)` at call time (Util.get_size, Util.py:631).

Imported only after the stub is installed (tests/conftest.py, or H-04's
subprocess). Changes here are a reviewed diff, like the H-02 allowlist literal.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gtk  # noqa: E402

SUPPORTED_FORMATS = {loader.get_name() for loader in GdkPixbuf.Pixbuf.get_formats()}


class ConsumerWindow(Gtk.Window):
    """Subclassed at import time; never instantiated under the stub."""


def get_size(path):
    fmt, width, height = GdkPixbuf.Pixbuf.get_file_info(path)
    if not fmt:
        raise ValueError("not an image")
    return width, height
