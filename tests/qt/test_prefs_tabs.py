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

"""PFT-01, PFW-01, PSP-01: the Preferences dialog shell, the Wallpaper tab and
`Shell.show_preferences` (`variety/data/ui/PreferencesVarietyDialog.ui:144`
`save`, `:169` `notebook`, `:735-960` `effects_box`, `:4425` `status_message`; upstream
`variety/PreferencesVarietyDialog.py:84-90` Slideshow page and title, `:101-113` status
message, `:303-317` filter check boxes, `:898-907` mode description;
`variety/VarietyWindow.py:229-243` at `07dab4c`; `variety/indicator.py:244`;
`variety/core/engine.py:1711`; `BaseDialog.footer`). The interface is in
`tests/qt/_prefs.py`. Every dialog is built by `_builder.build_prefs` on a profile under
`tmp_path`; a dialog is shown under the offscreen platform alone.
"""

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

TOP = _prefs.TOP


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(conf="", manual=True, **kwargs)` → a `build_prefs` rig (on a `ManualScheduler`
    unless `manual` is False); every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler

    rigs = []

    def _make(conf="", manual=True, name="profile", **kwargs):
        if manual:
            kwargs.setdefault("scheduler", ManualScheduler())
        r = _prefs.rig(tmp_path / name, conf=conf, **kwargs)
        rigs.append(r)
        return r

    yield _make
    for r in rigs:
        r.close()


def _pages(dialog):
    from PySide6.QtWidgets import QTabWidget

    notebook = _dialogs.child(dialog, "notebook", QTabWidget)
    return notebook, [notebook.widget(i) for i in range(notebook.count())]


def _in_scroll_area(widget):
    from PySide6.QtWidgets import QAbstractScrollArea

    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QAbstractScrollArea):
            return True
        parent = parent.parentWidget()
    return False


def _tops(stale=()):
    """The Preferences top-levels outside `stale` (a dialog of an earlier rig can wait for
    its deferred delete)."""
    from PySide6.QtWidgets import QApplication

    return [w for w in QApplication.topLevelWidgets()
            if w.objectName() == TOP and w not in stale]


@pytest.mark.parametrize("case", ["pages", "scroll", "close_outside", "slideshow", "title",
                                  "empty_pages"])
def test_pft01_dialog_shell(case, make, tmp_path):
    """PFT-01. [pages] with the slideshow capability: 11 pages whose object names
    and titles equal the manifest's pages in upstream order (General ... Donate), the
    top-level named `preferences_variety_dialog`, and `effects_box` in `DONE_TABS`.
    [scroll] each page is a `QScrollArea` with `widgetResizable`; `notebook` sits in no
    scroll area; the dialog's `scroll` is None and its `QScrollArea`s are the pages alone
    (`BaseDialog(..., scroll=False)`); the tab bar's two scroll buttons
    report `autoFillBackground()` True with the background role `Window`. [close_outside]
    the dialog is a `BaseDialog`; `save` (text "Close") and
    `status_message` sit in no scroll area and in `footer`; `save` is the one
    `QPushButton` outside the pages; `status_message` is hidden with no message.
    [slideshow] `capabilities().slideshow` False → 10 pages in order, no `slideshow_box`
    widget; the dialog's `caps` equals the platform's capabilities.
    [title] a profile that is not the default → "Variety Preferences (Profile:
    <name>)"; the default profile → "Variety Preferences". [empty_pages] every page outside
    `DONE_TABS` and `_prefs.OPEN_TABS` holds no child widget."""
    from PySide6.QtWidgets import QLabel, QPushButton, QScrollArea, QWidget

    from variety.qt.preferences import bindings

    assert len(_prefs.PAGES) == 11 and tuple(t for _p, t in _prefs.PAGES) == _prefs.TITLES
    if case == "title":
        named = make(name="work")
        assert named.prefs.windowTitle() == "Variety Preferences (Profile: work)"
        named.close()
        plain = make(name="plain", default_profile=True)
        assert plain.prefs.windowTitle() == "Variety Preferences"
        return
    if case == "slideshow":
        rig = make()
        assert rig.platform.capabilities().slideshow is False
        assert rig.prefs.caps == rig.platform.capabilities()  # read once
        notebook, pages = _pages(rig.prefs)
        want = [p for p in _prefs.PAGES if p[0] != "slideshow_box"]
        got = [(page.objectName(), notebook.tabText(i)) for i, page in enumerate(pages)]
        assert got == want, got
        assert rig.prefs.findChildren(QWidget, "slideshow_box") == []
        return
    rig = make(slideshow=True)
    dialog = rig.prefs
    notebook, pages = _pages(dialog)
    if case == "pages":
        got = [(page.objectName(), notebook.tabText(i)) for i, page in enumerate(pages)]
        assert got == list(_prefs.PAGES), got
        assert dialog.objectName() == TOP
        assert "effects_box" in bindings.DONE_TABS, bindings.DONE_TABS
    elif case == "scroll":
        assert len(pages) == 11, len(pages)
        wrong = [page.objectName() for page in pages
                 if not (isinstance(page, QScrollArea) and page.widgetResizable())]
        assert wrong == [], wrong
        assert _in_scroll_area(notebook) is False
        assert _in_scroll_area(notebook.tabBar()) is False
        assert dialog.scroll is None
        areas = dialog.findChildren(QScrollArea)
        assert sorted(map(id, areas)) == sorted(map(id, pages)), [
            a.objectName() or type(a).__name__ for a in areas]
        # the two scroll buttons of the tab bar fill their background
        # with the window role, so no tab label shows through a button
        from PySide6.QtGui import QPalette
        from PySide6.QtWidgets import QToolButton

        fills = {b.objectName(): (b.autoFillBackground(), b.backgroundRole())
                 for b in notebook.tabBar().findChildren(QToolButton)}
        assert fills == dict.fromkeys(("ScrollLeftButton", "ScrollRightButton"),
                                      (True, QPalette.ColorRole.Window)), fills
    elif case == "close_outside":
        from variety.qt.dialogs._parts import BaseDialog

        assert isinstance(dialog, BaseDialog)
        save = _dialogs.child(dialog, "save", QPushButton)
        status = _dialogs.child(dialog, "status_message", QLabel)
        assert save.text().replace("&", "") == "Close", save.text()
        assert (_in_scroll_area(save), _in_scroll_area(status)) == (False, False)
        box = save.parentWidget()
        assert box.objectName() == "dialog-action_area1", box.objectName()
        assert dialog.footer.indexOf(box) >= 0 and dialog.footer.indexOf(status) >= 0
        assert dialog.footer.indexOf(status) < dialog.footer.indexOf(box)
        outside = [b.objectName() or b.text() for b in dialog.findChildren(QPushButton)
                   if not any(page.isAncestorOf(b) for page in pages)]
        assert outside == ["save"], outside
        assert (status.isHidden(), status.text()) == (True, "")
    else:
        later = [page for page in pages
                 if page.objectName() not in bindings.DONE_TABS + _prefs.OPEN_TABS]
        held = {page.objectName(): [w.objectName() or type(w).__name__
                                    for w in (page.widget().findChildren(QWidget)
                                              if page.widget() is not None else [])]
                for page in later}
        assert held == {page.objectName(): [] for page in later}, held
        assert set(_prefs.UNBOUND_TABS) <= set(held), sorted(held)


@pytest.mark.parametrize("case", ["modes", "description", "filters", "filters_refresh"])
def test_pfw01_wallpaper_tab(case, make):
    """PFW-01. [modes] the combo's (data, text) pairs equal (`id`, `title`) of
    `facade.get_display_modes()` in order, and the file's mode is current. [description]
    the label shows the description of the current mode; a second mode chosen → its
    description; a file whose mode id no mode has → no current item and an empty label
    (`:905-907`), and an apply of `wallpaper_auto_rotate` leaves that id in the file
    (upstream writes None, `:979`).
    [filters] one `QCheckBox` `filter_<name>` per `options.filters` entry,
    text `Texts.FILTERS.get(name, name)`, checked = the entry's flag (one flag set in the
    file first). [filters_refresh] 20 `reload()` → the same number of filter check boxes
    in `QApplication.allWidgets()` once the deferred deletes have run."""
    from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLabel

    from variety import Texts
    from variety.qt.preferences import bindings

    rig = make("wallpaper_display_mode = zoom\n")
    dialog, modes = rig.prefs, rig.engine.get_display_modes()
    combo = _dialogs.child(dialog, "wallpaper_display_mode", QComboBox)
    label = _dialogs.child(dialog, "wallpaper_mode_description", QLabel)
    by_id = {m.id: m for m in modes}
    if case == "modes":
        got = [(combo.itemData(i), combo.itemText(i)) for i in range(combo.count())]
        assert got == [(m.id, m.title) for m in modes] and len(got) == 3, got
        assert combo.currentData() == "zoom"
        return
    if case == "description":
        assert label.text() == by_id["zoom"].description
        combo.setCurrentIndex(0)
        assert label.text() == modes[0].description != by_id["zoom"].description
        rig.conf.write_text("wallpaper_display_mode = gone\n", encoding="utf-8")
        dialog.reload()
        assert (combo.currentIndex(), label.text()) == (-1, "")
        rig.scheduler.advance(bindings.LOADING_MS)
        _dialogs.child(dialog, "wallpaper_auto_rotate", QCheckBox).setChecked(False)
        rig.scheduler.advance(bindings.FAST_MS)
        now = _prefs.file_options()
        assert (now.wallpaper_auto_rotate, now.wallpaper_display_mode) == (False, "gone")
        return

    def boxes():
        return [w for w in QApplication.allWidgets()
                if isinstance(w, QCheckBox) and w.objectName().startswith("filter_")
                and dialog.isAncestorOf(w)]

    options = _prefs.file_options()
    names = [f[1] for f in options.filters]
    assert len(names) >= 7 and "Grayscale" in names, names
    if case == "filters":
        for f in options.filters:
            f[0] = f[1] == "Grayscale"
        options.write()
        dialog.reload()
        _dialogs.census()
        got = {w.objectName(): (w.text().replace("&", ""), w.isChecked()) for w in boxes()}
        assert got == {"filter_" + n: (Texts.FILTERS.get(n, n), n == "Grayscale")
                       for n in names}, got
        return
    _dialogs.census()
    before = len(boxes())
    assert before == len(names), (before, names)
    for _ in range(20):
        dialog.reload()
    _dialogs.census()
    assert len(boxes()) == before, len(boxes())


@pytest.mark.parametrize("case", ["once", "reload", "quotes_page", "first_run", "status",
                                  "shell_close"])
def test_psp01_show_preferences(case, make, monkeypatch):
    """PSP-01. [once] two `Shell.show_preferences()` → one dialog, visible, the
    `preferences` window of `Shell._windows`; hidden, a third request shows that one
    (`focus_current=True` is SRC-01 [focus]).
    `Shell.preferences()` is that dialog and its `link_activated` has one receiver; the
    `prefs` of a rig built with its dialog is the `Shell`'s, unshown, with one receiver, and
    `show_preferences()` leaves it the one Preferences top-level; `preferences(create=False)`
    with no dialog is None. [reload]
    visible, the file changed, a second
    request → the control keeps its state (raised, no reload); hidden, a request → the
    control shows the file's value; a change, the window closed and a request 50 ms later →
    the file holds the change after one `write`, the control shows it, and no second apply
    follows (a load first runs a pending apply).
    [quotes_page] the tray entry `quotes_preferences` →
    the current page is `quotes_box`. [first_run]
    `ui_port.show_preferences()` inside a scheduler callback shows the dialog and returns.
    [status] `facade.server_options` with a text for the running version and one for `*`,
    then `ui_port.server_status_changed()` → `status_message` shows the version's text,
    stripped; with the `*` text alone → that text, and the label is no Tab stop
    (`NoFocus`); a text that holds a link → `TabFocus`; with none → hidden and
    empty; a text
    that holds `%SMART_PROFILE_URL%` → hidden and empty (upstream `:94-98`; the port has
    no profile URL). The label wraps (`.ui:4433`), opens no link itself, and its
    `linkActivated` reaches `Platform.open_url` once.
    [shell_close] the dialog visible with an apply pending, `Shell.close()` → 0 `write`, 0
    `reload_config`, 0 `trigger_download` after 1,000 ms, and no Preferences dialog in
    `QApplication.allWidgets()` once the deferred deletes have run."""
    from PySide6.QtCore import SIGNAL, Qt
    from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QTabWidget

    from variety.qt.preferences import bindings
    from variety_lib import varietyconfig

    rig = make("wallpaper_auto_rotate = True\n", manual=case != "first_run", dialog=False,
               slideshow=True)
    _dialogs.census()
    stale = _tops()
    assert [w for w in stale if w.isVisible()] == [], stale
    if case == "first_run":
        order = []

        def start():
            rig.port.show_preferences()
            order.append("returned")

        rig.scheduler.call_soon(start)
        assert spin(lambda: order == ["returned"], timeout=5), order
        assert len(_tops(stale)) == 1 and _tops(stale)[0].isVisible()
        return
    clock = rig.scheduler
    rig.shell.show_preferences()
    tops = _tops(stale)
    assert len(tops) == 1 and tops[0].isVisible(), tops
    dialog = tops[0]
    if case == "once":
        rig.shell.show_preferences()
        assert _tops(stale) == [dialog] and dialog.isVisible()
        assert rig.shell._windows["preferences"] is dialog
        assert rig.shell.preferences() is dialog and rig.shell.preferences(create=False) is dialog
        assert dialog.receivers(SIGNAL("link_activated(QString)")) == 1
        dialog.hide()
        rig.shell.show_preferences()
        assert _tops(stale) == [dialog] and dialog.isVisible()
        rig.close()
        _dialogs.census()
        built = make(name="built", slideshow=True)  # the builder's dialog is the Shell's
        assert built.shell.preferences(create=False) is built.prefs
        assert built.prefs.isVisible() is False
        assert built.prefs.receivers(SIGNAL("link_activated(QString)")) == 1
        built.shell.show_preferences()
        assert _tops(stale) == [built.prefs] and built.prefs.isVisible()
        bare = built.shell._windows.pop("preferences")
        assert built.shell.preferences(create=False) is None
        built.shell._windows["preferences"] = bare
    elif case == "reload":
        check = _dialogs.child(dialog, "wallpaper_auto_rotate", QCheckBox)
        assert check.isChecked() is True
        clock.advance(bindings.LOADING_MS)
        rig.conf.write_text("wallpaper_auto_rotate = False\n", encoding="utf-8")
        rig.shell.show_preferences()
        assert check.isChecked() is True
        dialog.close()
        assert dialog.isVisible() is False
        rig.shell.show_preferences()
        assert _tops(stale) == [dialog] and dialog.isVisible()
        assert check.isChecked() is False
        # a change, hide, a request inside the apply delay
        writes = _prefs.count_writes(monkeypatch)
        clock.advance(bindings.LOADING_MS)
        check.setChecked(True)
        clock.advance(bindings.FAST_MS - 50)
        dialog.close()
        rig.shell.show_preferences()
        assert (len(writes), _prefs.file_options().wallpaper_auto_rotate) == (1, True)
        assert check.isChecked() is True
        clock.advance(5000)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
    elif case == "quotes_page":
        notebook = _dialogs.child(dialog, "notebook", QTabWidget)
        assert notebook.currentWidget().objectName() != "quotes_box"
        rig.shell.tray.actions["quotes_preferences"].trigger()
        assert notebook.currentWidget().objectName() == "quotes_box"
        assert _tops(stale) == [dialog]
    elif case == "status":
        status = _dialogs.child(dialog, "status_message", QLabel)
        assert status.isHidden()
        version = varietyconfig.get_version()
        rig.engine.server_options = {"status_message": {version: "  For this version \n",
                                                        "*": "For every version"}}
        rig.port.server_status_changed()
        assert (status.isHidden(), status.text()) == (False, "For this version")
        rig.engine.server_options = {"status_message": {"*": "For every version"}}
        rig.port.server_status_changed()
        assert (status.isHidden(), status.text()) == (False, "For every version")
        assert status.focusPolicy() == Qt.FocusPolicy.NoFocus  # a plain text is no Tab stop
        rig.engine.server_options = {"status_message": {
            "*": "See <a href=\"https://example.org/status\">the notes</a>"}}
        rig.port.server_status_changed()
        assert status.focusPolicy() == Qt.FocusPolicy.TabFocus  # a link makes it a Tab stop
        rig.engine.server_options = {"status_message": {"0.0.0-other": "Other"}}
        rig.port.server_status_changed()
        assert (status.isHidden(), status.text()) == (True, "")
        rig.engine.server_options = {"status_message": {
            "*": "See <a href=\"%SMART_PROFILE_URL%\">your profile</a>"}}
        rig.port.server_status_changed()
        assert (status.isHidden(), status.text()) == (True, "")
        assert (status.wordWrap(), status.openExternalLinks()) == (True, False)
        url = "https://example.org/status"
        opened = [c for c in rig.platform.calls if c[0] == "open_url"]
        status.linkActivated.emit(url)
        assert [c for c in rig.platform.calls if c[0] == "open_url"] == opened + [
            ("open_url", (url,))], rig.platform.calls
    else:
        writes = _prefs.count_writes(monkeypatch)
        clock.advance(bindings.LOADING_MS)
        dialog.binder.post(bindings.FAST_MS)
        del dialog
        rig.shell.close()
        clock.advance(1000)
        assert (len(writes), _prefs.calls(rig, "reload_config"),
                _prefs.calls(rig, "trigger_download")) == (0, 0, 0)
        _dialogs.census()
        left = [w for w in QApplication.allWidgets()
                if w.objectName() == TOP and w not in stale]
        assert left == [], left


# ---- IT-01: italic labels ------------------------------------------------------------------------

UI_FILE = _prefs.CLONE / "variety" / "data" / "ui" / _prefs.UI
ITALIC = {"effects_box": ("wallpaper_mode_description", "display_mode_experimental_note"),
          "slideshow_box": ("label80",),
          "filtering_box": ("label9",)}


@pytest.mark.parametrize("page", ["effects_box", "slideshow_box", "filtering_box"])
def test_it01_italic_labels(page, make):
    """IT-01 ([slideshow_box] `label80` is italic; [effects_box] known-bad
    `label_upright`; [filtering_box] known-bad `label9_upright`). On a rig with the
    slideshow capability the object names of the page's `QLabel`s whose `font().italic()`
    is True equal the page's entry of the hand list `ITALIC`; the `.ui` holds as many
    `<attribute name="style" value="italic"/>` lines as the list holds names
    (`PreferencesVarietyDialog.ui:830`, `:849`, `:2628`, `:3184`)."""
    from PySide6.QtWidgets import QLabel

    rig = make(slideshow=True)
    body = rig.prefs.pages[page].body
    labels = body.findChildren(QLabel)
    assert len(labels) >= len(ITALIC[page]), labels
    got = sorted(label.objectName() for label in labels if label.font().italic())
    assert got == sorted(ITALIC[page]), got
    lines = [line for line in UI_FILE.read_text(encoding="utf-8").splitlines()
             if line.strip() == '<attribute name="style" value="italic"/>']
    assert len(lines) == sum(len(names) for names in ITALIC.values()) == 4, len(lines)


# ---- TV-01 ---------------------------------------------------------------------------------------

FIT = (640, 312)


def tab_span(bar):
    """`(start, end)`: the x range of the tab bar `bar` that its scroll buttons leave free.
    A scroll button counts when it is not hidden; one in the left half moves the start,
    one in the right half the end."""
    from PySide6.QtWidgets import QToolButton

    start, end = 0, bar.width()
    for button in bar.findChildren(QToolButton):
        if button.isHidden():
            continue
        rect = button.geometry()
        if rect.center().x() < bar.width() / 2:
            start = max(start, rect.x() + rect.width())
        else:
            end = min(end, rect.x())
    return start, end


def tab_in_view(bar):
    """True when the current tab's rectangle lies inside `tab_span(bar)`."""
    start, end = tab_span(bar)
    rect = bar.tabRect(bar.currentIndex())
    return start <= rect.x() and rect.x() + rect.width() <= end


@pytest.mark.parametrize("case", ["shown"])
def test_tv01_current_tab_in_view(case, make):
    """TV-01 [shown] (invariant expected, run at `311b52b` before any line changes; red
    there makes the cause a product defect). Preferences at 640 x 312 under the offscreen
    platform. Control first: on the unshown dialog with the last tab current the current
    tab's rectangle lies outside the span between the scroll buttons (Qt
    `qtabbar.cpp:1450-1453`: `setCurrentIndex` on a tab bar that is not visible skips
    `makeVisible`). Then the dialog is shown, and for each of the 11 tabs made current the
    rectangle lies inside the span (`QTabBar::showEvent`, `:1683-1691`)."""
    from PySide6.QtGui import QGuiApplication

    assert QGuiApplication.platformName() == "offscreen"
    rig = make(slideshow=True)
    dialog = rig.prefs
    notebook, pages = _pages(dialog)
    bar = notebook.tabBar()
    assert len(pages) == 11
    dialog.resize(*FIT)
    dialog.grab()
    rig.app.processEvents()
    assert (dialog.width(), dialog.height()) == FIT
    notebook.setCurrentIndex(len(pages) - 1)
    dialog.grab()
    rig.app.processEvents()
    start, end = tab_span(bar)
    rect = bar.tabRect(bar.currentIndex())
    print("TV-01 unshown: bar width %d, span %r, last tab x %d w %d"
          % (bar.width(), (start, end), rect.x(), rect.width()))
    assert 0 <= start < end < bar.width(), (start, end, bar.width())
    assert dialog.isVisible() is False and tab_in_view(bar) is False, (start, end, rect)
    dialog.show()
    assert spin(lambda: bar.isVisible() and tab_in_view(bar), timeout=5), (
        tab_span(bar), bar.tabRect(bar.currentIndex()))
    seen = {}
    for index in range(len(pages)):
        notebook.setCurrentIndex(index)
        spin(lambda: tab_in_view(bar), timeout=5)
        rect = bar.tabRect(index)
        seen[index] = (tab_in_view(bar), tab_span(bar), (rect.x(), rect.width()))
    print("TV-01 shown: %r" % seen)
    assert (dialog.width(), dialog.height()) == FIT
    assert [index for index, row in seen.items() if not row[0]] == [], seen
