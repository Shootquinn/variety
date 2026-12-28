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

"""AX-01: accessible name and role of every interactive widget
(`qaccessiblewidget.cpp:322-333`, `:43-53` at Qt `v6.12.1`).

`ax_failures(top, ids)` (the Preferences tests call it per page): over the
widgets of `top` whose class is one of `CLASSES` and that are in the row's set, one line per
widget whose `QAccessible` interface is missing, gives an empty `text(Name)` or gives a role
other than the one of `ROLES` for its class; a class outside `ROLES` passes on any role but
`NoRole` and `Client`. The set: a widget whose `objectName` is in `ids` (the dialog's
manifest ids), a button of a `QDialogButtonBox`, each `QTabBar`. Outside it: a `QScrollBar`,
a widget whose name starts with `qt_`, and the line edit inside a spin box or a combo box.
The dialogs are built and never shown.
"""

import pytest

from tests.qt import _dialogs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

ROLES = {"QCheckBox": "CheckBox", "QPushButton": "Button", "QLineEdit": "EditableText",
         "QComboBox": "ComboBox", "QSpinBox": "SpinBox", "QSlider": "Slider",
         "QTabBar": "PageTabList", "QTableView": "Table"}
REFUSED = ("NoRole", "Client")


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _classes():
    from PySide6 import QtWidgets as W

    return (W.QAbstractButton, W.QLineEdit, W.QComboBox, W.QSlider, W.QAbstractSpinBox,
            W.QAbstractItemView, W.QTabBar, W.QPlainTextEdit, W.QTextEdit)


def _in_set(widget, ids):
    from PySide6.QtWidgets import (QAbstractSpinBox, QComboBox, QDialogButtonBox, QScrollBar,
                                   QTabBar)

    parent = widget.parentWidget()
    if isinstance(widget, QTabBar):  # named `qt_tabwidget_tabbar` inside a `QTabWidget`
        return True
    if isinstance(widget, QScrollBar) or widget.objectName().startswith("qt_"):
        return False
    if isinstance(parent, (QAbstractSpinBox, QComboBox)):
        return False
    return widget.objectName() in ids or isinstance(parent, QDialogButtonBox)


def ax_failures(top, ids, seen=None):
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QWidget

    out = []
    for widget in top.findChildren(QWidget):
        if not isinstance(widget, _classes()) or not _in_set(widget, ids):
            continue
        text = getattr(widget, "text", None)
        label = "%s (%s)" % (widget.objectName() or (text() if callable(text) else ""),
                             _dialogs.qt_class(widget))
        interface = QAccessible.queryAccessibleInterface(widget)
        if interface is None:
            out.append("%s: no interface" % label)
            continue
        role = interface.role().name
        if seen is not None:
            seen.append((label, role, interface.text(QAccessible.Text.Name)))
        want = ROLES.get(_dialogs.qt_class(widget))
        if want == "Button" and getattr(widget, "menu", lambda: None)() is not None:
            want = "ButtonMenu"  # a `QPushButton` that holds a menu (measured offscreen)
        if not interface.text(QAccessible.Text.Name).strip():
            out.append("%s: empty name" % label)
        if (want is not None and role != want) or role in REFUSED:
            out.append("%s: role %s, expected %s" % (label, role, want or "a role"))
    return out


def _ids(name):
    return {row["id"] for row in _dialogs.entries(name)}


