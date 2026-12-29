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

"""KB-01: key events on the dialogs of capture set `7_1` (`QTest.keyClick` moves the focus
of a dialog shown offscreen). Every dialog is shown under the offscreen platform with the
watchdog armed; none is run by `exec`.

`tab_failures(dialog)` (the Preferences tests call it per page). The set is
every visible, enabled child of `dialog` whose `focusPolicy()` holds `TabFocus`. The
expected order is the focus chain (`nextInFocusChain()`, the order `focus_index` numbers)
from the widget that holds the focus once the dialog is shown and active. One line per
defect: no focus widget at the start; a Tab that does not land on the next widget of the
chain; the walk not back at the first widget after one Tab per widget; the same for
Shift+Tab against the reversed chain.

`link_keys(dialog, name)` (the `LinkLabel` form). The
label `name` holds two links. The keys, each from the widget that holds the focus: Tab
from the widget before the label in the chain, Enter; Right, Enter; Right, Enter (the mark
stays on the last link); Left, Enter; then Shift+Tab from the widget after the label,
Enter; then, with the mark on the last link, `setText` with a new text that holds the same
links, Right, Enter (a new text starts with no mark, so Right marks the first link). It
returns one `(step, focus on the label, the addresses `linkActivated` emitted at that
Enter, the marked link's text)` per Enter.
"""

import pytest

from tests.qt import _dialogs
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _label(widget):
    return widget.objectName() or "%s %r" % (_dialogs.qt_class(widget),
                                              getattr(widget, "text", lambda: "")())


def _show(dialog):
    dialog.show()
    dialog.activateWindow()
    spin(timeout=0.05)


