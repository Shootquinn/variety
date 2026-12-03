"""H-01..H-04: the strict gi/dbus/cairo stub (TP-1.2, Design Notes P-1).

The stub is installed by tests/conftest.py before any upstream import. These
tests assume that, and use the stub's public surface:

    tests._stubs.gi_stub.ALLOWLIST   {module path: frozenset of names}
    tests._stubs.gi_stub.install(allowlist=None)
    tests._harness.violations.GiStubCalled

H-01 is the one upstream smoke (frozen to 3.2). H-02..H-04 drive the stub
through the fixture consumer tests/harness/fixtures/gi_consumer.py, so Phase 1
moving upstream code does not break them (SE F-1).
"""

import importlib
import re
import subprocess
import sys

import pytest

from tests.harness._support import CLONE, TEST_JPG, harness

CONSUMER = "tests.harness.fixtures.gi_consumer"

# The import-time surface upstream needs (survey C2 + S1 D-4). DERIVED from
# git grep; H-01 confirms. Widening it is a reviewed diff of this literal.
EXPECTED_ALLOWLIST = {
    "gi": {"require_version", "repository"},
    "gi.repository": {
        "GExiv2", "GLib", "GObject", "Gdk", "GdkPixbuf", "Gio", "Gtk", "Notify",
        "Pango", "PangoCairo",
    },
    "gi.repository.Gtk": {"AboutDialog", "Builder", "Dialog", "Widget", "Window"},
    "gi.repository.GObject": {"SIGNAL_RUN_FIRST"},
    "gi.repository.GdkPixbuf": {"Pixbuf"},
    "gi.repository.GdkPixbuf.Pixbuf": {"get_formats"},
    "gi.repository.GExiv2": {"Metadata"},
    "gi.repository.Notify": {"init"},
    "gi.repository.Gdk": set(),
    "gi.repository.Gio": set(),
    "gi.repository.GLib": set(),
    "gi.repository.Pango": set(),
    "gi.repository.PangoCairo": set(),
    "dbus": {"glib", "service"},
    "dbus.service": {"Object", "method"},
    "dbus.glib": set(),
    "cairo": set(),
}

# One runtime name per stub object that must NOT resolve (raises GiStubCalled).
NOT_ALLOWED = {
    "gi": "require_foreign",
    "gi.repository.Gtk": "Label",
    "gi.repository.GObject": "idle_add",
    "gi.repository.GdkPixbuf": "PixbufLoader",
    "gi.repository.GdkPixbuf.Pixbuf": "get_file_info",
    "gi.repository.GExiv2": "Log",
    "gi.repository.Notify": "Notification",
    "gi.repository.Gdk": "Display",
    "gi.repository.Gio": "File",
    "gi.repository.GLib": "get_user_special_dir",
    "gi.repository.Pango": "FontDescription",
    "gi.repository.PangoCairo": "create_layout",
    "dbus": "SessionBus",
    "dbus.service": "BusName",
    "dbus.glib": "DBusGMainLoop",
    "cairo": "ImageSurface",
}


# Allowlisted base classes whose instantiation must raise GiStubCalled.
INSTANTIABLE_BASES = [
    "gi.repository.Gtk.AboutDialog",
    "gi.repository.Gtk.Builder",
    "gi.repository.Gtk.Dialog",
    "gi.repository.Gtk.Widget",
    "gi.repository.Gtk.Window",
    "gi.repository.GExiv2.Metadata",
    "dbus.service.Object",
]


def _resolve(path):
    """Resolve a dotted stub path through sys.modules and attributes."""
    parts = path.split(".")
    for i in range(len(parts), 0, -1):
        mod = sys.modules.get(".".join(parts[:i]))
        if mod is not None:
            obj = mod
            for p in parts[i:]:
                obj = getattr(obj, p)
            return obj
    raise LookupError(path)


# ---------------------------------------------------------------- H-01


def _import_variety():
    import variety  # noqa: F401


def _import_variety_window():
    import variety.VarietyWindow  # noqa: F401


def _subclass_variety_window():
    from variety.VarietyWindow import VarietyWindow

    class X(VarietyWindow):  # noqa: F841
        pass