@pytest.mark.parametrize("case", ["info", "known_bad", "edit"])
def test_ax01_names_and_roles(case, rig):
    """AX-01. [known_bad] a fixture dialog: a `QLineEdit` with no buddy and no
    accessible name is the one line; with `setAccessibleName` it passes; a `QLineEdit` with
    a buddy label, a `QCheckBox` and a button-box button and the tab bar of a `QTabWidget` (role
    `PageTabList`, named by its current tab) pass; the `QTabWidget` itself is outside the
    classes. [info] About, Welcome, Privacy Notice: no line, and each dialog gives at
    least one widget to the row. [edit] Add Configurable, Add Wallhaven, Edit Favorite
    Operations: the same; a `FolderChooser` button has a name and the role `Button` before
    and after `set_folder`. Each node prints the name and role it met per widget."""
    from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                                   QLineEdit, QPushButton, QTabWidget)

    if case == "known_bad":
        top = QDialog()
        layout = QFormLayout(top)
        named, plain, check = QLineEdit(top), QLineEdit(top), QCheckBox("&Enable", top)
        label = QLabel("&Name:", top)
        label.setBuddy(named)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, top)
        tabs = QTabWidget(top)
        tabs.addTab(QLabel("page"), "Page")
        for widget, name in ((named, "named_edit"), (plain, "plain_edit"), (check, "check"),
                             (tabs, "tabs")):
            widget.setObjectName(name)
        layout.addRow(label, named)
        for widget in (plain, check, tabs, box):
            layout.addRow(widget)
        ids = {"named_edit", "plain_edit", "check", "tabs"}
        seen = []
        assert ax_failures(top, ids, seen) == ["plain_edit (QLineEdit): empty name"], seen
        assert len(seen) == 5 and any(row[1:] == ("PageTabList", "Page") for row in seen), seen
        plain.setAccessibleName("Plain")
        assert ax_failures(top, ids) == []
        assert ax_failures(top, ids - {"plain_edit"} | {"x"}) == []
        top.deleteLater()
        return
    names = _dialogs.INFO if case == "info" else _dialogs.EDIT
    failures, counts = {}, {}
    for name in names:
        top = _dialogs.make(name, rig)
        try:
            seen = []
            failures[name] = ax_failures(top, _ids(name), seen)
            counts[name] = len(seen)
            for row in seen:
                print("AX-01 %s: %s role %s name %r" % ((name,) + row))
        finally:
            top.deleteLater()
    assert failures == {name: [] for name in names}, failures
    assert all(count >= 1 for count in counts.values()), counts
    if case == "edit":
        from variety.qt.dialogs.folder_chooser import FolderChooser

        top = QDialog()
        button = QPushButton(top)
        button.setObjectName("favorites_folder_chooser")
        chooser = FolderChooser(button)
        assert ax_failures(top, {"favorites_folder_chooser"}) == []
        chooser.set_folder(str(rig.profile))
        seen = []
        assert ax_failures(top, {"favorites_folder_chooser"}, seen) == [], seen
        assert len(seen) == 1 and seen[0][1] == "Button", seen
        top.deleteLater()


# ---- AX-01, Preferences shell and Wallpaper tab ------------------------------------------------


def test_ax01_preferences(tmp_path, watchdog):  # noqa: F811
    """AX-01, on the built, unshown Preferences dialog with the
    Wallpaper page current: no line from `ax_failures` over the ids of
    `_prefs.entries(DONE_TABS)` with one id per filter check box; the row met the tab bar
    of `notebook` as `PageTabList` named "Wallpaper", `save` as `Button` named "Close",
    `wallpaper_auto_rotate` as `CheckBox`, `wallpaper_display_mode` as `ComboBox` with a
    name, and every filter check box as `CheckBox` with a name."""
    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        top.select_page("effects_box")
        filters = ["filter_" + f[1] for f in _prefs.file_options().filters]
        ids = {row["id"] for row in _prefs.entries(bindings.DONE_TABS)} | set(filters)
        seen = []
        failures = ax_failures(top, ids, seen)
        for row in seen:
            print("AX-01 preferences: %s role %s name %r" % row)
        assert failures == [], failures
        met = {label.split(" (")[0]: (role, name) for label, role, name in seen}
        assert ("PageTabList", "Wallpaper") in [(r, n.replace("&", "")) for r, n in met.values()]
        assert (met["save"][0], met["save"][1].replace("&", "")) == ("Button", "Close"), met
        assert met["wallpaper_auto_rotate"][0] == "CheckBox"
        assert met["wallpaper_display_mode"][0] == "ComboBox"
        assert all(met[name][0] == "CheckBox" and met[name][1] for name in filters), met
        assert len(filters) >= 7
    finally:
        rig.close()