def focus_chain(dialog):
    """The widgets of the row's set in focus-chain order, the focus widget first. A widget
    with a focus proxy is outside the set: Qt gives its focus to the proxy, one stop."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget

    members = [w for w in dialog.findChildren(QWidget)
               if w.isVisibleTo(dialog) and w.isEnabled()
               and w.focusPolicy() & Qt.FocusPolicy.TabFocus and w.focusProxy() is None]
    start = dialog.focusWidget()
    if start not in members:
        return members, None
    chain, widget = [start], start.nextInFocusChain()
    while widget is not start and len(chain) <= len(members):
        if widget in members:
            chain.append(widget)
        widget = widget.nextInFocusChain()
    return chain, start


def tab_failures(dialog):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    chain, start = focus_chain(dialog)
    if start is None:
        return ["no focus widget in the set of %d at the start" % len(chain)]
    out = []
    for label, modifier, order in (
            ("Tab", Qt.KeyboardModifier.NoModifier, chain[1:] + chain[:1]),
            ("Shift+Tab", Qt.KeyboardModifier.ShiftModifier, chain[::-1])):
        start.setFocus()
        spin(timeout=0.02)
        for want in order:
            QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Tab, modifier)
            spin(timeout=0.02)
            got = dialog.focusWidget()
            if got is not want:
                out.append("%s: focus on %s, expected %s" % (
                    label, "nothing" if got is None else _label(got), _label(want)))
                break
    return out


# label → its links in reading order as (address, text): `privacy.MAINTEXT`,
# `add_wallhaven.NOTICE` (both links of the notice hold one address)
ACCOUNT = "https://wallhaven.cc/settings/account"
LINKS = {
    "privacy": ("maintext", [
        ("https://www.gnu.org/licenses/gpl-3.0.en.html", "GNU GPLv3 license"),
        ("https://help.unsplash.com/en/articles/2511245-unsplash-api-guidelines",
         "Unsplash")]),
    "add_wallhaven": ("wallhaven_nsfw_notice", [
        (ACCOUNT, "Wallhaven API key"), (ACCOUNT, "Account Settings")]),
}


def link_keys(dialog, name):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    label = _dialogs.child(dialog, name)
    chain, _start = focus_chain(dialog)
    at = chain.index(label)
    before, after = chain[at - 1], chain[(at + 1) % len(chain)]
    emitted, out = [], []
    label.linkActivated.connect(emitted.append)

    def press(key, modifier=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(dialog.focusWidget() or dialog, key, modifier)
        spin(timeout=0.02)

    def enter(step):
        del emitted[:]
        press(Qt.Key.Key_Return)
        out.append((step, dialog.focusWidget() is label, list(emitted),
                    label.selectedText()))

    before.setFocus()
    spin(timeout=0.02)
    press(Qt.Key.Key_Tab)
    enter("Tab")
    for step, key in (("Right", Qt.Key.Key_Right), ("Right at the end", Qt.Key.Key_Right),
                      ("Left", Qt.Key.Key_Left)):
        press(key)
        enter(step)
    after.setFocus()
    spin(timeout=0.02)
    press(Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier)
    enter("Shift+Tab")
    label.setText(label.text() + " ")
    spin(timeout=0.02)
    press(Qt.Key.Key_Right)
    enter("Right after setText")
    return out


def test_kb01_small(rig):
    """KB-01 [small]. Control first, a fixture dialog shown offscreen with a line
    edit, a `QPlainTextEdit` and two buttons: Tab stops in the text box (it takes the key)
    and the row names it; with `setTabChangesFocus(True)` the walk passes, four widgets in
    the chain. Then each of the six dialogs: at least one widget in the set and no line;
    Space on the focused `internet_enabled` of Privacy Notice unchecks it and a second Space
    checks it; Esc hides About. Link keys on Privacy Notice `maintext`
    and Add Wallhaven `wallhaven_nsfw_notice`, two links each: Tab in, Enter →
    `linkActivated` once with the first link's address; Right, Enter → the second; Right
    again, Enter → the second; Left, Enter → the first; Shift+Tab in from the next widget,
    Enter → the last; a new text set on the focused label, Right, Enter → the first; the
    focus stays on the label and the dialog stays open. Each of the six dialogs is shown at
    `_dialogs.first_show_size`."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (QCheckBox, QDialog, QLineEdit, QPlainTextEdit, QPushButton,
                                   QVBoxLayout)

    fixture = QDialog()
    layout = QVBoxLayout(fixture)
    for cls, name in ((QLineEdit, "edit"), (QPlainTextEdit, "text"), (QPushButton, "one"),
                      (QPushButton, "two")):
        widget = cls(fixture)
        widget.setObjectName(name)
        layout.addWidget(widget)
    _show(fixture)
    assert fixture.isActiveWindow(), "the offscreen dialog is not the active window"
    assert len(focus_chain(fixture)[0]) == 4, focus_chain(fixture)
    assert tab_failures(fixture) == ["Tab: focus on text, expected one",
                                     "Shift+Tab: focus on text, expected edit"]
    fixture.findChild(QPlainTextEdit, "text").setTabChangesFocus(True)
    assert tab_failures(fixture) == []
    fixture.close()
    fixture.deleteLater()

    failures, sizes, shown = {}, {}, {}
    for name in _dialogs.DIALOGS:
        dialog = _dialogs.make(name, rig)
        try:
            _show(dialog)
            shown[name] = (dialog.size(), _dialogs.first_show_size(dialog))
            sizes[name] = len(focus_chain(dialog)[0])
            failures[name] = tab_failures(dialog)
            if name == "privacy":
                check = _dialogs.child(dialog, "internet_enabled", QCheckBox)
                check.setFocus()
                spin(timeout=0.02)
                states = [check.isChecked()]
                for _ in range(2):
                    QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Space)
                    spin(timeout=0.02)
                    states.append(check.isChecked())
                assert states == [True, False, True], states
            if name in LINKS:
                label, ((first, text1), (second, text2)) = LINKS[name]
                assert link_keys(dialog, label) == [
                    ("Tab", True, [first], text1), ("Right", True, [second], text2),
                    ("Right at the end", True, [second], text2),
                    ("Left", True, [first], text1),
                    ("Shift+Tab", True, [second], text2),
                    ("Right after setText", True, [first], text1)], name
                assert dialog.isVisible(), name
            if name == "about":
                QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Escape)
                assert spin(lambda: not dialog.isVisible()), "Esc left About visible"
        finally:
            dialog.close()
            dialog.deleteLater()
    assert failures == {name: [] for name in _dialogs.DIALOGS}, failures
    assert all(size >= 1 for size in sizes.values()), sizes
    assert all(size == want for size, want in shown.values()), shown


