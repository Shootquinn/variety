### BEGIN LICENSE
# Copyright (c) 2026, Variety for Windows contributors
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License version 3, as published
# by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranties of
# MERCHANTABILITY, SATISFACTORY QUALITY, or FITNESS FOR A PARTICULAR
# PURPOSE.  See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program.  If not, see <http://www.gnu.org/licenses/>.
### END LICENSE

"""GT-02: the Glade trace of the six small dialogs (helper `tests/_harness/glade_trace.py`,
checked by GT-01).

Per dialog, on a built, unshown dialog (`tests/qt/_dialogs.py` `make`):
- the expected set is `_dialogs.entries(name)`: the manifest entries of the dialog's `.ui`
  file and the hand rows whose `source` names that file;
- the widget list is `_dialogs.walk(top)`: the top-level and every child widget, shown or
  hidden, by `objectName` and Qt class. `scripts/qt/capture_screens.py` `sidecar_widgets`
  lists the visible children alone, without the top-level, so it is not the list of this
  check.
[forward]: `missing` and `wrong_class` empty. [reverse]: `extra` empty. [handlers]: for each
entry that lists a handler, the widget of that `objectName` has at least one receiver on the
Qt signal `glade_trace.SIGNALS` gives for the Gtk signal (`QObject.receivers`), beyond the
receivers Qt itself holds: a `QDialogButtonBox` connects `clicked` of every button it is given
(`BOX_RECEIVERS`, 1; the control of the node reads it). A box button passes on two
receivers of its own signal, or on one receiver of the box signal of its role (`BOX_SIGNALS`:
`accepted()` for `AcceptRole`, `rejected()` for `RejectRole`, `clicked(QAbstractButton*)` for
any other role), the usual Qt wiring.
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
    """GT-02. Control first, the hand-built dialog: `missing` names the four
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
    """GT-02 [handlers] (`QObject.receivers`, `QtCore.pyi:6190`). Control first: a
    fixture dialog whose `btn_ok` has no slot → `btn_ok: clicked(bool)`; after one `connect`
    → none; a row whose widget is absent → `reset: no widget`; a button given to a
    `QDialogButtonBox` has `BOX_RECEIVERS` receivers before any `connect` and is named until
    one is made; a `Cancel` button of the box is named until the box's `rejected` is
    connected, and that connection does not cover an `AcceptRole` button. The
    manifest lists 7 handlers
    over the six dialogs (`reset`, and `btn_ok` and `btn_cancel` in three dialogs). Then
    each edit dialog (`_dialogs.EDIT`): no listed handler without a receiver."""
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
    for name in _dialogs.EDIT:
        top = _dialogs.make(name, rig)
        try:
            failures[name] = _unconnected(top, _dialogs.entries(name))
        finally:
            top.deleteLater()
    assert failures == {name: [] for name in _dialogs.EDIT}, failures


