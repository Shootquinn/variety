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

"""ST-01 and the static-page rows of GT-02, AX-01 and KB-01: the Tips, Changelog and Donate
pages of Preferences (`variety/data/ui/PreferencesVarietyDialog.ui:3900-4407`;
upstream `variety/PreferencesVarietyDialog.py:335-348`). Every dialog is built
by `_builder.build_prefs` on a profile under `tmp_path`; `Platform.open_url` is the fake
platform's recorder, so no browser starts.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- `bindings.DONE_TABS` holds `tips_and_tricks_box`, `changelog_box`, `donate_box`, and with
  them the 11 page ids of `dialog.PAGES` in order.
- `textview1` and `textview2`: read-only text views with `toPlainText()`, `isReadOnly()`
  and `tabChangesFocus()` True. `static.CHANGES` is the path `textview2` reads.
- The seven `linkbutton*` and `copyto_faq_link` are `LinkLabel`s named by their Glade ids;
  each holds one link with its `.ui` URI as `href`; one with a `.ui` label shows that label
  and has the URI as tooltip, one without shows the URI.
- `donate_bitcoin_address`: a read-only `QLineEdit`.
- `tips_scrolled_window`, `changes_scrolled_window`: a widget of an A7 class each, or one
  waiver row each (sub-task `8.2b`).
"""

import html
import logging
import re

import pytest

from tests.qt import _dialogs, _prefs, test_accessible, test_glade_trace, test_keys
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

TITLES = {"tips_and_tricks_box": "Tips", "changelog_box": "Changelog", "donate_box": "Donate"}


def _links(page):
    return [name for name, row in _prefs.LINKS.items() if row[0] == page]


def _linked(page):
    return {name: ("linkActivated(QString)", 1) for name in _links(page)}


def _labels(*names):
    return dict.fromkeys(names, "QLabel")