# ---- KB-01, Preferences shell -------------------------------------------------------------------


def test_kb01_preferences(tmp_path, watchdog):  # noqa: F811
    """KB-01 [pages]. The Preferences dialog shown offscreen with the slideshow
    capability, the focus on the tab bar of `notebook`: Ctrl+Tab moves through the 11
    pages in order and wraps to the first; Ctrl+Shift+Tab from the first page gives the
    last. With the Wallpaper page current: the Tab walk of `tab_failures` gives no line; the
    chain starts at the tab bar, holds `wallpaper_auto_rotate`, `wallpaper_display_mode`
    and every filter check box in that order and ends at `save`; `notebook` itself and a
    page that does not scroll are no Tab stops (the tab bar is the stop; its scroll
    buttons are stops while shown); Space on the focused `wallpaper_auto_rotate`
    unchecks it and a second Space checks it. Control first: a
    fixture dialog with a `QTabWidget` of two pages and a check box gives a chain that
    holds the tab bar and no `QTabWidget` (Qt gives the focus of a widget with a focus
    proxy to the proxy: one stop, `qapplication.cpp:2001-2014` at `v6.12.1`), and
    `tab_failures` gives no line."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (QCheckBox, QDialog, QTabBar, QTabWidget, QVBoxLayout,
                                   QWidget)

    fixture = QDialog()
    rows = QVBoxLayout(fixture)
    tabs = QTabWidget(fixture)
    for title in ("One", "Two"):
        tabs.addTab(QWidget(), title)
    rows.addWidget(tabs)
    rows.addWidget(QCheckBox("Below the tabs", fixture))
    try:
        _show(fixture)
        tabs.tabBar().setFocus()
        spin(timeout=0.02)
        assert tabs.focusProxy() is tabs.tabBar()
        assert tabs.focusPolicy() & Qt.FocusPolicy.TabFocus
        chain, start = focus_chain(fixture)
        assert start is tabs.tabBar(), start
        assert [type(w) for w in chain] == [QTabBar, QCheckBox], chain
        assert tab_failures(fixture) == []
    finally:
        fixture.close()
        fixture.deleteLater()

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        dialog = rig.prefs
        notebook = _dialogs.child(dialog, "notebook", QTabWidget)
        bar = notebook.tabBar()
        _show(dialog)
        assert dialog.isActiveWindow(), "the offscreen dialog is not the active window"
        notebook.setCurrentIndex(0)
        bar.setFocus()
        spin(timeout=0.02)
        visited = []
        for _ in range(notebook.count()):
            QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Tab,
                           Qt.KeyboardModifier.ControlModifier)
            spin(timeout=0.02)
            visited.append(notebook.currentIndex())
        assert notebook.count() == 11 and visited == list(range(1, 11)) + [0], visited
        QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Tab,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        spin(timeout=0.02)
        assert notebook.currentIndex() == 10, notebook.currentIndex()

        dialog.select_page("effects_box")
        bar.setFocus()
        spin(timeout=0.02)
        assert dialog.focusWidget() is bar
        chain, start = focus_chain(dialog)
        names = [w.objectName() for w in chain]
        filters = ["filter_" + f[1] for f in _prefs.file_options().filters]
        assert start is bar and names[-1] == "save", names
        want = ["wallpaper_auto_rotate", "wallpaper_display_mode"] + filters
        assert [n for n in names if n in want] == want, names
        assert "notebook" not in names and "effects_box" not in names, names
        assert tab_failures(dialog) == []
        check = _dialogs.child(dialog, "wallpaper_auto_rotate", QCheckBox)
        check.setFocus()
        spin(timeout=0.02)
        states = [check.isChecked()]
        for _ in range(2):
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Space)
            spin(timeout=0.02)
            states.append(check.isChecked())
        assert states == [True, False, True], states
    finally:
        rig.prefs.close()
        rig.close()


# ---- KB-01, General tab -------------------------------------------------------------------------

GENERAL_ORDER = ["autostart", "text_size_system", "change_enabled", "change_interval_text",
                 "change_interval_time_unit", "change_on_start", "internet_enabled", "sources",
                 "add_button", "open_folder", "edit_source", "remove_sources", "use_button",
                 "favorites_folder_chooser"]


def test_kb01_preferences_general(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """KB-01 General. The Preferences dialog shown offscreen with the rows of
    `_prefs.source_fixture`, the General page current and the `online` row selected (the
    five buttons of the table enabled). The focus chain from the tab bar holds the ids of
    `GENERAL_ORDER` in that order (the `.ui` order, `text_size_system` after `autostart`)
    and ends at `save`; `text_size_percent` is outside it while the box is checked;
    `tab_failures` gives no line, so Tab and Shift+Tab leave the `sources` view, whose
    `tabKeyNavigation()` is False. With the box unchecked the slider is a stop after it and
    the walk still gives no line; Right, Right, Left on the focused slider → 105, 110, 105.
    Space on the check cell of the selected `sources` row, the view focused and that cell
    current, unchecks it and a second Space checks it."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox, QSlider, QTabWidget

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture")
    rig = _prefs.rig(tmp_path / "profile", conf=fx.conf, scheduler=ManualScheduler(),
                     slideshow=True)
    try:
        dialog = rig.prefs
        bar = _dialogs.child(dialog, "notebook", QTabWidget).tabBar()
        dialog.select_page("general_tab_box")
        view = _prefs.sources_view(dialog)
        _show(dialog)
        assert dialog.isActiveWindow(), "the offscreen dialog is not the active window"
        _prefs.select_rows(view, ["online"])
        bar.setFocus()
        spin(timeout=0.02)
        chain, start = focus_chain(dialog)
        names = [w.objectName() for w in chain]
        assert start is bar and names[-1] == "save", names
        assert [n for n in names if n in GENERAL_ORDER] == GENERAL_ORDER, names
        assert "text_size_percent" not in names and "notebook" not in names, names
        assert view.tabKeyNavigation() is False
        assert tab_failures(dialog) == []
        box = _dialogs.child(dialog, "text_size_system", QCheckBox)
        slider = _dialogs.child(dialog, "text_size_percent", QSlider)
        box.setChecked(False)
        bar.setFocus()
        spin(timeout=0.02)
        names = [w.objectName() for w in focus_chain(dialog)[0]]
        assert names[names.index("text_size_system") + 1] == "text_size_percent", names
        assert tab_failures(dialog) == []
        slider.setFocus()
        spin(timeout=0.02)
        values = [slider.value()]
        for key in (Qt.Key.Key_Right, Qt.Key.Key_Right, Qt.Key.Key_Left):
            QTest.keyClick(dialog.focusWidget(), key)
            spin(timeout=0.02)
            values.append(slider.value())
        assert values == [100, 105, 110, 105], values
        row = _prefs.ROW["online"]
        view.setFocus()
        view.setCurrentIndex(view.model().index(row, 0))
        _prefs.select_rows(view, ["online"])
        spin(timeout=0.02)
        assert dialog.focusWidget() is view
        states = [_prefs.table_rows(view)[row][0]]
        for _ in range(2):
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Space)
            spin(timeout=0.02)
            states.append(_prefs.table_rows(view)[row][0])
        assert states == [False, True, False], states
    finally:
        rig.prefs.close()
        rig.close()


