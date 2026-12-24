"""GT-02: the Glade trace of the six small dialogs (TP-7.1d; NR-4; standard A2, A7; W2-SE1
F-10 d; helper `tests/_harness/glade_trace.py`, TP-7.1c GT-01).

Per dialog, on a built, unshown dialog (`tests/qt/_dialogs.py` `make`):
- the expected set is `_dialogs.entries(name)`: the manifest entries of the dialog's `.ui`
  file and the hand rows whose `source` names that file;
- the widget list is `_dialogs.walk(top)`: the top-level and every child widget, shown or
  hidden, by `objectName` and Qt class. `scripts/qt/capture_screens.py` `sidecar_widgets`
  lists the visible children alone, without the top-level, so it is not the list of this
  row (ER-7 §1d).
[forward]: `missing` and `wrong_class` empty. [reverse]: `extra` empty. [handlers]: for each
entry that lists a handler, the widget of that `objectName` has at least one receiver on the
Qt signal `glade_trace.SIGNALS` gives for the Gtk signal (`QObject.receivers`), beyond the
receivers Qt itself holds: a `QDialogButtonBox` connects `clicked` of every button it is given
(`BOX_RECEIVERS`, 1; MEASURED S10e2 in the control of the node). A box button passes on two
receivers of its own signal, or on one receiver of the box signal of its role (`BOX_SIGNALS`:
`accepted()` for `AcceptRole`, `rejected()` for `RejectRole`, `clicked(QAbstractButton*)` for
any other role), the usual Qt wiring (review S10s FIX-16).
"""

import pytest

from tests.qt import _dialogs
from tests.qt._util import watchdog  # noqa: F401 (fixture)


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _trace(name, top):
    from tests._harness import glade_trace

    return glade_trace.trace(_dialogs.entries(name), _dialogs.walk(top), _dialogs.waivers())


def _control():
    """A hand-built `welcome_dialog`: one manifest widget shown, one hidden, one widget with
    no Glade origin, one Qt-internal name."""
    from PySide6.QtWidgets import QDialog, QLabel, QPushButton

    top = QDialog()
    top.setObjectName("welcome_dialog")
    for cls, name, hidden in ((QPushButton, "continue_button", False), (QLabel, "title", True),
                              (QLabel, "added_by_hand", False), (QLabel, "qt_internal", False),
                              (QPushButton, "message", False)):
        widget = cls(top)
        widget.setObjectName(name)
        widget.setHidden(hidden)
    try:
        return _trace("welcome", top)
    finally:
        top.deleteLater()


BOX_RECEIVERS = 1  # the `clicked` receiver a `QDialogButtonBox` holds on each of its buttons
BOX_SIGNALS = {"AcceptRole": "accepted()", "RejectRole": "rejected()"}
BOX_OTHER = "clicked(QAbstractButton*)"


def _unconnected(top, rows):
    """`<id>: <Qt signal>` per listed handler whose widget has no receiver of the dialog's
    own on that signal; `<id>: no widget` when the dialog holds no widget of that name."""
    from PySide6.QtCore import SIGNAL
    from PySide6.QtWidgets import QDialogButtonBox, QWidget

    from tests._harness import glade_trace

    out = []
    for row in rows:
        for handler in row.get("handlers") or ():
            found = top.findChildren(QWidget, row["id"])
            if len(found) != 1:
                out.append("%s: no widget" % row["id"])
                continue
            signal = glade_trace.SIGNALS[handler["signal"]]
            if isinstance(signal, dict):
                signal = signal[_dialogs.qt_class(found[0])]
            box = found[0].parentWidget()
            if not isinstance(box, QDialogButtonBox):
                connected = found[0].receivers(SIGNAL(signal)) >= 1
            else:
                by_role = BOX_SIGNALS.get(box.buttonRole(found[0]).name, BOX_OTHER)
                connected = (found[0].receivers(SIGNAL(signal)) >= 1 + BOX_RECEIVERS
                             or box.receivers(SIGNAL(by_role)) >= 1)
            if not connected:
                out.append("%s: %s" % (row["id"], signal))
    return out


