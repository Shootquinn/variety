"""Shared helpers of the 7.1d rows (TP-7.1d; `tests/qt/test_dialogs_open.py`,
`test_dialogs.py`, `test_glade_trace.py`, `test_accessible.py`, `test_keys.py`). No test here.

The interface the 7.1d suite fixes (DECLARED, red stage S10e2) is in the docstring of
`tests/qt/test_dialogs_open.py`. This module holds the one copy of:
- `DIALOGS`: capture name → (module under `variety.qt.dialogs`, class, top-level `objectName`,
  `.ui` file, half).
- `FakeSource`: the collaborator of the two add dialogs. `STORED_KEY`: the key `make` hands to
  Add Wallhaven (review S14 FIX-73: the dialog takes the key and holds no `Options`).
- `make(name, rig, **over)`: one built, unshown dialog. The three top-level classes of d1 are
  built with no argument (in production `shell.py` alone builds them; a test builds one to
  read it); a child dialog is built as its parent's module builds it.
- `no_writes(monkeypatch)`: `Options.write` replaced by a recorder of the calling thread.
- `first_show_size(dialog)`: the size a dialog takes at its first show (review S14 FIX-75):
  `sizeHint()` bounded by the screen's available size less `PM_TitleBarHeight` in height.
- `child(top, name, cls=None)`: the one widget of `top` with that `objectName`, else an
  `AssertionError` naming it.
- `drive(name, action)`: a `QTimer` that calls `action(dialog)` once, when a visible top-level
  with `objectName` `name` exists (harness rule 16: the row arms the watchdog first).
- `census()`: `(len(QApplication.allWidgets()), threading.active_count())` once the deferred
  deletes have run.
- `entries(name)`: the manifest entries of the dialog's `.ui` file and the hand rows whose
  `source` names that file.
- `walk(top)`: the trace's widget list: the top-level and every child widget, shown or hidden,
  as `{"objectName", "class"}`; `class` is the first PySide6 class of the widget's MRO (a
  dialog subclass reads `QDialog`); a name that starts with `qt_` (a Qt-internal child) reads
  as no name. The children of a `QTabBar` (the two scroll buttons Qt builds, named without
  `qt_`) are left out: they have no Glade origin (review S12s FIX-52).
"""

import json
import threading
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
MANIFEST = CLONE / "tests" / "qt" / "glade_manifest.json"
HAND = CLONE / "tests" / "qt" / "glade_manifest_hand.json"
WAIVERS = CLONE / "tests" / "qt" / "glade_waivers.csv"

DIALOGS = {
    "about": ("about", "AboutDialog", "about_variety_dialog", "AboutVarietyDialog.ui", "d1"),
    "welcome": ("welcome", "WelcomeDialog", "welcome_dialog", "WelcomeDialog.ui", "d1"),
    "privacy": ("privacy", "PrivacyNoticeDialog", "PrivacyNoticeDialog",
                "PrivacyNoticeDialog.ui", "d1"),
    "add_configurable": ("add_configurable", "AddConfigurableDialog", "add_configurable_dialog",
                         "AddConfigurableDialog.ui", "d2"),
    "add_wallhaven": ("add_wallhaven", "AddWallhavenDialog", "add_wallhaven_dialog",
                      "AddWallhavenDialog.ui", "d2"),
    "edit_favorite_operations": ("edit_favorite_operations", "EditFavoriteOperationsDialog",
                                 "edit_favorite_operations_dialog",
                                 "EditFavoriteOperationsDialog.ui", "d2"),
}
D1 = tuple(name for name, row in DIALOGS.items() if row[4] == "d1")
D2 = tuple(name for name, row in DIALOGS.items() if row[4] == "d2")
FAVORITE_TEXT = "Downloaded:Copy\nOthers:Move"


class FakeSource:
    """A configurable image source: the five members the add dialogs call."""

    def __init__(self, error=None):
        self.error = error
        self.validated = []

    def get_source_name(self):
        return "Fixture"

    def get_source_type(self):
        return "fixture"

    def get_ui_instruction(self):
        return "Paste a <b>Fixture</b> address."

    def get_ui_short_instruction(self):
        return "Fixture address:"

    def validate(self, query, **kwargs):
        self.validated.append((query, kwargs, threading.get_ident()))
        return query, self.error


STORED_KEY = "stored-key"


def no_writes(monkeypatch):
    """Replaces `Options.write` for the test: nothing is written. Returns the list that gets
    the thread id of each call."""
    from variety.Options import Options

    writes = []
    monkeypatch.setattr(Options, "write", lambda self: writes.append(threading.get_ident()))
    return writes


def first_show_size(dialog):
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QStyle

    available = dialog.screen().availableGeometry().size()
    title = dialog.style().pixelMetric(QStyle.PixelMetric.PM_TitleBarHeight)
    return dialog.sizeHint().boundedTo(QSize(available.width(), available.height() - title))


def cls_of(name):
    import importlib

    module, cls = DIALOGS[name][:2]
    return getattr(importlib.import_module("variety.qt.dialogs." + module), cls)


def make(name, rig, *, added=None, api_key=STORED_KEY, source=None, text=FAVORITE_TEXT,
         parent=None):
    """One built, unshown dialog of `name`. `added` collects the add callback's arguments."""
    cls = cls_of(name)
    added = [] if added is None else added

    def on_add(*args):
        added.append(args)

    if name in D1:
        return cls()
    if name == "edit_favorite_operations":
        return cls(text, parent)
    if name == "add_configurable":
        dialog = cls(rig.scheduler, on_add, parent)
    else:
        dialog = cls(api_key, rig.scheduler, on_add, parent)
    dialog.set_source(FakeSource() if source is None else source)
    return dialog


def child(top, name, cls=None):
    from PySide6.QtWidgets import QWidget

    found = top.findChildren(cls or QWidget, name)
    assert len(found) == 1, "%s: %d widgets named %r" % (top.objectName(), len(found), name)
    return found[0]


def drive(name, action):
    """Returns the running timer; the caller keeps it until the modal call has returned."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    timer = QTimer()

    def tick():
        for top in QApplication.topLevelWidgets():
            if top.objectName() == name and top.isVisible():
                timer.stop()
                action(top)
                return

    timer.timeout.connect(tick)
    timer.start(20)
    return timer


def census():
    import gc

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    from tests.qt._util import spin

    spin(timeout=0.05)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    return len(QApplication.allWidgets()), threading.active_count()


def entries(name):
    file = DIALOGS[name][3]
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    hand = json.loads(HAND.read_text(encoding="utf-8"))
    rows = [e for e in manifest["entries"] if e["file"] == file]
    rows += [r for r in hand["rows"]
             if r["source"].startswith("variety/data/ui/%s:" % file)]
    assert rows and rows[0]["id"] == DIALOGS[name][2], (name, rows[:1])
    return rows


def waivers():
    import csv

    with open(WAIVERS, newline="", encoding="utf-8") as f:
        return {row["Glade id"] for row in csv.DictReader(f)}


def qt_class(widget):
    for cls in type(widget).__mro__:
        if cls.__module__.startswith("PySide6."):
            return cls.__name__
    return type(widget).__name__


def walk(top):
    from PySide6.QtWidgets import QTabBar, QWidget

    out = []
    for widget in [top] + top.findChildren(QWidget):
        if isinstance(widget.parentWidget(), QTabBar):
            continue
        name = widget.objectName()
        out.append({"objectName": "" if name.startswith("qt_") else name,
                    "class": qt_class(widget)})
    return out