@pytest.mark.parametrize(
    "step",
    [_import_variety, _import_variety_window, _subclass_variety_window],
    ids=["import_variety", "import_VarietyWindow", "subclass_VarietyWindow"],
)
def test_import_surface(step):
    """H-01 zero control: upstream imports under the stub raise nothing."""
    gi_stub = harness("gi_stub")
    assert gi_stub.installed(), "stub not installed by conftest"
    step()


# ---------------------------------------------------------------- H-02


def test_surface_is_allowlist(expect_violation):
    """H-02: only the allowlist resolves; everything else raises GiStubCalled."""
    gi_stub = harness("gi_stub")
    violations = harness("violations")
    got = {k: set(v) for k, v in gi_stub.ALLOWLIST.items()}
    assert got == EXPECTED_ALLOWLIST

    for path, names in EXPECTED_ALLOWLIST.items():
        obj = _resolve(path)
        for name in names:
            getattr(obj, name)  # resolves; no violation

    for path, name in NOT_ALLOWED.items():
        obj = _resolve(path)
        with expect_violation("gi"):
            with pytest.raises(violations.GiStubCalled, match=name):
                getattr(obj, name)

    # Allowlisted bases are subclassable but not instantiable (S5 FIX-1):
    # instantiation is runtime, so VarietyWindow() / GExiv2.Metadata() cannot
    # run under the stub.
    for path in INSTANTIABLE_BASES:
        cls = _resolve(path)
        with expect_violation("gi"):
            with pytest.raises(violations.GiStubCalled):
                cls()

    # The one value the stub fakes at import time; the consumer reads it the
    # way Util.py:61 does.
    from gi.repository import GdkPixbuf

    consumer = importlib.import_module(CONSUMER)
    assert GdkPixbuf.Pixbuf.get_formats() == []
    assert consumer.SUPPORTED_FORMATS == set()

    # Modules the stub does not provide fail the way real gi fails, so
    # upstream's `except (ValueError, ImportError)` (indicator.py:30-46) works.
    import gi

    with pytest.raises(ValueError):
        gi.require_version("AppIndicator3", "0.1")
    with pytest.raises(ImportError):
        from gi.repository import AppIndicator3  # noqa: F401


# ---------------------------------------------------------------- H-03


def test_runtime_call_raises(expect_violation):
    """H-03 known-bad (b): the stub cannot fake a result."""
    violations = harness("violations")
    consumer = importlib.import_module(CONSUMER)

    with expect_violation("gi"):
        with pytest.raises(violations.GiStubCalled, match=r"GdkPixbuf\.Pixbuf\.get_file_info"):
            consumer.get_size(str(TEST_JPG))


# ---------------------------------------------------------------- H-04

_H04_CODE = r"""
import copy, sys
sys.path.insert(0, sys.argv[1])
from tests._stubs import gi_stub
allow = copy.deepcopy({k: set(v) for k, v in gi_stub.ALLOWLIST.items()})
if sys.argv[2] == "drop_window":
    allow["gi.repository.Gtk"].discard("Window")
gi_stub.install(allow)
import tests.harness.fixtures.gi_consumer
"""

# `\b` after Window: a bare "Window" would also match VarietyWindow (S5 FIX-2).
_H04_RE = r"GiStubCalled.*Gtk\.Window\b"


@pytest.mark.parametrize("variant", ["full", "drop_window"],
                         ids=["zero_full_allowlist", "known_bad_no_Gtk.Window"])
def test_missing_base_breaks_import(variant):
    """H-04 known-bad (a): without Gtk.Window, importing the consumer fails.

    The zero case runs the same subprocess with the full allowlist, so a
    subprocess that fails for any other reason fails the zero case.
    """
    gi_stub = harness("gi_stub")  # red until the stub exists
    assert "Window" in gi_stub.ALLOWLIST["gi.repository.Gtk"]
    p = subprocess.run(
        [sys.executable, "-I", "-c", _H04_CODE, str(CLONE), variant],
        cwd=str(CLONE), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=120,
    )
    if variant == "full":
        assert p.returncode == 0, p.stderr[-2000:]
    else:
        assert p.returncode != 0, "consumer import succeeded without Gtk.Window"
        assert re.search(_H04_RE, p.stderr), p.stderr[-2000:]