# ---- KB-01, Quotes and Clock tabs ---------------------------------------------------------------

# reading order, read from the `.ui`: the children of each `GtkBox` by
# `position`. `quotes_box` `:971`: the options box `:995` (1) with `quotes_enabled` `:1001`
# (0) and `box30` `:1018` (1, the interval controls); `box26` `:1115` (3) with `box28`
# `:1121` (text color, font, shadow) and `box29` `:1212` (backdrop color, opacity); `box31`
# `:1332` (5) with `box33` `:1338` (`quotes_hpos` `:1369` at 2, then `box32` `:1399` at 4
# with `quotes_width`) and `box34` `:1474` (`quotes_vpos`); `box23` `:1566` (8) with
# `quotes_sources_grid` `:1602` (2, `:1640`) and `grid1` `:1680` (5, `:1776`). In `grid1`
# `quotes_tags` has
# `top-attach` 0 (`:1708`) and `quotes_authors` `top-attach` 1 (`:1695`), both
# `left-attach` 1: tags first. The source boxes fill the grid by rows (upstream `:331`)
QUOTES_ORDER = ["quotes_enabled", "quotes_change_enabled", "quotes_change_interval_text",
                "quotes_change_interval_time_unit", "quotes_text_color", "quotes_font",
                "quotes_text_shadow", "quotes_bg_color", "quotes_bg_opacity", "quotes_hpos",
                "quotes_width", "quotes_vpos", "quote_source_Fixture A",
                "quote_source_Fixture B", "quote_source_UNIX fortune program", "quotes_tags",
                "quotes_authors"]