# the `test_glade_trace.TABS_82` shape; no entry of the three pages lists a handler
GT_82B = {
    "tips": ("tips_and_tricks_box", 12, [], _labels(
        "label20", "label23", "label21", "label3", "linkbutton3", "linkbutton1",
        "linkbutton5"), {}, _linked("tips_and_tricks_box"), {}),
    "changelog": ("changelog_box", 12, [], _labels(
        "label24", "label5", "label27", "label35", "linkbutton6", "linkbutton7",
        "linkbutton9"), {}, _linked("changelog_box"), {}),
    "donate": ("donate_box", 8, [], dict(_labels(
        "label30", "label31", "donate_bitcoin_label", "linkbutton4"),
        donate_bitcoin_address="QLineEdit"), {}, _linked("donate_box"), {}),
}
# the `test_accessible.TABS_82` shape, then the ids that hold a name outside the roles
AX_82B = {
    "tips": (("tips_and_tricks_box", "Tips", {}, tuple(_links("tips_and_tricks_box"))),
             ("textview1",)),
    "changelog": (("changelog_box", "Changelog", {}, tuple(_links("changelog_box"))),
                  ("textview2",)),
    "donate": (("donate_box", "Donate", {"donate_bitcoin_address": "EditableText"},
                ("linkbutton4",)), ()),
}


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(page=None, **kwargs)` → a `build_prefs` rig on a `ManualScheduler` with the
    three static pages in `DONE_TABS`; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rigs = []

    def _make(page=None, **kwargs):
        assert set(_prefs.STATIC_PAGES) <= set(bindings.DONE_TABS), bindings.DONE_TABS
        r = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), **kwargs)
        rigs.append(r)
        if page:
            r.prefs.select_page(page)
        return r

    yield _make
    for r in rigs:
        r.close()


def _visible_text(label):
    return html.unescape(re.sub(r"<[^>]+>", "", label.text())).strip()


def _settle(rig):
    """Lay the unshown dialog of `rig` out: two dropped grabs, an event pass after each."""
    for _pass in range(2):
        rig.prefs.grab()
        rig.app.processEvents()


def _colors(widget):
    """`Counter` of the (r, g, b) pixels of `widget.grab()`."""
    from collections import Counter

    image = widget.grab().toImage()
    return Counter(image.pixelColor(x, y).getRgb()[:3]
                   for x in range(image.width()) for y in range(image.height()))


def _text_color(count):
    """The color of `count` farthest from its most frequent one: the text color."""
    back = count.most_common(1)[0][0]
    return max(count, key=lambda c: sum(abs(a - b) for a, b in zip(c, back)))


@pytest.mark.parametrize("case", ["tips", "changes", "links", "donate", "link_disabled",
                                  "links_grid"])
def test_st01_static_pages(case, make, tmp_path, monkeypatch, caplog):
    """ST-01. [tips] `textview1` is read-only and its text equals the tips of
    `Texts.TIPS` joined by blank lines with `{PROFILE_PATH}` replaced by
    `get_profile_path(expanded=False)`; it holds the rig's profile path, no
    `{PROFILE_PATH}` and no `~/.config`. [changes] `textview2` is read-only and its text
    equals `data/ui/changes.txt`, the path `static.CHANGES` names; with `static.CHANGES`
    replaced by a missing path a new dialog shows an empty view and logs one WARNING.
    [links] the page holds the eight link labels of `_prefs.LINKS`, each on its page; each
    holds its `.ui` URI as the one `href`; `linkActivated` of each gives one
    `Platform.open_url` with that URI; a label with a `.ui` text shows it and has the URI
    as tooltip; a label without one shows the URI. [donate] `donate_bitcoin_address` is a
    read-only `QLineEdit` that holds the `.ui` address. [link_disabled] the grab of the
    enabled `linkbutton4` holds its link color; disabled,
    the grab holds no pixel of that color and its text color is within 8 a channel of a
    disabled plain `QLabel` with the same text, font and size (Qt holds
    the visible text as plain text in an underlined font); enabled again, the grab holds
    the pixels of the first. [links_grid]
    (`.ui:3953`, `:4149` `column-homogeneous`, two
    columns) on Tips and Changelog `label3` and `label35` start at the grid's mid-width ±
    the spacing, the third link starts at its label's x, the first two links at the
    grid's x, and the first and the third link have one x each over the two pages."""
    from PySide6.QtWidgets import QLabel, QLineEdit, QWidget

    import variety.profile as profile_module
    from variety import Texts

    if case == "tips":
        rig = make("tips_and_tricks_box")
        view = _dialogs.child(rig.prefs, "textview1")
        path = profile_module.get_profile_path(expanded=False)
        want = "\n\n".join(tip.replace("{PROFILE_PATH}", path) for tip in Texts.TIPS)
        assert view.isReadOnly() is True
        assert view.toPlainText() == want
        assert path in want and "{PROFILE_PATH}" not in want and "~/.config" not in want
        return
    if case == "changes":
        import importlib

        static = importlib.import_module("variety.qt.preferences.static")
        rig = make("changelog_box")
        view = _dialogs.child(rig.prefs, "textview2")
        with open(static.CHANGES, encoding="utf-8") as f:
            want = f.read()
        assert str(static.CHANGES).replace("\\", "/").endswith("data/ui/changes.txt")
        assert view.isReadOnly() is True
        assert want.strip() and view.toPlainText().rstrip("\n") == want.rstrip("\n")
        rig.close()
        monkeypatch.setattr(static, "CHANGES", str(tmp_path / "no such" / "changes.txt"))
        with caplog.at_level(logging.WARNING):
            del caplog.records[:]
            bare = make("changelog_box")
            warned = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert _dialogs.child(bare.prefs, "textview2").toPlainText() == ""
        assert len(warned) == 1 and "changes.txt" in warned[0].getMessage(), [
            r.getMessage() for r in warned]
        return
    if case == "link_disabled":
        from PySide6.QtCore import Qt

        rig = make("donate_box")
        label = _dialogs.child(rig.prefs, "linkbutton4", QLabel)
        _settle(rig)
        before = _colors(label)
        link = _text_color(before)
        source = label.text()
        visible = html.unescape(re.sub(r"<[^>]+>", "", source))
        assert label.isEnabled() is True and len(before) > 1, before.most_common(3)
        assert "<a " in source and visible and "<" not in visible
        label.setEnabled(False)
        _settle(rig)
        off = _colors(label)
        # the reference is a disabled
        # plain `QLabel` with the same text, font and size, drawn by the style. The palette's
        # disabled `WindowText` is the window text color on the native Light palette.
        plain = QLabel(visible, label.parentWidget())
        plain.setFont(label.font())
        plain.resize(label.size())
        plain.setEnabled(False)
        gray = _text_color(_colors(plain))
        plain.deleteLater()
        apart = max(abs(a - b) for a, b in zip(_text_color(off), gray))
        print("ST-01 link_disabled: link %r, disabled text %r, disabled plain label %r, "
              "link pixels %d then %d" % (link, _text_color(off), gray, before[link],
                                          off[link]))
        assert gray != link
        assert off[link] == 0 and apart <= 8, (off[link], _text_color(off), gray)
        # the form: Qt holds the visible text as plain text in an underlined font, and the
        # label still answers with the text as set
        assert label.text() == source
        assert QLabel.text(label) == visible and label.textFormat() == Qt.TextFormat.PlainText
        assert label.font().underline() is True
        label.setEnabled(True)
        _settle(rig)
        assert QLabel.text(label) == source and label.font().underline() is False
        assert label.textFormat() != Qt.TextFormat.PlainText
        assert _colors(label) == before
        return
    if case == "links_grid":
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QGridLayout

        rig = make()
        # two columns of one width need a grid twice as wide as its widest link: the
        # offscreen font gives `linkbutton1` 552 px of a 762 px grid at the hint width
        hint = rig.prefs.sizeHint()
        rig.prefs.resize(hint.width() + 600, hint.height())
        first, third, seen = [], [], {}
        for page, column_label, links in (
                ("tips_and_tricks_box", "label3", ("linkbutton3", "linkbutton1", "linkbutton5")),
                ("changelog_box", "label35", ("linkbutton6", "linkbutton7", "linkbutton9"))):
            rig.prefs.select_page(page)
            _settle(rig)
            body = rig.prefs.pages[page].body
            grids = body.findChildren(QGridLayout)
            assert len(grids) == 1, (page, grids)
            area = grids[0].geometry()

            def x(name):
                return _dialogs.child(rig.prefs, name, QLabel).mapTo(body, QPoint(0, 0)).x()

            middle = area.x() + area.width() / 2
            seen[page] = (area.x(), area.width(), x(column_label), [x(n) for n in links])
            assert abs(x(column_label) - middle) <= max(grids[0].horizontalSpacing(), 0) + 1, (
                page, seen[page], grids[0].horizontalSpacing())
            assert x(links[2]) == x(column_label) and x(links[0]) == x(links[1]) == area.x(), (
                page, seen[page])
            first.append(x(links[0]))
            third.append(x(links[2]))
        print("ST-01 links_grid: %r" % seen)
        assert len(set(first)) == 1 and len(set(third)) == 1, (first, third)
        return
    if case == "donate":
        rig = make("donate_box")
        field = _dialogs.child(rig.prefs, "donate_bitcoin_address", QLineEdit)
        assert rig.prefs.pages["donate_box"].isAncestorOf(field)
        assert (field.isReadOnly(), field.text()) == (True, _prefs.BITCOIN)
        return
    rig = make()
    dialog = rig.prefs
    assert len(_prefs.LINKS) == 8
    with_href = [w.objectName() for w in dialog.findChildren(QLabel)
                 if any(page.isAncestorOf(w) for name, page in dialog.pages.items()
                        if name in _prefs.STATIC_PAGES) and "href=" in w.text()]
    assert sorted(with_href) == sorted(n for n, row in _prefs.LINKS.items()
                                       if row[0] in _prefs.STATIC_PAGES), with_href
    for name, (page, uri, text) in _prefs.LINKS.items():
        label = _dialogs.child(dialog, name, QLabel)
        assert dialog.pages[page].isAncestorOf(label), name
        assert len(dialog.findChildren(QWidget, name)) == 1
        hrefs = [html.unescape(h) for h in re.findall(r'href="([^"]*)"', label.text())]
        assert hrefs == [uri], (name, hrefs)
        before = [c for c in rig.platform.calls if c[0] == "open_url"]
        label.linkActivated.emit(hrefs[0])
        after = [c for c in rig.platform.calls if c[0] == "open_url"]
        assert after == before + [("open_url", (uri,))], (name, after[len(before):])
        if text is None:
            assert _visible_text(label) == uri, (name, _visible_text(label))
        else:
            assert (_visible_text(label), label.toolTip()) == (text, uri), name


@pytest.mark.parametrize("case", ["forward", "reverse", "handlers"])
@pytest.mark.parametrize("tab", sorted(GT_82B))
def test_gt02_preferences_static(tab, case, tmp_path, watchdog):  # noqa: F811
    """GT-02 Tips, Changelog, Donate by the criterion of GT-02 Filtering
    (`test_glade_trace._gt02_page_82`). The pages have 12, 12 and 8 manifest entries.
    [forward] 0 missing (a scrolled window is a widget or a waiver row; the text view an
    A7 class), 0 wrong class; the labels and the link labels of `GT_82B` are `QLabel`,
    `donate_bitcoin_address` a `QLineEdit`; each label shows its manifest text. [reverse]
    0 extra; the page holds no named widget without an entry. [handlers] the entries list
    no handler; each link label of the page has a `linkActivated` receiver."""
    test_glade_trace._gt02_page_82(GT_82B[tab], case, tmp_path)


def test_gt02_preferences_whole_dialog(tmp_path, watchdog):  # noqa: F811
    """GT-02 [whole_dialog] (zero check). `DONE_TABS` is the 11 page ids
    of `dialog.PAGES` in order. On the built, unshown Preferences dialog of a rig with the
    slideshow capability, the trace over the entries of all 11 pages with the waiver rows
    gives 0 missing, 0 wrong class and 0 extra (the A7 names of `_prefs.value_labels`
    aside). Each of `tips_scrolled_window` and `changes_scrolled_window` is a widget of
    the dialog or a waiver row with the clause "no removed features" and the sub-task
    `8.2b`."""
    import csv

    from tests._harness import glade_trace
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings, dialog as dialog_module

    pages = [page for page, _title in _prefs.PAGES]
    assert len(pages) == 11 and pages == [row[0] for row in dialog_module.PAGES]
    assert list(bindings.DONE_TABS) == pages, bindings.DONE_TABS
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        jumble = _prefs.quote_fixture(rig)
        rows = _prefs.entries(tuple(pages))
        names = _prefs.repeated_names(_prefs.file_options(), jumble)
        walked = test_glade_trace.walk_with_actions(rig.prefs)
        found = {w["objectName"] for w in walked if w["objectName"]}
        missing, extra, wrong = glade_trace.trace(rows, walked, _dialogs.waivers(), names)
        extra = [name for name in extra if name not in _prefs.value_labels(rows)]
        print("GT-02 whole_dialog: %d entries, %d widgets, %d missing, %d extra, %d wrong"
              % (len(rows), len(walked), len(missing), len(extra), len(wrong)))
        assert (missing, extra, wrong) == ([], [], []), (missing, extra, wrong)
        with open(_dialogs.WAIVERS, newline="", encoding="utf-8") as f:
            held = {row["Glade id"]: (row["clause"], row["approver"], row["sub-task"])
                    for row in csv.DictReader(f)}
        # the two rows carry the approver "code review"
        for name in _prefs.SCROLLED_82:
            assert name in found or held.get(name) == (
                "no removed features", "code review", "8.2b"), (name, held.get(name))
    finally:
        rig.close()


@pytest.mark.parametrize("tab", sorted(AX_82B))
def test_ax01_preferences_static(tab, tmp_path, watchdog):  # noqa: F811
    """AX-01 Tips, Changelog, Donate by the criterion of AX-01 Filtering
    (`test_accessible._ax01_page_82`), the page current: no line from `ax_failures`; each
    link label of the page gives a name with no markup; `textview1`, `textview2` and
    `donate_bitcoin_address` (role `EditableText`) have a name; the tab bar is a
    `PageTabList` named by the page's title."""
    spec, texts = AX_82B[tab]
    test_accessible._ax01_page_82(spec, tmp_path, texts)


def test_kb01_preferences_static(make):
    """KB-01 Tips, Changelog, Donate. The Preferences dialog shown
    offscreen. Per page, current: the focus chain from the tab bar holds the page's link
    labels in `.ui` order, each once, and ends at `save`; `tab_failures` gives no line;
    with the focus moved onto a link label by Tab from the stop before it, Enter gives one
    `Platform.open_url` with the label's URI; Tab on the focused text view of Tips and of
    Changelog moves the focus to the next stop of the chain. Each read after a key waits
    on its condition, 2 s at most."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QTabWidget

    rig = make()
    dialog = rig.prefs
    bar = _dialogs.child(dialog, "notebook", QTabWidget).tabBar()

    def focus(widget):
        widget.setFocus()
        assert spin(lambda: dialog.focusWidget() is widget, 2.0), widget.objectName()

    def key(code, done):
        QTest.keyClick(dialog.focusWidget(), code)
        spin(done, 2.0)

    def opened():
        return [c for c in rig.platform.calls if c[0] == "open_url"]

    dialog.select_page("tips_and_tricks_box")
    dialog.show()
    dialog.activateWindow()
    assert spin(dialog.isActiveWindow, 2.0), "the offscreen dialog is not the active window"
    views = {page: name for name, page in _prefs.TEXT_VIEWS.items()}
    for page in _prefs.STATIC_PAGES:
        dialog.select_page(page)
        focus(bar)
        chain, start = test_keys.focus_chain(dialog)
        names = [w.objectName() for w in chain]
        links = _links(page)
        assert start is bar and names[-1] == "save", names
        assert [n for n in names if n in _prefs.LINKS] == links, names
        assert test_keys.tab_failures(dialog) == []
        for name in links:
            label = _dialogs.child(dialog, name)
            focus(chain[chain.index(label) - 1])
            key(Qt.Key.Key_Tab, lambda: dialog.focusWidget() is label)
            assert dialog.focusWidget() is label, name
            before = opened()
            key(Qt.Key.Key_Return, lambda: len(opened()) > len(before))
            assert opened() == before + [("open_url", (_prefs.LINKS[name][1],))], name
        if page in views:
            view = _dialogs.child(dialog, views[page])
            assert view in chain and view.tabChangesFocus() is True
            after = chain[(chain.index(view) + 1) % len(chain)]
            focus(view)
            key(Qt.Key.Key_Tab, lambda: dialog.focusWidget() is after)
            assert dialog.focusWidget() is after, (page, dialog.focusWidget())
    dialog.close()