# ---- AX-01, General tab ------------------------------------------------------------------------

GENERAL_ROLES = {
    "autostart": "CheckBox", "change_enabled": "CheckBox", "change_interval_text": "EditableText",
    "change_interval_time_unit": "ComboBox", "change_on_start": "CheckBox",
    "internet_enabled": "CheckBox", "sources": "Table", "add_button": "ButtonMenu",
    "open_folder": "Button", "edit_source": "Button", "remove_sources": "ButtonMenu",
    "use_button": "Button", "favorites_folder_chooser": "Button",
    "text_size_system": "CheckBox", "text_size_percent": "Slider"}


def cell_names(view):
    """The accessible names of the `Cell` children of an item view's interface, in order
    (measured offscreen: a table of two rows and three columns gives six, row by row,
    each the cell's `AccessibleTextRole`, else its text)."""
    from PySide6.QtGui import QAccessible

    interface = QAccessible.queryAccessibleInterface(view)
    children = [interface.child(i) for i in range(interface.childCount())]
    return [child.text(QAccessible.Text.Name) for child in children
            if child is not None and child.role() == QAccessible.Role.Cell]


def test_ax01_preferences_general(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """AX-01 General, on the built, unshown Preferences dialog with the
    rows of `_prefs.source_fixture` and the General page current. Control first: a fixture
    table of two rows whose first cell is a check cell with no text → `cell_names` gives
    an empty name for each; with an `AccessibleTextRole` text → none is empty; a
    `QPushButton` has the role `Button` and, once it holds a menu, `ButtonMenu`, and
    `ax_failures` gives no line for either. Then: no
    line from `ax_failures` over the ids of `_prefs.entries(("effects_box",
    "general_tab_box"))` and the two text size ids; the row met each id of
    `GENERAL_ROLES` with that role and a name: the 13 upstream controls (`sources` as
    `Table`, the two menu buttons as `ButtonMenu`), `text_size_system` and
    `text_size_percent`; the `Cell` children of `sources` are three a row and each has a
    name, the check cell of each row included."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QMenu, QPushButton, QTableWidget, QTableWidgetItem, QWidget

    holder = QWidget()
    plain = QPushButton("Add", holder)
    plain.setObjectName("fixture_add")
    roles = [QAccessible.queryAccessibleInterface(plain).role().name]
    lines = ax_failures(holder, {"fixture_add"})
    plain.setMenu(QMenu(plain))
    roles.append(QAccessible.queryAccessibleInterface(plain).role().name)
    lines += ax_failures(holder, {"fixture_add"})
    holder.deleteLater()
    assert roles == ["Button", "ButtonMenu"] and lines == [], (roles, lines)

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    fixture = QTableWidget(2, 3)
    for r in range(2):
        cell = QTableWidgetItem()
        cell.setCheckState(Qt.CheckState.Checked)
        fixture.setItem(r, 0, cell)
        fixture.setItem(r, 1, QTableWidgetItem("folder"))
        fixture.setItem(r, 2, QTableWidgetItem("C:/walls %d" % r))
    bare = cell_names(fixture)
    for r in range(2):
        fixture.item(r, 0).setData(Qt.ItemDataRole.AccessibleTextRole, "Enabled: row %d" % r)
    named = cell_names(fixture)
    fixture.deleteLater()
    assert bare == ["", "folder", "C:/walls 0", "", "folder", "C:/walls 1"], bare
    assert len(named) == 6 and all(named), named

    fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture")
    rig = _prefs.rig(tmp_path / "profile", conf=fx.conf, scheduler=ManualScheduler(),
                     slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        assert "general_tab_box" in bindings.DONE_TABS, bindings.DONE_TABS
        top.select_page("general_tab_box")
        ids = {row["id"] for row in _prefs.entries(("effects_box", "general_tab_box"))}
        ids |= {"text_size_system", "text_size_percent"}
        seen = []
        failures = ax_failures(top, ids, seen)
        for row in seen:
            print("AX-01 preferences general: %s role %s name %r" % row)
        assert failures == [], failures
        met = {label.split(" (")[0]: (role, name) for label, role, name in seen}
        assert {name: met.get(name, (None, ""))[0] for name in GENERAL_ROLES} == GENERAL_ROLES
        assert all(met[name][1].strip() for name in GENERAL_ROLES), met
        assert ("PageTabList", "General") in [(r, n.replace("&", "")) for r, n in met.values()]
        cells = cell_names(_prefs.sources_view(top))
        assert len(cells) == 3 * len(_prefs.SOURCE_ROWS) and all(c.strip() for c in cells), cells
    finally:
        rig.close()


# ---- AX-01, Clock and Quotes tabs --------------------------------------------------------------

CLOCK_ROLES = {"clock_enabled": "CheckBox", "clock_font": "Button", "clock_date_font": "Button"}
QUOTES_ROLES = {
    "quotes_enabled": "CheckBox", "quotes_change_enabled": "CheckBox",
    "quotes_change_interval_text": "EditableText",
    "quotes_change_interval_time_unit": "ComboBox", "quotes_text_color": "Button",
    "quotes_font": "Button", "quotes_text_shadow": "CheckBox", "quotes_bg_color": "Button",
    "quotes_bg_opacity": "Slider", "quotes_hpos": "Slider", "quotes_width": "Slider",
    "quotes_vpos": "Slider", "quotes_authors": "EditableText", "quotes_tags": "EditableText"}
# control id → the id of the label that names it; the four sliders have theirs as buddy.
# Read from the `.ui`: `:971-1997` holds no `mnemonic_widget`; the
# label is the child at `position` 0 of the control's `GtkBox`, or the last id label before
# the control in it: `box28` `label54` `:1126` (0), `quotes_text_color` `:1139` (1),
# `label50` `:1153` (2), `quotes_font` `:1168` (3); `box29` `label51` `:1216` (0),
# `quotes_bg_color` `:1230` (1), `label53` `:1244` (2), `quotes_bg_opacity` `:1271` (4);
# `box33` `label57` `:1343` (0), `quotes_hpos` `:1369` (2); `box32` `label44` `:1404` (0),
# `quotes_width` `:1431` (2); `box34` `label61` `:1479` (0), `quotes_vpos` `:1505` (2);
# `box24` `label47` `:1881` (0), `clock_font` `:1895` (1); `box11` `label29` `:1923` (0),
# `clock_date_font` `:1937` (1)
NAMED_BY = {"clock_font": "label47", "clock_date_font": "label29", "quotes_font": "label50",
            "quotes_text_color": "label54", "quotes_bg_color": "label51",
            "quotes_bg_opacity": "label53", "quotes_hpos": "label57", "quotes_width": "label44",
            "quotes_vpos": "label61"}
# the two color swatch buttons and the default of their option (`variety/Options.py`)
SWATCHES = {"quotes_text_color": (255, 255, 255), "quotes_bg_color": (80, 80, 80)}
TABS_73 = {"clock": ("clock_box", "Clock", CLOCK_ROLES),
           "quotes": ("quotes_box", "Quotes", QUOTES_ROLES)}


def _ax01_tab(tab, tmp_path):
    from PySide6.QtWidgets import QLabel

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    page, title, roles = TABS_73[tab]
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        assert page in bindings.DONE_TABS, bindings.DONE_TABS
        jumble = _prefs.quote_fixture(rig)
        top.select_page(page)
        boxes = (["quote_source_" + name for name in _prefs.quote_names(jumble)]
                 if tab == "quotes" else [])
        ids = {row["id"] for row in _prefs.entries(bindings.DONE_TABS)} | set(boxes)
        seen = []
        failures = ax_failures(top, ids, seen)
        for row in seen:
            print("AX-01 preferences %s: %s role %s name %r" % ((tab,) + row))
        assert failures == [], failures
        met = {label.split(" (")[0]: (role, name) for label, role, name in seen}
        assert {name: met.get(name, (None, ""))[0] for name in roles} == roles
        assert all(met[name][1].strip() for name in roles), met
        assert ("PageTabList", title) in [(r, n.replace("&", "")) for r, n in met.values()]
        assert len(boxes) == (3 if tab == "quotes" else 0)
        assert all(met[name][0] == "CheckBox" and met[name][1].strip() for name in boxes), met
        for control, label_id in NAMED_BY.items():
            if control not in roles:
                continue
            label = _dialogs.child(top, label_id, QLabel)
            text = label.text().replace("&", "").strip().rstrip(":").strip()
            assert text and text in met[control][1], (control, text, met[control])
            if roles[control] == "Slider":
                assert label.buddy() is _dialogs.child(top, control), (control, label.buddy())
            if control in SWATCHES:  # swatch name carries the loaded color
                loaded = tuple(int(c) for c in getattr(_prefs.file_options(), control))[:3]
                assert loaded == SWATCHES[control], (control, loaded)
                want = "%s: %d, %d, %d" % ((text,) + loaded)
                held = _dialogs.child(top, control).accessibleName()
                assert (held, met[control][1]) == (want, want), (control, held, met[control])
    finally:
        rig.close()


def test_ax01_preferences_clock(tmp_path, watchdog):  # noqa: F811
    """AX-01 Clock, on the built, unshown Preferences dialog
    with the Clock page current: no line from `ax_failures` over the ids of
    `_prefs.entries(DONE_TABS)`; the row met `clock_enabled` as `CheckBox` and the two font
    controls as `Button`, each with a name; the name of `clock_font` holds the text of
    `label47` ("Clock font") and the name of `clock_date_font` that of `label29` ("Date
    font"); the tab bar is a `PageTabList` named "Clock"."""
    _ax01_tab("clock", tmp_path)


def test_ax01_preferences_quotes(tmp_path, watchdog):  # noqa: F811
    """AX-01 Quotes, on the built, unshown Preferences dialog
    with the `QuoteJumble` of `_prefs.quote_fixture` and the Quotes page current: no line
    from `ax_failures` over the ids of `_prefs.entries(DONE_TABS)` and the three quote
    source check boxes; the row met each id of `QUOTES_ROLES` with that role and a name,
    and each quote source check box as `CheckBox` with a name; the names of the font
    control and of the two color buttons hold the text of their labels (`label50`,
    `label54`, `label51`); each of the four sliders is the buddy of its label (`label53`,
    `label57`, `label44`, `label61`) and its name holds that label's text. The
    accessible name of each of the two swatch buttons, on the widget and in
    the row met, equals `<label>: <r>, <g>, <b>` of the loaded option (`SWATCHES`)."""
    _ax01_tab("quotes", tmp_path)


# ---- AX-01, Slideshow and Downloading tabs -----------------------------------------------------
# Roles outside `ROLES`, measured offscreen: a `QDoubleSpinBox` reports `SpinBox`, a
# `QPlainTextEdit` `EditableText`.

SLIDESHOW_ROLES = {
    "slideshow_favorites_enabled": "CheckBox", "slideshow_sources_enabled": "CheckBox",
    "slideshow_downloads_enabled": "CheckBox", "slideshow_custom_enabled": "CheckBox",
    "slideshow_custom_chooser": "Button", "slideshow_sort_order": "ComboBox",
    "slideshow_monitor": "ComboBox", "slideshow_mode": "ComboBox",
    "slideshow_seconds": "SpinBox", "slideshow_fade": "Slider", "slideshow_zoom": "Slider",
    "slideshow_pan": "Slider", "btn_slideshow_reset": "Button", "btn_slideshow_start": "Button"}
DOWNLOADING_ROLES = {"fetched_folder_chooser": "Button", "clipboard_enabled": "CheckBox",
                     "clipboard_use_whitelist": "CheckBox", "clipboard_hosts": "EditableText"}
# control id → the id of the widget whose text its name holds; `.ui:2171` `label34`, `:2184`;
# `:2246` `label75`, `:2259`; `:2282` `label77`, `:2295`; `:2371` `label79`, `:2384`; `:2714`
# `label15`, `:2726`; the custom folder button follows its check box (`:2111`, `:2129`)
NAMED_BY_81 = {"slideshow_sort_order": "label34", "slideshow_monitor": "label75",
               "slideshow_mode": "label77", "slideshow_seconds": "label79",
               "fetched_folder_chooser": "label15",
               "slideshow_custom_chooser": "slideshow_custom_enabled"}
BUDDIES_81 = ("slideshow_sort_order", "slideshow_monitor", "slideshow_mode",
              "slideshow_seconds", "fetched_folder_chooser")
TABS_81 = {"slideshow": ("slideshow_box", "Slideshow", SLIDESHOW_ROLES),
           "downloading": ("fetch_box", "Downloading", DOWNLOADING_ROLES)}


def _ax01_tab_81(tab, tmp_path):
    from PySide6.QtWidgets import QLabel

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    page, title, roles = TABS_81[tab]
    rig = _prefs.rig(tmp_path / "profile", conf="clipboard_enabled = True\n",
                     scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        assert page in bindings.DONE_TABS, bindings.DONE_TABS
        top.select_page(page)
        ids = {row["id"] for row in _prefs.entries(bindings.DONE_TABS)}
        seen = []
        failures = ax_failures(top, ids, seen)
        for row in seen:
            print("AX-01 preferences %s: %s role %s name %r" % ((tab,) + row))
        assert failures == [], failures
        met = {label.split(" (")[0]: (role, name) for label, role, name in seen}
        assert {name: met.get(name, (None, ""))[0] for name in roles} == roles
        assert all(met[name][1].strip() for name in roles), met
        assert ("PageTabList", title) in [(r, n.replace("&", "")) for r, n in met.values()]
        for control, source in NAMED_BY_81.items():
            if control not in roles:
                continue
            named_by = _dialogs.child(top, source)
            text = named_by.text().replace("&", "").strip().rstrip(":").strip()
            if source == "slideshow_custom_enabled":
                text = text.split(" (")[0]  # "Custom folder"
            assert text and text in met[control][1], (control, text, met[control])
            if control in BUDDIES_81:
                assert isinstance(named_by, QLabel) and named_by.buddy() is _dialogs.child(
                    top, control), (control, named_by.buddy())
    finally:
        rig.close()


def test_ax01_preferences_slideshow(tmp_path, watchdog):  # noqa: F811
    """AX-01 Slideshow, on the built, unshown Preferences dialog of a rig
    with the slideshow capability, the Slideshow page current: no line from `ax_failures`
    over the ids of `_prefs.entries(DONE_TABS)`; the row met each id of `SLIDESHOW_ROLES`
    with that role and a name (`slideshow_seconds` as `SpinBox`); the three combo boxes and
    `slideshow_seconds` are the buddies of `label34`, `label75`, `label77` and `label79`
    and their names hold those texts; the name of `slideshow_custom_chooser` holds "Custom
    folder"; the tab bar is a `PageTabList` named "Slideshow"."""
    _ax01_tab_81("slideshow", tmp_path)


def test_ax01_preferences_downloading(tmp_path, watchdog):  # noqa: F811
    """AX-01 Downloading, the Downloading page current: no line from
    `ax_failures`; `fetched_folder_chooser` is a `Button`, the buddy of `label15`, with a
    name that holds that label's text; the two check boxes are `CheckBox`;
    `clipboard_hosts` is `EditableText` with a name; the tab bar is a `PageTabList` named
    "Downloading"."""
    _ax01_tab_81("downloading", tmp_path)


# ---- AX-01, Filtering and Customize tabs -------------------------------------------------------

FILTERING_ROLES = dict(
    dict.fromkeys(("landscape_enabled", "min_size_enabled", "lightness_enabled",
                   "desired_color_enabled", "min_rating_enabled", "name_regex_enabled"),
                  "CheckBox"),
    min_size="ComboBox", lightness="ComboBox", min_rating="ComboBox",
    desired_color="Button", name_regex="EditableText")
CUSTOMIZE_ROLES = dict(
    dict.fromkeys(("edit_favorites_operations", "copyto_folder_chooser", "copyto_use_default",
                   "copyto_fix_permissions", "icon_chooser_browse"), "Button"),
    icon="ComboBox", favorites_operations="ComboBox", icon_chooser="EditableText",
    change_lock_screen_box="CheckBox", copyto_enabled="CheckBox")
# control -> the widget whose text its accessible name holds
NAMED_BY_82 = {"min_size": "min_size_enabled", "lightness": "lightness_enabled",
               "min_rating": "min_rating_enabled", "name_regex": "name_regex_enabled",
               "desired_color": "desired_color_enabled", "icon": "label71",
               "favorites_operations": "label70", "copyto_folder_chooser": "label26"}
TABS_82 = {"filtering": ("filtering_box", "Filtering", FILTERING_ROLES, ()),
           "customize": ("customize_box", "Customize", CUSTOMIZE_ROLES, ("copyto_faq_link",))}


def _ax01_page_82(spec, tmp_path, texts=()):
    """One Filtering or Customize page by the `ax_failures` criterion. `spec`: (page id,
    tab title, {id: role}, the link labels of the page). `texts`: the text views and line
    edits of the page that hold a name."""
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QLabel

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    page, title, roles, links = spec
    assert page in bindings.DONE_TABS, bindings.DONE_TABS
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    try:
        top = rig.prefs
        top.select_page(page)
        ids = {row["id"] for row in _prefs.entries(bindings.DONE_TABS)} | set(roles)
        seen = []
        failures = ax_failures(top, ids, seen)
        for row in seen:
            print("AX-01 preferences %s: %s role %s name %r" % ((page,) + row))
        assert failures == [], failures
        met = {label.split(" (")[0]: (role, name) for label, role, name in seen}
        assert {name: met.get(name, (None, ""))[0] for name in roles} == roles
        assert all(met[name][1].strip() for name in tuple(roles) + tuple(texts)), met
        assert ("PageTabList", title) in [(r, n.replace("&", "")) for r, n in met.values()]
        for control, source in NAMED_BY_82.items():
            if control not in roles:
                continue
            text = _dialogs.child(top, source).text().replace("&", "").strip().rstrip(":")
            assert text.strip() and text.strip() in met[control][1], (
                control, text, met[control])
        for name in links:
            label = _dialogs.child(top, name, QLabel)
            interface = QAccessible.queryAccessibleInterface(label)
            named = interface.text(QAccessible.Text.Name).strip()
            print("AX-01 preferences %s: %s role %s name %r" % (
                page, name, interface.role().name, named))
            assert named and "<a" not in named, (name, named)
    finally:
        rig.close()


def test_ax01_preferences_filtering(tmp_path, watchdog):  # noqa: F811
    """AX-01 Filtering, on the built, unshown Preferences dialog, the
    Filtering page current: no line from `ax_failures` over the ids of
    `_prefs.entries(DONE_TABS)`; the row met each id of `FILTERING_ROLES` with that role
    and a name; the names of the three combo boxes, `name_regex` and `desired_color` hold
    the text of the check box in front of each (`NAMED_BY_82`); the tab bar is a
    `PageTabList` named "Filtering"."""
    _ax01_page_82(TABS_82["filtering"], tmp_path)


def test_ax01_preferences_customize(tmp_path, watchdog):  # noqa: F811
    """AX-01 Customize, the Customize page current: no line from
    `ax_failures`; each id of `CUSTOMIZE_ROLES` has that role and a name
    (`icon_chooser_browse` and the hidden `change_lock_screen_box` included); the names of
    `icon`, `favorites_operations` and `copyto_folder_chooser` hold the texts of `label71`,
    `label70` and `label26`; the link label `copyto_faq_link` gives a name with no markup;
    the tab bar is a `PageTabList` named "Customize"."""
    _ax01_page_82(TABS_82["customize"], tmp_path)