# ---- GT-02, Preferences shell and Wallpaper tab --------------------------------------------------


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences(case, tmp_path, watchdog):  # noqa: F811
    """GT-02, on the built, unshown Preferences dialog with the slideshow
    capability. The expected set is `_prefs.entries(DONE_TABS)`: the entries outside every
    tab (`preferences_variety_dialog`, `dialog-action_area1`, `save`, `notebook`,
    `status_message`), the entries and hand rows of the done tabs, and the page root of
    every other tab; the repeated row `filter_<name>` stands for one check box per
    `options.filters` entry. [forward] 0 missing, 0 wrong class, and the set holds the
    Wallpaper ids. [reverse] 0 extra, the widgets of a tab of `_prefs.OPEN_TABS` that have
    an entry left out; control first: the walk of a fixture `QTabWidget`
    holds no `QToolButton`, while `findChildren(QToolButton)` gives the two scroll
    buttons Qt puts in a `QTabBar` (`_dialogs.walk` leaves out every child of a
    `QTabBar`). [handlers] the handlers
    listed by the entries that need a widget are those of `save` and of the Wallpaper
    entries (and `destroy` of the top-level, which `findChildren` does not give); each has
    a receiver by the criterion of `test_gt02_handlers`, and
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
        # the names of the add-menu entries and the entries of each `QMenu`, read once
        # `general_tab_box` is a done tab (GT-02 General below reads that page's handlers)
        names = _prefs.repeated_names(_prefs.file_options())
        missing, extra, wrong = glade_trace.trace(rows, walk_with_actions(top),
                                                  _dialogs.waivers(), names)
        # the value label of a slider has no entry of its own (GtkScale → QSlider + label)
        extra = [name for name in extra if name not in _prefs.value_labels(rows)]
        # the rows this node reads the handlers of: outside every tab, and Wallpaper
        rows = [row for row in rows
                if (row.get("tab") or {}).get("id") in (None, "effects_box")]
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
            # a widget of an open tab that has an entry is no extra one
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


# ---- GT-02, General tab -------------------------------------------------------------------------

GENERAL = "general_tab_box"
NO_WIDGET = ("sources_selection", "sources_enabled_checkbox_renderer", "treeviewcolumn1",
             "treeviewcolumn2", "sources_model")
MENU_BUTTONS = ("add_button", "remove_sources")
ITEM_SIGNALS = {"doubleClicked": "doubleClicked(QModelIndex)",
                "selectionChanged": "selectionChanged(QItemSelection,QItemSelection)"}
GENERAL_HANDLERS = [
    ("add_button", "clicked"), ("autostart", "toggled"), ("change_enabled", "toggled"),
    ("change_enabled", "toggled"), ("change_interval_text", "changed"),
    ("change_interval_text", "focus-out-event"), ("change_interval_time_unit", "changed"),
    ("change_on_start", "toggled"), ("edit_source", "clicked"),
    ("internet_enabled", "state-set"), ("open_folder", "clicked"),
    ("remove_sources", "clicked"), ("sources", "row-activated"), ("use_button", "clicked")]


def walk_with_actions(top):
    """`_dialogs.walk(top)` and one entry per `QAction` of each `QMenu` under `top`, class
    `QAction`: the hand rows of the add and remove menus are menu entries, which
    `findChildren(QWidget)` does not give."""
    from PySide6.QtWidgets import QMenu

    out = _dialogs.walk(top)
    for menu in top.findChildren(QMenu):
        out += [{"objectName": action.objectName(), "class": "QAction"}
                for action in menu.actions()]
    return out


def _item_baselines(view):
    """The receivers Qt itself holds on a new view of the view's Qt class: `doubleClicked`
    of the view and `selectionChanged` of its selection model (a new `QTableWidget` holds 1
    and 4)."""
    from PySide6 import QtWidgets
    from PySide6.QtCore import SIGNAL
    from PySide6.QtGui import QStandardItemModel

    fresh = getattr(QtWidgets, _dialogs.qt_class(view))()
    if fresh.model() is None:
        fresh.setModel(QStandardItemModel(fresh))
    counts = (fresh.receivers(SIGNAL(ITEM_SIGNALS["doubleClicked"])),
              fresh.selectionModel().receivers(SIGNAL(ITEM_SIGNALS["selectionChanged"])))
    fresh.deleteLater()
    return counts


def _menu_unconnected(button, baseline):
    """`<entry>: triggered(bool)` per enabled entry of the button's menu with no receiver
    beyond the `baseline` Qt holds; `<button>: no menu` for a button without one."""
    from PySide6.QtCore import SIGNAL

    if button.menu() is None:
        return ["%s: no menu" % button.objectName()]
    return ["%s: triggered(bool)" % action.objectName() for action in button.menu().actions()
            if not action.isSeparator() and action.isEnabled()
            and action.receivers(SIGNAL("triggered(bool)")) <= baseline]


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences_general(case, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """GT-02 General, on the built, unshown Preferences dialog with the rows and
    sources of `_prefs.source_fixture`; `general_tab_box` is in `DONE_TABS`. The expected
    set is `_prefs.entries(DONE_TABS)`; the repeated row
    `add_menu_<name>` stands for the four fixed entries and one per configurable source.
    The widget list is `walk_with_actions`; control first: a fixture button with a menu of
    two named entries gives both as `QAction` there and neither in `_dialogs.walk`.
    [forward] 0 missing, 0 wrong class; the five ids of `NO_WIDGET` are in the set and need
    no widget. [reverse] 0 extra, and the walk holds `sources`, `add_menu`, `remove_menu`
    and the eight add-menu entries. [handlers] the handlers listed by the General entries
    that need a widget are `GENERAL_HANDLERS`. `add_button` and `remove_sources` meet
    theirs by a menu (Qt opens the menu of a `QPushButton` at the press and connects no
    `clicked` receiver) whose every enabled entry has a
    `triggered` receiver beyond Qt's own; control: a fixture entry with no slot is named.
    `sources` has a `doubleClicked` receiver, and its selection model a `selectionChanged`
    receiver (`sources_selection`, `changed`), beyond those of a new view of its class.
    Every other listed handler has a receiver by the criterion of `test_gt02_handlers`;
    `change_enabled`,
    with two handlers on `toggled`, has two. The three handlers of `sources_model` (a
    change, an insert and a removal post the apply) are read by PFR-01 `sources`."""
    from PySide6.QtCore import SIGNAL
    from PySide6.QtWidgets import QCheckBox, QDialog, QMenu, QPushButton

    from tests._harness import glade_trace
    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    fixture = QDialog()
    button = QPushButton("Add", fixture)
    button.setObjectName("fixture_add")
    menu = QMenu(button)
    menu.setObjectName("fixture_menu")
    for name in ("fixture_one", "fixture_two"):
        menu.addAction(name).setObjectName(name)
    button.setMenu(menu)
    walked = {w["objectName"]: w["class"] for w in walk_with_actions(fixture)}
    plain = {w["objectName"] for w in _dialogs.walk(fixture)}
    baseline = menu.actions()[0].receivers(SIGNAL("triggered(bool)"))
    named = _menu_unconnected(button, baseline)
    menu.actions()[0].triggered.connect(lambda *args: None)
    one = _menu_unconnected(button, baseline)
    bare = QPushButton(fixture)
    bare.setObjectName("fixture_bare")
    none = _menu_unconnected(bare, baseline)
    fixture.deleteLater()
    assert (walked["fixture_one"], walked["fixture_two"], walked["fixture_menu"]) == (
        "QAction", "QAction", "QMenu"), walked
    assert not {"fixture_one", "fixture_two"} & plain and "fixture_menu" in plain, plain
    assert named == ["fixture_one: triggered(bool)", "fixture_two: triggered(bool)"], named
    assert one == ["fixture_two: triggered(bool)"] and none == ["fixture_bare: no menu"]

    fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture")
    rig = _prefs.rig(tmp_path / "profile", conf=fx.conf, scheduler=ManualScheduler(),
                     slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        assert GENERAL in bindings.DONE_TABS, bindings.DONE_TABS
        # every done tab, so that a widget of a later done page is no extra one
        rows = _prefs.entries(bindings.DONE_TABS)
        names = _prefs.repeated_names(_prefs.file_options())
        sources = sorted(s.get_source_name() for s in fx.sources.values())
        assert names["add_menu_<name>"] == list(_prefs.ADD_FIXED) + sources, names
        want = glade_trace.expected(rows, names)
        walked = walk_with_actions(top)
        missing, extra, wrong = glade_trace.trace(rows, walked, _dialogs.waivers(), names)
        extra = [name for name in extra if name not in _prefs.value_labels(rows)]
        if case == "forward":
            assert {name: want.get(name, (None, None))[1] for name in NO_WIDGET} == {
                name: False for name in NO_WIDGET}
            assert {"sources", "add_button", "open_folder", "edit_source", "remove_sources",
                    "use_button", "autostart", "internet_enabled", "favorites_folder_chooser",
                    "add_menu", "remove_menu", "add_menu_separator", "add_menu_Online",
                    "remove_menu_keep_files", "remove_menu_delete_files"} <= set(want)
            assert (missing, wrong) == ([], []), (missing, wrong)
        elif case == "reverse":
            found = {w["objectName"] for w in walked}
            held = ({"sources", "add_menu", "remove_menu", "add_menu_separator"}
                    | {"add_menu_" + name for name in names["add_menu_<name>"]})
            assert held <= found, sorted(held - found)
            assert extra == [], extra
        else:
            general = [row for row in rows if (row.get("tab") or {}).get("id") == GENERAL]
            listed = sorted((row["id"], h["signal"]) for row in general
                            if glade_trace.needs_widget(row["class"])
                            for h in row.get("handlers") or ())
            assert listed == GENERAL_HANDLERS, listed
            view = _prefs.sources_view(top)
            _prefs.select_rows(view, ["folder_a", "online"])
            failures = []
            for name in MENU_BUTTONS:
                failures += _menu_unconnected(_dialogs.child(top, name, QPushButton), baseline)
            double, selection = _item_baselines(view)
            if view.receivers(SIGNAL(ITEM_SIGNALS["doubleClicked"])) <= double:
                failures.append("sources: " + ITEM_SIGNALS["doubleClicked"])
            got = view.selectionModel().receivers(SIGNAL(ITEM_SIGNALS["selectionChanged"]))
            if got <= selection:
                failures.append("sources_selection: " + ITEM_SIGNALS["selectionChanged"])
            others = [row for row in general if glade_trace.needs_widget(row["class"])
                      and row["id"] not in MENU_BUTTONS + ("sources",)]
            failures += _unconnected(top, others)
            assert failures == [], failures
            entries = [a for name in MENU_BUTTONS
                       for a in _dialogs.child(top, name, QPushButton).menu().actions()
                       if not a.isSeparator() and a.isEnabled()]
            assert len(entries) == 4 + len(sources) + 2, [a.objectName() for a in entries]
            box = _dialogs.child(top, "change_enabled", QCheckBox)
            assert box.receivers(SIGNAL("toggled(bool)")) >= 2
    finally:
        rig.close()


# ---- GT-02, Clock and Quotes tabs ---------------------------------------------------------------

CLOCK_HANDLERS = [("clock_date_font", "font-set"), ("clock_enabled", "toggled"),
                  ("clock_font", "font-set")]
QUOTES_HANDLERS = [
    ("quotes_authors", "changed"), ("quotes_bg_color", "color-set"),
    ("quotes_bg_opacity", "value-changed"), ("quotes_change_enabled", "toggled"),
    ("quotes_change_enabled", "toggled"), ("quotes_change_interval_text", "changed"),
    ("quotes_change_interval_text", "focus-out-event"),
    ("quotes_change_interval_time_unit", "changed"), ("quotes_enabled", "toggled"),
    ("quotes_font", "font-set"), ("quotes_hpos", "value-changed"), ("quotes_tags", "changed"),
    ("quotes_text_color", "color-set"), ("quotes_text_shadow", "toggled"),
    ("quotes_vpos", "value-changed"), ("quotes_width", "value-changed")]
SCALES = ("quotes_bg_opacity", "quotes_hpos", "quotes_width", "quotes_vpos")
# the Glade containers the Quotes page lays out another way, each with a waiver row of
# `tests/qt/glade_waivers.csv`
LAYOUT_WAIVERS_73 = ("box28", "box32", "quotes_sources_grid")
TABS_73 = {
    "clock": ("clock_box", CLOCK_HANDLERS,
              {"clock_enabled": "QCheckBox", "clock_font": "QPushButton",
               "clock_date_font": "QPushButton", "label11": "QLabel", "label52": "QLabel"}),
    "quotes": ("quotes_box", QUOTES_HANDLERS,
               {"quotes_enabled": "QCheckBox", "quotes_change_enabled": "QCheckBox",
                "quotes_change_interval_text": "QLineEdit",
                "quotes_change_interval_time_unit": "QComboBox",
                "quotes_text_color": "QPushButton", "quotes_font": "QPushButton",
                "quotes_text_shadow": "QCheckBox", "quotes_bg_color": "QPushButton",
                "quotes_bg_opacity": "QSlider", "quotes_hpos": "QSlider",
                "quotes_width": "QSlider", "quotes_vpos": "QSlider",
                "quotes_authors": "QLineEdit", "quotes_tags": "QLineEdit",
                "label49": "QLabel"}),
}


def _gt02_tab(tab, case, tmp_path):
    import csv

    from PySide6.QtCore import SIGNAL
    from PySide6.QtWidgets import QCheckBox

    from tests._harness import glade_trace
    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    page, handlers, classes = TABS_73[tab]
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        assert page in bindings.DONE_TABS, bindings.DONE_TABS
        jumble = _prefs.quote_fixture(rig)
        rows = _prefs.entries(bindings.DONE_TABS)
        names = _prefs.repeated_names(_prefs.file_options(), jumble)
        want = glade_trace.expected(rows, names)
        walked = walk_with_actions(top)
        found = {w["objectName"]: w["class"] for w in walked if w["objectName"]}
        missing, extra, wrong = glade_trace.trace(rows, walked, _dialogs.waivers(), names)
        own = [row for row in rows if (row.get("tab") or {}).get("id") == page]
        boxes = ["quote_source_" + name for name in names["quote_source_<name>"]]
        if case == "forward":
            assert set(classes) <= set(want), sorted(set(classes) - set(want))
            assert (missing, wrong) == ([], []), (missing, wrong)
            assert {name: found.get(name) for name in classes} == classes
            if tab == "quotes":
                assert len(boxes) == 3 and set(boxes) <= set(want), (boxes, sorted(want))
                assert {name: found.get(name) for name in boxes} == dict.fromkeys(
                    boxes, "QCheckBox")
                # the three waived layout differences of the page
                assert set(LAYOUT_WAIVERS_73) <= {row["id"] for row in own}
                with open(_dialogs.WAIVERS, newline="", encoding="utf-8") as f:
                    held = {row["Glade id"]: (row["clause"], row["approver"],
                                              row["sub-task"]) for row in csv.DictReader(f)}
                assert {name: held.get(name) for name in LAYOUT_WAIVERS_73} == dict.fromkeys(
                    LAYOUT_WAIVERS_73, ("no removed features", "code review", "7.3b"))
        elif case == "reverse":
            labels = _prefs.value_labels(rows)
            if tab == "quotes":
                # a `GtkScale` maps to a `QSlider` with a value label. The page's own
                # entries are read (the Slideshow page holds three more scales)
                mine = _prefs.value_labels(own)
                assert mine == {name + "_value" for name in SCALES}, mine
                assert {name: found.get(name) for name in mine} == dict.fromkeys(
                    mine, "QLabel")
                assert set(boxes) <= set(found), sorted(set(boxes) - set(found))
            assert [name for name in extra if name not in labels] == [], extra
        else:
            listed = sorted((row["id"], h["signal"]) for row in own
                            if glade_trace.needs_widget(row["class"])
                            for h in row.get("handlers") or ())
            assert listed == handlers, listed
            widgets = [row for row in own if glade_trace.needs_widget(row["class"])]
            assert _unconnected(top, widgets) == []
            if tab == "quotes":
                box = _dialogs.child(top, "quotes_change_enabled", QCheckBox)
                assert box.receivers(SIGNAL("toggled(bool)")) >= 2
                # upstream `:328`: each quote source check box posts the apply
                loose = [name for name in boxes if _dialogs.child(top, name, QCheckBox).receivers(
                    SIGNAL("toggled(bool)")) < 1]
                assert loose == [], loose
    finally:
        rig.close()


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences_clock(case, tmp_path, watchdog):  # noqa: F811
    """GT-02 Clock, on the built, unshown Preferences dialog;
    `clock_box` is in `DONE_TABS` and the expected set is `_prefs.entries(DONE_TABS)`.
    [forward] 0 missing, 0 wrong class; `clock_enabled` is a `QCheckBox`, the two font
    buttons `QPushButton` (a `GtkFontButton` maps to a push button), `label52` and
    `label11` `QLabel`. [reverse] 0 extra, a value label of a `GtkScale` entry left out.
    [handlers] the handlers listed by the Clock entries are `CLOCK_HANDLERS`, and each has
    a receiver by the criterion of `test_gt02_handlers` (`font-set` → `clicked(bool)` of
    the button)."""
    _gt02_tab("clock", case, tmp_path)


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences_quotes(case, tmp_path, watchdog):  # noqa: F811
    """GT-02 Quotes, on the built, unshown Preferences dialog with the
    `QuoteJumble` of `_prefs.quote_fixture`; `quotes_box` is in `DONE_TABS`. The repeated
    row `quote_source_<name>` stands for one check box per plugin of the jumble (three).
    [forward] 0 missing, 0 wrong class; the 14 controls have the classes of `TABS_73` and
    the three quote source check boxes are `QCheckBox`; each id of `LAYOUT_WAIVERS_73` is
    an entry of the page and has a waiver row with the clause "no removed features", the
    approver "code review" and the sub-task value "7.3b". [reverse] 0 extra: the
    four value labels `<id>_value` of the `GtkScale` entries are `QLabel` and have no entry
    of their own (GtkScale → QSlider + value label). [handlers] the handlers
    listed by the Quotes entries are `QUOTES_HANDLERS`; each has a receiver by the
    criterion of `test_gt02_handlers`; `quotes_change_enabled`, with two handlers on
    `toggled`, has two; each quote source check box has a `toggled` receiver."""
    _gt02_tab("quotes", case, tmp_path)


# ---- GT-02, Slideshow and Downloading tabs ------------------------------------------------------
# The handlers the entries of each page list on a widget, sorted. The three `GtkScale` entries
# and `slideshow_sources_enabled` list none: the scales' `value-changed` handlers sit on
# their `GtkAdjustment` (`.ui:84-104`), and the check box has none upstream.

SLIDESHOW_HANDLERS = [
    ("btn_slideshow_reset", "clicked"), ("btn_slideshow_start", "clicked"),
    ("slideshow_custom_enabled", "toggled"), ("slideshow_downloads_enabled", "toggled"),
    ("slideshow_favorites_enabled", "toggled"), ("slideshow_mode", "changed"),
    ("slideshow_monitor", "changed"), ("slideshow_seconds", "value-changed"),
    ("slideshow_sort_order", "changed")]
DOWNLOADING_HANDLERS = [
    ("clipboard_enabled", "toggled"), ("clipboard_enabled", "toggled"),
    ("clipboard_hosts", "focus-out-event"), ("clipboard_use_whitelist", "toggled"),
    ("clipboard_use_whitelist", "toggled")]
SCALES_81 = ("slideshow_fade", "slideshow_zoom", "slideshow_pan")
# `glade_trace.SIGNALS` gives `valueChanged(int)` for `value-changed` and
# `editingFinished()` for `focus-out-event`; a `QDoubleSpinBox` emits `valueChanged(double)`
# and a `QPlainTextEdit` has no `editingFinished`. The two handlers are read here by their
# own rule: (id, signal) -> the Qt signal with a receiver, or None for an event the page
# takes (`clipboard_hosts`: DN-01 [hosts_focus_out] posts the apply on `FocusOut`).
OWN_RULE_81 = {("slideshow_seconds", "value-changed"): "valueChanged(double)",
               ("clipboard_hosts", "focus-out-event"): None}
TABS_81 = {
    "slideshow": ("slideshow_box", SLIDESHOW_HANDLERS, {
        "slideshow_favorites_enabled": "QCheckBox", "slideshow_sources_enabled": "QCheckBox",
        "slideshow_downloads_enabled": "QCheckBox", "slideshow_custom_enabled": "QCheckBox",
        "slideshow_custom_chooser": "QPushButton", "error_fetched1": "QLabel",
        "slideshow_sort_order": "QComboBox", "slideshow_monitor": "QComboBox",
        "slideshow_mode": "QComboBox", "slideshow_seconds": "QDoubleSpinBox",
        "slideshow_fade": "QSlider", "slideshow_zoom": "QSlider", "slideshow_pan": "QSlider",
        "btn_slideshow_reset": "QPushButton", "btn_slideshow_start": "QPushButton",
        "label80": "QLabel"}),
    "downloading": ("fetch_box", DOWNLOADING_HANDLERS, {
        "fetched_folder_chooser": "QPushButton", "error_fetched": "QLabel",
        "clipboard_enabled": "QCheckBox", "clipboard_use_whitelist": "QCheckBox",
        "clipboard_hosts": "QPlainTextEdit", "label12": "QLabel", "label15": "QLabel",
        "label16": "QLabel", "label17": "QLabel", "label18": "QLabel"}),
}
# the texts of the two labels that describe a drop on the launcher icon
DROP_LABELS = {"label16": "Drag and drop", "label17": "Variety's icon in the launcher"}


def _gt02_tab_81(tab, case, tmp_path):
    from PySide6.QtCore import SIGNAL
    from PySide6.QtWidgets import QLabel, QWidget

    from tests._harness import glade_trace
    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    page, handlers, classes = TABS_81[tab]
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        assert page in bindings.DONE_TABS, bindings.DONE_TABS
        jumble = _prefs.quote_fixture(rig)
        rows = _prefs.entries(bindings.DONE_TABS)
        names = _prefs.repeated_names(_prefs.file_options(), jumble)
        want = glade_trace.expected(rows, names)
        walked = walk_with_actions(top)
        found = {w["objectName"]: w["class"] for w in walked if w["objectName"]}
        missing, extra, wrong = glade_trace.trace(rows, walked, _dialogs.waivers(), names)
        own = [row for row in rows if (row.get("tab") or {}).get("id") == page]
        assert len(own) == {"slideshow": 46 + 1, "downloading": 16 + 1}[tab], len(own)
        if case == "forward":
            assert set(classes) <= set(want), sorted(set(classes) - set(want))
            assert (missing, wrong) == ([], []), (missing, wrong)
            assert {name: found.get(name) for name in classes} == classes
            texts = {row["id"]: row["label"] for row in own
                     if row["class"] == "GtkLabel" and not row.get("tab_label")}
            shown = {name: _dialogs.child(top, name, QLabel).text() for name in texts}
            unlike = {name: (shown[name], text) for name, text in texts.items()
                      if (text or "").strip() and (text or "").strip()[:20] not in
                      shown[name].replace("&&", "&")}
            assert unlike == {}, unlike
            if tab == "slideshow":
                assert shown["error_fetched1"] == ""
            else:
                assert all(shown[name].startswith(text) for name, text in DROP_LABELS.items())
                # the scrolled window of the hosts edit has a waiver row
                import csv

                assert "hosts_scrolled_window" in {row["id"] for row in own}
                assert "hosts_scrolled_window" not in found
                with open(_dialogs.WAIVERS, newline="", encoding="utf-8") as f:
                    held = {row["Glade id"]: (row["clause"], row["approver"],
                                              row["sub-task"]) for row in csv.DictReader(f)}
                assert held.get("hosts_scrolled_window") == (
                    "no removed features", "code review", "8.1b2"), held.get("hosts_scrolled_window")
        elif case == "reverse":
            mine = _prefs.value_labels(own)
            assert mine == {name + "_value" for name in SCALES_81 if tab == "slideshow"}
            assert {name: found.get(name) for name in mine} == dict.fromkeys(mine, "QLabel")
            assert [name for name in extra if name not in _prefs.value_labels(rows)] == [], extra
            inside = [w.objectName() for w in top.pages[page].findChildren(QWidget)
                      if w.objectName() and not w.objectName().startswith("qt_")
                      and w.objectName() not in want and w.objectName() not in mine]
            assert inside == [], inside
        else:
            listed = sorted((row["id"], h["signal"]) for row in own
                            if glade_trace.needs_widget(row["class"])
                            for h in row.get("handlers") or ())
            assert listed == handlers, listed
            by_signal, plain = [], []
            for row in own:
                if not glade_trace.needs_widget(row["class"]):
                    continue
                kept = [h for h in row.get("handlers") or ()
                        if (row["id"], h["signal"]) not in OWN_RULE_81]
                by_signal += [(row["id"], OWN_RULE_81[(row["id"], h["signal"])])
                              for h in row.get("handlers") or ()
                              if (row["id"], h["signal"]) in OWN_RULE_81]
                plain.append(dict(row, handlers=kept))
            assert _unconnected(top, plain) == []
            loose = ["%s: %s" % (name, signal) for name, signal in by_signal
                     if signal and _dialogs.child(top, name).receivers(SIGNAL(signal)) < 1]
            if tab == "slideshow":
                # the adjustments' `value-changed` handlers and the sources check box
                loose += [name for name in SCALES_81
                          if _dialogs.child(top, name).receivers(SIGNAL("valueChanged(int)")) < 1]
                if _dialogs.child(top, "slideshow_sources_enabled").receivers(
                        SIGNAL("toggled(bool)")) < 1:
                    loose.append("slideshow_sources_enabled")
            else:
                # two handlers on `toggled`: the apply and the sensitivity pass
                if _dialogs.child(top, "clipboard_enabled").receivers(
                        SIGNAL("toggled(bool)")) < 2:
                    loose.append("clipboard_enabled: second receiver")
            assert loose == [], loose
    finally:
        rig.close()


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences_slideshow(case, tmp_path, watchdog):  # noqa: F811
    """GT-02 Slideshow, on the built, unshown Preferences dialog of a
    rig with the slideshow capability; `slideshow_box` is in `DONE_TABS`; the page has 46
    manifest entries and one hand row. [forward] 0 missing, 0 wrong class; the 16 ids of
    `TABS_81` have its classes (`slideshow_seconds` a `QDoubleSpinBox`, the three scales
    `QSlider`); each label of the page shows its manifest text and `error_fetched1` shows
    none. [reverse] 0 extra: the three value labels `<id>_value` are `QLabel` with no entry
    of their own, and the page holds no other named widget without an entry.
    [handlers] the handlers listed on the page's widgets are `SLIDESHOW_HANDLERS`; each
    has a receiver by the criterion of `test_gt02_handlers`, `slideshow_seconds` on
    `valueChanged(double)`; each of the three sliders has a `valueChanged(int)` receiver and
    `slideshow_sources_enabled` a `toggled` receiver (upstream lists no handler for it)."""
    _gt02_tab_81("slideshow", case, tmp_path)


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences_downloading(case, tmp_path, watchdog):  # noqa: F811
    """GT-02 Downloading; `fetch_box` is in `DONE_TABS`; the page has 16
    manifest entries and one hand row. [forward] 0 missing (`hosts_scrolled_window`
    included: a widget or a waiver row), 0 wrong class; the ten ids of `TABS_81` have its
    classes (`clipboard_hosts` a `QPlainTextEdit`); each label shows its manifest text,
    `label16` and `label17` with the drop-target strings. [reverse] 0
    extra; no value label. [handlers] the handlers listed are `DOWNLOADING_HANDLERS`; the
    four `toggled` handlers have receivers and `clipboard_enabled` has two; the
    `focus-out-event` of `clipboard_hosts` is DN-01 [hosts_focus_out]."""
    _gt02_tab_81("downloading", case, tmp_path)


# ---- GT-02, Filtering and Customize tabs --------------------------------------------------------
# Per page: (page id, manifest entries + hand rows, the handlers its entries list on a
# widget, sorted; {id: Qt class}; the names the class mapping allows with no entry,
# {name: Qt class};
# {id: (Qt signal, receivers)} for an id with two handlers on one signal; the labels read
# by a text of their own, {id: text}).

_CHECKS_82 = ("desired_color_enabled", "lightness_enabled", "min_rating_enabled",
              "min_size_enabled", "name_regex_enabled")
FILTERING_HANDLERS = sorted(
    [(name, "toggled") for name in _CHECKS_82 * 2] + [
        ("landscape_enabled", "toggled"), ("desired_color", "color-set"),
        ("lightness", "changed"), ("min_rating", "changed"), ("min_size", "changed"),
        ("name_regex", "changed")])
CUSTOMIZE_HANDLERS = sorted(
    [(name, "changed") for name in ("icon", "favorites_operations") * 2] + [
        ("copyto_enabled", "toggled"), ("copyto_enabled", "toggled"),
        ("copyto_fix_permissions", "clicked"), ("copyto_use_default", "clicked"),
        ("edit_favorites_operations", "clicked"), ("edit_favorites_operations", "clicked"),
        ("icon_chooser", "selection-changed")])
TABS_82 = {
    "filtering": ("filtering_box", 29, FILTERING_HANDLERS, dict(
        dict.fromkeys(_CHECKS_82 + ("landscape_enabled",), "QCheckBox"),
        min_size="QComboBox", lightness="QComboBox", min_rating="QComboBox",
        desired_color="QPushButton", name_regex="QLineEdit", min_size_label="QLabel",
        label8="QLabel", label13="QLabel", label36="QLabel", label9="QLabel",
        label32="QLabel", label68="QLabel"), {},
        dict.fromkeys(_CHECKS_82, ("toggled(bool)", 2)), {}),
    "customize": ("customize_box", 32 + 1, CUSTOMIZE_HANDLERS, dict(
        dict.fromkeys(("label66", "label71", "label67", "label69", "label70", "label10",
                       "label26", "label25", "label19", "copyto_faq_link",
                       "copyto_encrypted_note", "copyto_write_permissions_warning",
                       "copyto_read_permissions_warning"), "QLabel"),
        icon="QComboBox", favorites_operations="QComboBox", icon_chooser="QLineEdit",
        edit_favorites_operations="QPushButton", copyto_folder_chooser="QPushButton",
        copyto_use_default="QPushButton", copyto_fix_permissions="QPushButton",
        change_lock_screen_box="QCheckBox", copyto_enabled="QCheckBox"),
        {"icon_chooser_browse": "QPushButton"},
        {"icon": ("currentIndexChanged(int)", 2),
         "favorites_operations": ("currentIndexChanged(int)", 2),
         "copyto_enabled": ("toggled(bool)", 2)},
        {"label19": "Privacy warning"}),  # `.ui:3852` holds markup
}


def _gt02_page_82(spec, case, tmp_path, done=None):
    """One page of `TABS_82` by the criterion of `_gt02_tab_81`. `spec`: a `TABS_82` value.
    `done`: the
    page ids the entries are read for (default `DONE_TABS`)."""
    from PySide6.QtCore import SIGNAL
    from PySide6.QtWidgets import QLabel, QWidget

    from tests._harness import glade_trace
    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    page, count, handlers, classes, allowed, doubles, own_text = spec
    assert page in bindings.DONE_TABS, bindings.DONE_TABS
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        top = rig.prefs
        jumble = _prefs.quote_fixture(rig)
        rows = _prefs.entries(done or bindings.DONE_TABS)
        names = _prefs.repeated_names(_prefs.file_options(), jumble)
        want = glade_trace.expected(rows, names)
        walked = walk_with_actions(top)
        found = {w["objectName"]: w["class"] for w in walked if w["objectName"]}
        missing, extra, wrong = glade_trace.trace(rows, walked, _dialogs.waivers(), names)
        own = [row for row in rows if (row.get("tab") or {}).get("id") == page]
        assert len(own) == count, len(own)
        if case == "forward":
            assert set(classes) <= set(want), sorted(set(classes) - set(want))
            assert (missing, wrong) == ([], []), (missing, wrong)
            assert {name: found.get(name) for name in classes} == classes
            texts = {row["id"]: row["label"] for row in own
                     if row["class"] == "GtkLabel" and not row.get("tab_label")}
            texts.update(own_text)
            shown = {name: _dialogs.child(top, name, QLabel).text() for name in texts}
            unlike = {name: (shown[name], text) for name, text in texts.items()
                      if (text or "").strip() and (text or "").strip()[:20] not in
                      shown[name].replace("&&", "&")}
            assert unlike == {}, unlike
        elif case == "reverse":
            assert _prefs.value_labels(own) == set(allowed)
            assert {name: found.get(name) for name in allowed} == allowed
            assert [name for name in extra if name not in _prefs.value_labels(rows)] == [], extra
            inside = [w.objectName() for w in top.pages[page].findChildren(QWidget)
                      if w.objectName() and not w.objectName().startswith("qt_")
                      and w.objectName() not in want and w.objectName() not in allowed]
            assert inside == [], inside
        else:
            widgets = [row for row in own if glade_trace.needs_widget(row["class"])]
            listed = sorted((row["id"], h["signal"]) for row in widgets
                            for h in row.get("handlers") or ())
            assert listed == handlers, listed
            assert _unconnected(top, widgets) == []
            loose = ["%s: %s" % (name, signal) for name, (signal, least) in doubles.items()
                     if _dialogs.child(top, name).receivers(SIGNAL(signal)) < least]
            assert loose == [], loose
    finally:
        rig.close()


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences_filtering(case, tmp_path, watchdog):  # noqa: F811
    """GT-02 Filtering, on the built, unshown Preferences dialog;
    `filtering_box` is in `DONE_TABS`; the page has 29 manifest entries. [forward] 0
    missing, 0 wrong class; the 18 ids of `TABS_82` have its classes (`desired_color` a
    `QPushButton`, the three combos `QComboBox`, `name_regex` a `QLineEdit`); each label
    shows its manifest text. [reverse] 0 extra, and the page holds no named widget without
    an entry. [handlers] the handlers listed on the page's widgets are
    `FILTERING_HANDLERS`; each has a receiver by the criterion of `test_gt02_handlers`
    (`color-set` on
    `clicked(bool)`, `changed` on `currentIndexChanged(int)` of a combo and
    `textChanged(QString)` of the line); each of the five check boxes with two `toggled`
    handlers has two receivers (the apply and the sensitivity pass)."""
    _gt02_page_82(TABS_82["filtering"], case, tmp_path)


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
def test_gt02_preferences_customize(case, tmp_path, watchdog):  # noqa: F811
    """GT-02 Customize; `customize_box` is in `DONE_TABS`; the page has
    32 manifest entries and one hand row. [forward] 0 missing, 0 wrong class; the 22 ids
    of `TABS_82` have its classes (`icon_chooser` a `QLineEdit`, `copyto_faq_link` a
    `QLabel`, `change_lock_screen_box` a `QCheckBox` on a platform that hides it); each
    label shows its manifest text and `label19` holds `Privacy warning`. [reverse] 0
    extra: `icon_chooser_browse` is a `QPushButton` with no entry of its own
    (GtkFileChooserButton → line edit and "Browse…" button). [handlers] the handlers
    listed are `CUSTOMIZE_HANDLERS`; each has a receiver (`selection-changed` on
    `textChanged(QString)`); `icon`, `favorites_operations` and `copyto_enabled` have two
    (the apply and the form pass); the second `clicked` handler of
    `edit_favorites_operations`, `delayed_apply`, is CZ-01 [favops_edit]."""
    _gt02_page_82(TABS_82["customize"], case, tmp_path)


# ---- GT-03, thumbnail context menu ---------------------------------------------------------------

@pytest.mark.parametrize("case", ["forward", "reverse"])
def test_gt03_thumbs_menu(case, tmp_path, monkeypatch):
    """GT-03: the thumbnail context menu against `tests/qt/thumbs_menu_spec.json`
    (the window has no Glade file; the spec is its manifest), built
    unshown for a History file whose metadata holds `sourceURL` and `sourceName` and whose
    favorites operation is `move`. [forward] every spec entry (path, label, kind) is in
    the built menu, and every spec id is the `objectName()` of one entry. [reverse] the
    built menu holds no entry outside the spec, no entry name outside the spec's ids, and
    as many entries as the spec."""
    from tests.qt import _builder, _thumbs
    from variety.Util import Util

    r = _builder.build(tmp_path / "profile")
    try:
        files = _thumbs.images(tmp_path / "walls", 3)
        _thumbs.equip(r.engine, r.profile, used=files)
        r.engine.favs[files[1]] = "move"
        monkeypatch.setattr(Util, "read_metadata", staticmethod(lambda file: {
            "sourceURL": "https://example.org/a", "sourceName": "Fixture Source"}))
        r.shell.thumbs_toggle("history")
        assert _thumbs.pump(r.scheduler, lambda: _thumbs.window(r.shell) is not None)
        menu = _thumbs.window(r.shell).context_menu(files[1])
        spec = _thumbs.spec()
        want = _thumbs.expected(spec, files[1], origin="Fixture Source")
        got = _thumbs.walk(menu)
        ids = [e["id"] for e in spec["entries"] if e["id"] is not None]
        names = [a.objectName() for a in _thumbs.actions(menu) if a.objectName()]
        if case == "forward":
            assert [row for row in want if row not in got] == []
            assert [name for name in ids if names.count(name) != 1] == []
        else:
            assert [row for row in got if row not in want] == []
            assert [name for name in names if name not in ids] == []
            assert len(got) == len(want) == len(spec["entries"])
    finally:
        r.close()