@pytest.mark.parametrize("case", ["forward", "reverse"])
@pytest.mark.parametrize("name", list(_dialogs.DIALOGS))
def test_gt02_trace(name, case, rig):
    """GT-02 (RED-B). Control first, the hand-built dialog: `missing` names the four
    manifest widgets it lacks, `extra` names `added_by_hand` alone (a hidden widget counts
    as present, a `qt_` name as no element) and `wrong_class` names `message`, a
    `GtkLabel` built as a `QPushButton`. Then the dialog: [forward] 0 missing, 0 wrong
    class; [reverse] 0 extra."""
    missing, extra, wrong = _control()
    assert missing == ["dialog-action_area1", "image1", "message2", "message3"], missing
    assert extra == ["added_by_hand"], extra
    assert wrong == [("message", "GtkLabel", "QPushButton")], wrong
    top = _dialogs.make(name, rig)
    try:
        assert top.objectName() == _dialogs.DIALOGS[name][2], top.objectName()
        missing, extra, wrong = _trace(name, top)
        if case == "forward":
            assert (missing, wrong) == ([], []), (name, missing, wrong)
        else:
            assert extra == [], (name, extra)
    finally:
        top.deleteLater()


def test_gt02_handlers(rig):
    """GT-02 [handlers] (RED-B; `QObject.receivers`, `QtCore.pyi:6190`). Control first: a
    fixture dialog whose `btn_ok` has no slot → `btn_ok: clicked(bool)`; after one `connect`
    → none; a row whose widget is absent → `reset: no widget`; a button given to a
    `QDialogButtonBox` has `BOX_RECEIVERS` receivers before any `connect` and is named until
    one is made; a `Cancel` button of the box is named until the box's `rejected` is
    connected, and that connection does not cover an `AcceptRole` button (S10s FIX-16). The
    manifest lists 7 handlers
    over the six dialogs (`reset`, and `btn_ok` and `btn_cancel` in three dialogs). Then
    each d2 dialog: no listed handler without a receiver."""
    from PySide6.QtCore import SIGNAL
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton

    fixture = QDialog()
    button = QPushButton(fixture)
    button.setObjectName("btn_ok")
    rows = [{"id": "btn_ok", "handlers": [{"signal": "clicked", "handler": "on_btn_ok_clicked"}]},
            {"id": "reset", "handlers": [{"signal": "clicked", "handler": "on_reset_clicked"}]},
            {"id": "title", "handlers": []}]
    assert _unconnected(fixture, rows) == ["btn_ok: clicked(bool)", "reset: no widget"]
    button.clicked.connect(lambda *args: None)
    assert _unconnected(fixture, rows) == ["reset: no widget"]
    box = QDialogButtonBox(fixture)
    reset = box.addButton("Reset", QDialogButtonBox.ButtonRole.ResetRole)
    reset.setObjectName("reset")
    assert reset.receivers(SIGNAL("clicked(bool)")) == BOX_RECEIVERS
    assert _unconnected(fixture, rows) == ["reset: clicked(bool)"]
    reset.clicked.connect(lambda *args: None)
    assert _unconnected(fixture, rows) == []
    by_box = [{"id": name, "handlers": [{"signal": "clicked", "handler": "on_clicked"}]}
              for name in ("box_cancel", "box_ok")]
    for name, standard in (("box_cancel", QDialogButtonBox.StandardButton.Cancel),
                           ("box_ok", QDialogButtonBox.StandardButton.Ok)):
        box.addButton(standard).setObjectName(name)
    assert _unconnected(fixture, by_box) == ["box_cancel: clicked(bool)",
                                             "box_ok: clicked(bool)"]
    box.rejected.connect(fixture.reject)
    assert _unconnected(fixture, by_box) == ["box_ok: clicked(bool)"]
    box.accepted.connect(fixture.accept)
    assert _unconnected(fixture, by_box) == []
    fixture.deleteLater()

    listed = {name: [(row["id"], h["signal"]) for row in _dialogs.entries(name)
                     for h in row.get("handlers") or ()] for name in _dialogs.DIALOGS}
    both = [("btn_cancel", "clicked"), ("btn_ok", "clicked")]
    assert {name: sorted(found) for name, found in listed.items()} == {
        "about": [], "welcome": [], "privacy": [], "add_configurable": both,
        "add_wallhaven": both,
        "edit_favorite_operations": both + [("reset", "clicked")]}, listed
    failures = {}
    for name in _dialogs.D2:
        top = _dialogs.make(name, rig)
        try:
            failures[name] = _unconnected(top, _dialogs.entries(name))
        finally:
            top.deleteLater()
    assert failures == {name: [] for name in _dialogs.D2}, failures