CLOCK_ORDER = ["clock_enabled", "clock_font", "clock_date_font"]
QUOTES_SLIDERS = {"quotes_bg_opacity": 55, "quotes_hpos": 100, "quotes_width": 70,
                  "quotes_vpos": 40}


def test_kb01_preferences_quotes_clock(tmp_path, watchdog):  # noqa: F811
    """KB-01 Quotes and Clock. The Preferences dialog shown offscreen with the
    `QuoteJumble` of `_prefs.quote_fixture`, the `fortune` capability and
    `quotes_change_enabled` True, so every control of the two pages is enabled. With the
    Quotes page current, the focus chain from the tab bar holds the ids of `QUOTES_ORDER`
    in that order, each once, and ends at `save`; `tab_failures` gives no line. On each of
    the four sliders, focused: Left, Left, Right → the default less 1, less 2, less 1.
    Space on the focused `quote_source_Fixture A` unchecks it and a second Space checks
    it. With the Clock page current the chain holds `CLOCK_ORDER` in that order, each once,
    and no id of `QUOTES_ORDER`; `tab_failures` gives no line."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox, QSlider, QTabWidget

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    rig = _prefs.rig(tmp_path / "profile", conf="quotes_change_enabled = True\n",
                     scheduler=ManualScheduler(), slideshow=True, fortune=True)
    try:
        from variety.qt.preferences import bindings

        dialog = rig.prefs
        assert {"quotes_box", "clock_box"} <= set(bindings.DONE_TABS), bindings.DONE_TABS
        _prefs.quote_fixture(rig)
        bar = _dialogs.child(dialog, "notebook", QTabWidget).tabBar()
        dialog.select_page("quotes_box")
        _show(dialog)
        assert dialog.isActiveWindow(), "the offscreen dialog is not the active window"
        bar.setFocus()
        spin(timeout=0.02)
        chain, start = focus_chain(dialog)
        names = [w.objectName() for w in chain]
        assert start is bar and names[-1] == "save", names
        assert [n for n in names if n in QUOTES_ORDER] == QUOTES_ORDER, names
        assert "notebook" not in names and "quotes_box" not in names, names
        assert tab_failures(dialog) == []
        for name, default in QUOTES_SLIDERS.items():
            slider = _dialogs.child(dialog, name, QSlider)
            slider.setFocus()
            spin(timeout=0.02)
            assert dialog.focusWidget() is slider, name
            values = [slider.value()]
            for key in (Qt.Key.Key_Left, Qt.Key.Key_Left, Qt.Key.Key_Right):
                QTest.keyClick(dialog.focusWidget(), key)
                spin(timeout=0.02)
                values.append(slider.value())
            assert values == [default, default - 1, default - 2, default - 1], (name, values)
        box = _dialogs.child(dialog, "quote_source_Fixture A", QCheckBox)
        box.setFocus()
        spin(timeout=0.02)
        states = [box.isChecked()]
        for _ in range(2):
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Space)
            spin(timeout=0.02)
            states.append(box.isChecked())
        assert states == [True, False, True], states

        dialog.select_page("clock_box")
        bar.setFocus()
        spin(timeout=0.02)
        chain, start = focus_chain(dialog)
        names = [w.objectName() for w in chain]
        assert start is bar and names[-1] == "save", names
        assert [n for n in names if n in CLOCK_ORDER] == CLOCK_ORDER, names
        assert [n for n in names if n in QUOTES_ORDER] == [], names
        assert tab_failures(dialog) == []
    finally:
        rig.prefs.close()
        rig.close()


# ---- KB-01, Slideshow and Downloading -----------------------------------------------------------
# The order of the controls in the `.ui`: `slideshow_box` `:2049`, `:2068`, `:2086`, `:2111`,
# `:2129`, `:2184`, `:2259`, `:2295`, `:2384`, `:2442`, `:2496`, `:2549`, `:2591`, `:2638`;
# `fetch_box` `:2726`, `:2837`, `:2859`, `:2890`.
SLIDESHOW_ORDER = ["slideshow_favorites_enabled", "slideshow_sources_enabled",
                   "slideshow_downloads_enabled", "slideshow_custom_enabled",
                   "slideshow_custom_chooser", "slideshow_sort_order", "slideshow_monitor",
                   "slideshow_mode", "slideshow_seconds", "slideshow_fade", "slideshow_zoom",
                   "slideshow_pan", "btn_slideshow_reset", "btn_slideshow_start"]
DOWNLOADING_ORDER = ["fetched_folder_chooser", "clipboard_enabled", "clipboard_use_whitelist",
                     "clipboard_hosts"]
# slider → (default position, single step)
SLIDESHOW_STEPS = {"slideshow_fade": (40, 5), "slideshow_zoom": (20, 5), "slideshow_pan": (5, 1)}


def test_kb01_preferences_slideshow_downloading(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """KB-01 Slideshow and Downloading. The Preferences dialog shown offscreen on a
    rig with the slideshow capability and `clipboard_enabled` True, so every control of
    the two pages is enabled. With the Slideshow page current, the focus chain from the tab
    bar holds the ids of `SLIDESHOW_ORDER` in that order, each once, and ends at `save`;
    `tab_failures` gives no line. On each of the three sliders, focused: Left, Left, Right
    → the default less one single step, less two, less one. On the focused
    `slideshow_seconds`: Up, Down, Down → 6.5, 6.0, 5.5. With the Downloading page current
    the chain holds `DOWNLOADING_ORDER` in that order, each once, and no id of
    `SLIDESHOW_ORDER`; `tab_failures` gives no line; Tab on the focused `clipboard_hosts`
    moves the focus to the next stop of the chain and leaves its text (`tabChangesFocus`).
    With four keys typed into the edit first, no apply is posted before the Tab (0 `write`
    after 5 s) and the Tab posts one: 0 `write` at 99 ms, one at 100 ms.
    Each read after a key waits on its condition, 2 s at most."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDoubleSpinBox, QPlainTextEdit, QSlider, QTabWidget

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    rig = _prefs.rig(tmp_path / "profile", conf="clipboard_enabled = True\n",
                     scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        dialog = rig.prefs
        assert {"slideshow_box", "fetch_box"} <= set(bindings.DONE_TABS), bindings.DONE_TABS
        bar = _dialogs.child(dialog, "notebook", QTabWidget).tabBar()

        def focus(widget):
            widget.setFocus()
            assert spin(lambda: dialog.focusWidget() is widget, 2.0), widget.objectName()

        def key(code, done):
            QTest.keyClick(dialog.focusWidget(), code)
            spin(done, 2.0)

        dialog.select_page("slideshow_box")
        dialog.show()
        dialog.activateWindow()
        assert spin(dialog.isActiveWindow, 2.0), "the offscreen dialog is not the active window"
        focus(bar)
        chain, start = focus_chain(dialog)
        names = [w.objectName() for w in chain]
        assert start is bar and names[-1] == "save", names
        assert [n for n in names if n in SLIDESHOW_ORDER] == SLIDESHOW_ORDER, names
        assert tab_failures(dialog) == []
        for name, (default, step) in SLIDESHOW_STEPS.items():
            slider = _dialogs.child(dialog, name, QSlider)
            focus(slider)
            values = [slider.value()]
            for code, want in ((Qt.Key.Key_Left, default - step),
                               (Qt.Key.Key_Left, default - 2 * step),
                               (Qt.Key.Key_Right, default - step)):
                key(code, lambda want=want: slider.value() == want)
                values.append(slider.value())
            assert values == [default, default - step, default - 2 * step, default - step], (
                name, values)
        seconds = _dialogs.child(dialog, "slideshow_seconds", QDoubleSpinBox)
        focus(seconds)
        values = [seconds.value()]
        for code, want in ((Qt.Key.Key_Up, 6.5), (Qt.Key.Key_Down, 6.0), (Qt.Key.Key_Down, 5.5)):
            key(code, lambda want=want: seconds.value() == want)
            values.append(seconds.value())
        assert values == [6.0, 6.5, 6.0, 5.5], values

        dialog.select_page("fetch_box")
        focus(bar)
        chain, start = focus_chain(dialog)
        names = [w.objectName() for w in chain]
        assert start is bar and names[-1] == "save", names
        assert [n for n in names if n in DOWNLOADING_ORDER] == DOWNLOADING_ORDER, names
        assert [n for n in names if n in SLIDESHOW_ORDER] == [], names
        assert tab_failures(dialog) == []
        hosts = _dialogs.child(dialog, "clipboard_hosts", QPlainTextEdit)
        focus(hosts)
        rig.scheduler.advance(5000)  # the applies the keys above posted have run
        writes = _prefs.count_writes(monkeypatch)
        QTest.keyClicks(hosts, "x.io")
        text = hosts.toPlainText()
        assert "x.io" in text, text
        rig.scheduler.advance(5000)
        assert len(writes) == 0, len(writes)
        after = chain[(chain.index(hosts) + 1) % len(chain)]
        key(Qt.Key.Key_Tab, lambda: dialog.focusWidget() is after)
        assert dialog.focusWidget() is after, dialog.focusWidget()
        assert hosts.toPlainText() == text
        rig.scheduler.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0, len(writes)
        rig.scheduler.advance(1)
        assert len(writes) == 1, len(writes)
    finally:
        rig.prefs.close()
        rig.close()


# ---- KB-01, Filtering and Customize -------------------------------------------------------------

FILTERING_ORDER = ["landscape_enabled", "min_size_enabled", "min_size", "lightness_enabled",
                   "lightness", "desired_color_enabled", "desired_color", "min_rating_enabled",
                   "min_rating", "name_regex_enabled", "name_regex"]
CUSTOMIZE_ORDER = ["icon", "icon_chooser", "icon_chooser_browse", "favorites_operations",
                   "edit_favorites_operations", "copyto_enabled", "copyto_folder_chooser",
                   "copyto_use_default", "copyto_faq_link"]
# hidden at the start of the Customize part; `icon_chooser` and its button after index 0
CUSTOMIZE_HIDDEN = ("change_lock_screen_box", "copyto_fix_permissions")
# combo → (index at the start, the key that moves it by one, the index after)
COMBO_KEYS = {"min_size": (1, "Key_Down", 2), "lightness": (0, "Key_Down", 1),
              "min_rating": (3, "Key_Down", 4), "icon": (7, "Key_Down", 8),
              "favorites_operations": (3, "Key_Up", 2)}


def test_kb01_preferences_filtering_customize(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """KB-01 Filtering and Customize. The Preferences dialog shown offscreen on a
    profile with the five `*_enabled` filters True, `icon` a file, `copyto_enabled` True
    with a folder that is not the default, `customize.copyto_state` replaced, and the
    platform's `lock_screen` False. With the Filtering page current the focus chain from
    the tab bar holds `FILTERING_ORDER` in that order, each once, and ends at `save`;
    `tab_failures` gives no line; Space on the focused `landscape_enabled` unchecks it.
    With the Customize page current the chain holds `CUSTOMIZE_ORDER` in that order, each
    once, and no id of `FILTERING_ORDER`; the hidden `change_lock_screen_box` and
    `copyto_fix_permissions` are no Tab stop; `tab_failures` gives no line. On each combo
    of `COMBO_KEYS`, focused on its page: the key moves the index by one and the opposite
    key moves it back. With `icon` at index 0 the chain holds neither `icon_chooser` nor
    `icon_chooser_browse`. Each read after a key waits on its condition, 2 s at most."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox, QComboBox, QTabWidget

    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    assert {"filtering_box", "customize_box"} <= set(bindings.DONE_TABS), bindings.DONE_TABS
    other, image = tmp_path / "copy here", tmp_path / "my icon.png"
    other.mkdir()
    image.write_bytes(b"\x89PNG\r\n\x1a\n")
    conf = "".join("%s_enabled = True\n" % name for name in (
        "min_size", "lightness", "desired_color", "min_rating", "name_regex", "copyto"))
    conf += "icon = %s\ncopyto_folder = %s\n" % (image, other)
    _prefs.copyto_fixture(monkeypatch)
    rig = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler())
    try:
        dialog = rig.prefs
        bar = _dialogs.child(dialog, "notebook", QTabWidget).tabBar()

        def focus(widget):
            widget.setFocus()
            assert spin(lambda: dialog.focusWidget() is widget, 2.0), widget.objectName()

        def key(code, done):
            QTest.keyClick(dialog.focusWidget(), code)
            spin(done, 2.0)

        def chain_names(order):
            focus(bar)
            chain, start = focus_chain(dialog)
            names = [w.objectName() for w in chain]
            assert start is bar and names[-1] == "save", names
            assert [n for n in names if n in order] == order, names
            return names

        def combos(page):
            for name, (first, code, after) in COMBO_KEYS.items():
                combo = _dialogs.child(dialog, name, QComboBox)
                if not dialog.pages[page].isAncestorOf(combo):
                    continue
                focus(combo)
                back = "Key_Up" if code == "Key_Down" else "Key_Down"
                got = [combo.currentIndex()]
                for step, want in ((code, after), (back, first)):
                    key(getattr(Qt.Key, step), lambda want=want: combo.currentIndex() == want)
                    got.append(combo.currentIndex())
                assert got == [first, after, first], (name, got)

        dialog.select_page("filtering_box")
        dialog.show()
        dialog.activateWindow()
        assert spin(dialog.isActiveWindow, 2.0), "the offscreen dialog is not the active window"
        chain_names(FILTERING_ORDER)
        assert tab_failures(dialog) == []
        box = _dialogs.child(dialog, "landscape_enabled", QCheckBox)
        focus(box)
        assert box.isChecked() is True
        key(Qt.Key.Key_Space, lambda: not box.isChecked())
        assert box.isChecked() is False
        combos("filtering_box")

        dialog.select_page("customize_box")
        names = chain_names(CUSTOMIZE_ORDER)
        assert [n for n in names if n in FILTERING_ORDER + list(CUSTOMIZE_HIDDEN)] == [], names
        assert tab_failures(dialog) == []
        combos("customize_box")
        _dialogs.child(dialog, "icon", QComboBox).setCurrentIndex(0)
        focus(bar)
        names = [w.objectName() for w in focus_chain(dialog)[0]]
        assert [n for n in names if n.startswith("icon")] == ["icon"], names
    finally:
        rig.prefs.close()
        rig.close()