# ---- GT-02, Preferences shell and Wallpaper tab (TP-7.2a, `[7.2a2]`) ----------------------------


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences(case, tmp_path, watchdog):  # noqa: F811
    """GT-02 (RED-B), on the built, unshown Preferences dialog with the slideshow
    capability. The expected set is `_prefs.entries(DONE_TABS)`: the entries outside every
    tab (`preferences_variety_dialog`, `dialog-action_area1`, `save`, `notebook`,
    `status_message`), the entries and hand rows of the done tabs, and the page root of
    every other tab; the repeated row `filter_<name>` stands for one check box per
    `options.filters` entry. [forward] 0 missing, 0 wrong class, and the set holds the
    Wallpaper ids. [reverse] 0 extra, the widgets of a tab of `_prefs.OPEN_TABS` that have
    an entry left out (review S14 FIX-77); control first: the walk of a fixture `QTabWidget`
    holds no `QToolButton`, while `findChildren(QToolButton)` gives the two scroll
    buttons Qt puts in a `QTabBar` (`_dialogs.walk` leaves out every child of a
    `QTabBar`; review S12s FIX-52). [handlers] the handlers
    listed by the entries that need a widget are those of `save` and of the Wallpaper
    entries (and `destroy` of the top-level, which `findChildren` does not give); each has
    a receiver by the TP-7.1d criterion, and
    `wallpaper_display_mode`, which lists two handlers on `changed`, has two receivers."""
    from PySide6.QtCore import SIGNAL
    from PySide6.QtWidgets import QComboBox, QTabWidget, QToolButton, QWidget

    from tests._harness import glade_trace
    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        rows = _prefs.entries(bindings.DONE_TABS)
        ids = {row["id"] for row in rows}
        assert {"save", "notebook", "status_message", "wallpaper_auto_rotate",
                "wallpaper_display_mode", "wallpaper_mode_description", "filter_<name>",
                "display_mode_label", "general_tab_box", "donate_box"} <= ids, sorted(ids)
        names = _prefs.filter_names(_prefs.file_options())
        missing, extra, wrong = glade_trace.trace(rows, _dialogs.walk(top),
                                                  _dialogs.waivers(), names)
        if case == "forward":
            assert (missing, wrong) == ([], []), (missing, wrong)
        elif case == "reverse":
            fixture = QTabWidget()
            fixture.setObjectName("fixture_tabs")
            for title in ("One", "Two"):
                fixture.addTab(QWidget(), title)
            buttons = fixture.findChildren(QToolButton)
            walked = _dialogs.walk(fixture)
            fixture.deleteLater()
            assert len(buttons) == 2, [b.objectName() for b in buttons]
            assert [w for w in walked if w["class"] == "QToolButton"] == [], walked
            assert {"fixture_tabs"} <= {w["objectName"] for w in walked}
            assert [w for w in walked if w["class"] == "QTabBar"] != [], walked
            # review S14 FIX-77: a widget of an open tab that has an entry is no extra one
            open_ids = {row["id"] for row in _prefs.entries(_prefs.OPEN_TABS)}
            assert [name for name in extra if name not in open_ids] == [], extra
        else:
            listed = sorted((row["id"], h["signal"]) for row in rows
                            if glade_trace.needs_widget(row["class"])
                            for h in row.get("handlers") or ())
            assert listed == [("preferences_variety_dialog", "destroy"), ("save", "clicked"),
                              ("wallpaper_auto_rotate", "toggled"),
                              ("wallpaper_display_mode", "changed"),
                              ("wallpaper_display_mode", "changed")], listed
            widgets = [row for row in rows if glade_trace.needs_widget(row["class"])
                       and row["id"] != "preferences_variety_dialog"]
            assert _unconnected(top, widgets) == []
            combo = _dialogs.child(top, "wallpaper_display_mode", QComboBox)
            assert combo.receivers(SIGNAL("currentIndexChanged(int)")) >= 2
    finally:
        rig.close()

