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

"""TW-01, TU-01, AX-01, KB-01: the thumbnail window (upstream `variety/ThumbsWindow.py:38-116`,
`:146-163`, `:277-302`, `:345-360`, `:381-434`; `variety/ThumbsManager.py:284-322`,
`:343-351`, `:366-392`, `:442-462`; `variety/PreferencesVarietyDialog.py:818-887`, `:1205`).

Interface this suite fixes, added to the one of
`tests/qt/test_thumbs_port.py`:
- `ThumbsWindow` is a frameless top-level with `Qt.WindowDoesNotAcceptFocus`, the title of
  its kind and the application icon; focus policy `NoFocus` on the window, the view and
  every child. `ThumbsWindow.view` flows along the strip without wrapping; the scroll bar
  along the strip has the policy `ScrollBarAsNeeded`, the other `ScrollBarAlwaysOff`.
- Its rectangle is `core.thumbs.strip_rect(<available geometry of the primary screen>,
  position, breadth, model.total(), bar=<the scroll bar's extent>)` after each delivery
  (a strip longer than the screen is wider across by its scroll bar).
  A pixmap is `ceil(breadth × the window's device pixel ratio)` across the strip.
- A left click on a row calls `facade.move_to_history_position(row)` for kind `history`,
  else `facade.set_wallpaper(file)`. `close()` hides with force.
- The delegate paints a band of the palette's `Highlight`, `max(2, round(breadth / 24))`
  thick and as long as the row, on the active row and on no other.
- Hover: `QEvent.Enter`, `MouseMove` and `Leave` reach the view's viewport. While the pointer
  is inside, one scheduler handle is pending and each `window.HOVER_MS` (5) it calls
  `core.thumbs.hover_step` with the pointer's coordinate along the strip and moves the
  scroll bar; the position is kept as a float between steps. `pause_scrolling()` stops the
  steps until `resume_scrolling()` and the next move. `Leave` cancels the handle.
- Preview: a selection change in the sources table posts, 300 ms later, a show of the
  selected rows' images as kind None; closing Preferences hides that window.
  `Shell.show_preferences(file=None)`: the file's source is focused and the file comes first
  in the preview.
"""

import os

import pytest

from tests.qt import _thumbs

SOURCES = "[sources]\nsrc1 = True|album (by filename)|%s\nsrc2 = True|album (by date)|%s\n" \
          "src3 = False|folder|%s\n"
STEPS = 80  # hover steps a part of TW-01 [hover] runs


@pytest.fixture
def build(tmp_path):
    """`build(count=4, size=(32, 32), ui=None, manual=False, prefs=False, conf="")` → the
    builder's rig, `engine.used` = `rig.files`; `ui` = (position, size, limit) written to
    `ui.conf` first; `manual` gives a `ManualScheduler`. Each rig is closed at the end."""
    rigs = []

    def make(count=4, size=(32, 32), ui=None, manual=False, prefs=False, conf=""):
        from tests.qt import _builder
        from variety.core.scheduler import ManualScheduler

        profile = tmp_path / "profile"
        if ui is not None:
            _thumbs.write_ui_conf(profile, *ui)
        scheduler = ManualScheduler() if manual else None
        rig = (_builder.build_prefs(profile, conf=conf, scheduler=scheduler) if prefs
               else _builder.build(profile, scheduler=scheduler))
        rigs.append(rig)
        rig.files = _thumbs.images(tmp_path / "walls", count, size)
        _thumbs.equip(rig.engine, profile, used=rig.files)
        return rig

    yield make
    for rig in rigs:
        rig.close()


def _show(rig, kind="history", count=None):
    """Toggle `kind` on and wait for its rows and their deliveries; returns the window."""
    count = len(rig.files) if count is None else count
    rig.shell.thumbs_toggle(kind)

    def ready():
        win = _thumbs.window(rig.shell)
        return win is not None and win.kind == kind and win.model.rowCount() == count

    assert _thumbs.pump(rig.scheduler, ready), (kind, count)
    win = _thumbs.window(rig.shell)
    _thumbs.wait_loaded(rig.scheduler, win)
    return win


def _area():
    from PySide6.QtGui import QGuiApplication

    g = QGuiApplication.primaryScreen().availableGeometry()
    return g.x(), g.y(), g.width(), g.height()


def _rect(win):
    g = win.geometry()
    return g.x(), g.y(), g.width(), g.height()


def _bar(win):
    """The extent across the strip of the scroll bar along it (its size hint)."""
    horizontal = win.position in ("bottom", "top")
    hint = (win.view.horizontalScrollBar() if horizontal
            else win.view.verticalScrollBar()).sizeHint()
    return hint.height() if horizontal else hint.width()


def _placed(rig, win, position, size):
    """A strip longer than the screen is wider across by its scroll bar
    (`strip_rect(..., bar=)`); a shorter one takes nothing from `bar`."""
    from variety.core import thumbs

    def placed():
        return _rect(win) == tuple(thumbs.strip_rect(_area(), position, size,
                                                     win.model.total(), bar=_bar(win)))

    assert _thumbs.pump(rig.scheduler, placed), (
        position, _rect(win), win.model.total(), _area(), _bar(win))


def _row_rect(win, row):
    """The row's rectangle in window coordinates."""
    r = win.view.visualRect(win.model.index(row, 0))
    top_left = win.view.viewport().mapTo(win, r.topLeft())
    return top_left.x(), top_left.y(), r.width(), r.height()


def _count(image, rect, color, ratio=1.0):
    x0, y0, w, h = (round(v * ratio) for v in rect)
    return sum(image.pixelColor(x, y) == color
               for x in range(x0, min(x0 + w, image.width()))
               for y in range(y0, min(y0 + h, image.height())))


def _click(win, row):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    rect = win.view.visualRect(win.model.index(row, 0))
    assert rect.isValid() and win.view.viewport().rect().contains(rect.center()), rect
    QTest.mouseClick(win.view.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())


_pointer = _thumbs.pointer


def _steps(rig, count=STEPS):
    from variety.qt.thumbs import window as window_module

    for _ in range(count):
        rig.scheduler.advance(window_module.HOVER_MS)


def _source_rows(rig, *locations):
    """The rows of the sources table whose location is one of `locations`, in that order."""
    rows = [tuple(row) for row in rig.prefs.sources.model.rows]
    return [next(i for i, row in enumerate(rows) if row[2] == str(loc)) for loc in locations]


def _select(rig, *locations):
    rig.prefs.sources.view.clearSelection()
    for row in _source_rows(rig, *locations):
        rig.prefs.sources.select(row)


def _preview(rig, count, advance=300):
    """Advance the 300 ms of the preview and wait for a window of kind None with `count`
    rows; returns its files."""
    rig.scheduler.advance(advance)

    def ready():
        win = _thumbs.window(rig.shell)
        return win is not None and win.kind is None and win.model.rowCount() == count

    assert _thumbs.pump(rig.scheduler, ready), getattr(_thumbs.window(rig.shell), "kind", "-")
    return _thumbs.window(rig.shell).model.files()


@pytest.mark.parametrize("case", ["flags", "place", "breadth", "orientation", "click_history",
                                  "click_other", "close", "mark_paint", "hover", "preview",
                                  "preview_order", "limit_apply", "seam"])
def test_tw01_window(case, build, tmp_path):
    """TW-01. [flags] the window of each kind is a top-level with
    `FramelessWindowHint` and `WindowDoesNotAcceptFocus`, its kind's title and a non-null
    icon. [place] at each of the four positions the rectangle equals `strip_rect` of the
    primary screen's available geometry after the deliveries (condition wait); four
    32 x 32 files at size 120 total 480. [breadth] sizes 60 and 300: the rectangle, and
    each pixmap `size` × the device pixel ratio high. [orientation] flow, no wrapping,
    scroll bar policies, for `bottom` and `left`. [click_history] a left click on row 2
    → `move_to_history_position(2)` and no `set_wallpaper`. [click_other] kind
    `downloads`: a click on row 1 → `set_wallpaper(<file 1>)`. [close] `close()` hides
    with force: no window, `thumbs_showing` False, a second `update_indicator`.
    [mark_paint] the mark on row 1: a grab holds a `Highlight` band of 5 × the row's
    length in that row and no `Highlight` pixel in another row; the band is on the row's
    top edge at `bottom` and on its left edge at `left`, and no other edge and no inner
    part of the row holds the color. [hover] 40 files (9,600
    px): one handle pending after `Enter`; the pointer at 10 % of the strip lowers the
    scroll value over 80 steps, at 90 % raises it; paused, 80 steps move nothing; resumed
    and moved, they do; `Leave` leaves the handles of before `Enter`. [preview] two
    selected rows: no window at 299 ms, at 300 ms a window of kind None with their
    images; closing Preferences hides it; a left click on a row of the preview pins it,
    and closing Preferences then leaves it; with History showing a
    selection replaces the History window with the preview; a History window with no
    selection change stays at Preferences close. [preview_order] one album-by-filename row: by
    name; one album-by-date row: by modification time; `show_preferences(file=)`: that
    file first.
    [limit_apply] limit 10 on 40 files → the first 10.
    [place] also on 40 files at each position: the scroll bar along the strip
    is visible, the viewport's extent across equals `win.across`, each row lies inside it
    and the rectangle equals `strip_rect(..., bar=<the bar's extent>)`. [seam] an image
    856 × 571 at ratio 1.5 on a vertical model gives the size 380 (`floor`), and
    `Loader.load` at breadth 571 and ratio 1.5 starts its job at 857 pixels (`ceil`)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QListView

    if case in ("preview", "preview_order", "flags"):
        by_name = tmp_path / "by_name"
        by_date = tmp_path / "by_date"
        names = _thumbs.images(by_name, 3, prefix="n")
        dates = _thumbs.images(by_date, 3, prefix="d")
        for i, file in enumerate(dates):  # the name order reversed
            os.utime(file, (1_700_000_300 - 60 * i, 1_700_000_300 - 60 * i))
        off = tmp_path / "off"
        _thumbs.images(off, 2, prefix="o")
        rig = build(prefs=True, manual=case != "flags", conf=SOURCES % (by_name, by_date, off))
        if case == "flags":
            _thumbs.images(rig.engine.real_download_folder, 2, prefix="dl")
            for kind, count in (("history", 4), ("downloads", 2), ("selector", 6)):
                win = _show(rig, kind, count)
                flags = win.windowFlags()
                assert win.isWindow() and win.parent() is None
                assert flags & Qt.WindowType.FramelessWindowHint
                assert flags & Qt.WindowType.WindowDoesNotAcceptFocus
                assert win.windowTitle() == _thumbs.TITLES[kind]
                assert not win.windowIcon().isNull()
            return
        if case == "preview":
            _select(rig, by_name, by_date)
            rig.scheduler.advance(299)
            rig.scheduler.run_pending()
            assert _thumbs.window(rig.shell) is None
            assert sorted(_preview(rig, 6, advance=1)) == sorted(names + dates)
            assert not any(rig.shell.thumbs_showing(kind) for kind in _thumbs.KINDS)
            rig.prefs.reject()
            assert _thumbs.pump(rig.scheduler, lambda: _thumbs.window(rig.shell) is None)
            # upstream `ThumbsManager.py:310`: a left click on a row of the
            # unpinned preview pins it, and Preferences close then leaves the window.
            # Known-bad `preview_click_no_pin`: the click handler does not pin.
            _select(rig, by_name)
            assert sorted(_preview(rig, 3)) == sorted(names)
            pinned = _thumbs.window(rig.shell)
            _thumbs.wait_loaded(rig.scheduler, pinned)
            _click(pinned, 1)
            rig.prefs.reject()
            _thumbs.settle(rig.scheduler)
            assert _thumbs.window(rig.shell) is pinned and pinned.isVisible()
            pinned.close()
            assert _thumbs.pump(rig.scheduler, lambda: _thumbs.window(rig.shell) is None)
            # upstream `PreferencesVarietyDialog.py:846`: the show
            # starts with a forced hide, so a selection replaces the pinned History window
            # with the unpinned preview.
            history = _show(rig, "history")
            _select(rig, by_name)
            assert sorted(_preview(rig, 3)) == sorted(names)
            assert _thumbs.window(rig.shell) is not history
            assert not rig.shell.thumbs_showing("history")
            rig.prefs.reject()
            assert _thumbs.pump(rig.scheduler, lambda: _thumbs.window(rig.shell) is None)
            history = _show(rig, "history")
            rig.prefs.reject()
            _thumbs.settle(rig.scheduler)
            assert _thumbs.window(rig.shell) is history  # a pinned kind stays (`:1205`)
            return
        _select(rig, by_name)
        assert _preview(rig, 3) == sorted(names)
        _select(rig, by_date)
        assert _preview(rig, 3) == list(reversed(dates))
        target = names[2]
        rig.engine.sources[target] = [True, "album (by filename)", str(by_name)]
        rig.shell.show_preferences(file=target)
        assert _preview(rig, 3) == [target] + sorted(names)[:2]
        assert _thumbs.calls(rig.engine, "get_source")[-1] == ((target,), {})
        return

    if case == "place":
        for position in ("bottom", "top", "left", "right"):
            rig = build(ui=(position, 120, 200))
            win = _show(rig)
            assert win.position == position
            _placed(rig, win, position, 120)
            if position == "bottom":
                assert win.model.total() == 480
            rig.close()
        # on a strip longer than the screen
        # the scroll bar along the strip shows, the window is wider across the strip by the
        # bar's extent and the rows keep the full breadth. Known-bad `bar_inside`: `_place`
        # passes no `bar`.
        from variety.core import thumbs

        for position in ("bottom", "top", "left", "right"):
            rig = build(count=40, ui=(position, 120, 200))
            win = _show(rig)
            horizontal = position in ("bottom", "top")
            view, viewport = win.view, win.view.viewport()
            bar = view.horizontalScrollBar() if horizontal else view.verticalScrollBar()

            def state():
                return (bar.isVisibleTo(win),
                        viewport.height() if horizontal else viewport.width(),
                        bar.height() if horizontal else bar.width(), _rect(win))

            def fits():
                shown, across, extent, rect = state()
                return (shown and extent > 0 and across == win.across
                        and rect == tuple(thumbs.strip_rect(_area(), position, 120,
                                                            win.model.total(), bar=extent)))

            assert _thumbs.pump(rig.scheduler, fits), (position, state(), win.across,
                                                       win.model.total(), _area())
            area = _area()
            assert win.model.total() > (area[2] if horizontal else area[3]), position
            for row in range(win.model.rowCount()):
                r = view.visualRect(win.model.index(row, 0))
                low, high = (r.y(), r.y() + r.height()) if horizontal else (
                    r.x(), r.x() + r.width())
                assert 0 <= low and high <= win.across, (position, row, low, high)
            rig.close()
        return
    if case == "seam":
        # a row of 381 logical pixels at
        # ratio 1.5 is 571.5 device pixels over a pixmap of 571. Known-bad `size_rounded`:
        # the row extent rounded.
        from PySide6.QtGui import QImage

        from variety.qt.thumbs.loader import Loader
        from variety.qt.thumbs.model import ThumbsModel

        rig = build()
        model = ThumbsModel(None, False)
        model.set_files(["seam.png"])
        image = QImage(856, 571, QImage.Format.Format_RGB32)
        image.fill(0)
        image.setDevicePixelRatio(1.5)
        model.deliver(model.generation(), "seam.png", image)
        size = model.data(model.index(0, 0), ThumbsModel.SizeRole)
        assert size == 380 and size * 1.5 <= 571, size
        across = ThumbsModel(None, True)  # a horizontal strip reads the width
        across.set_files(["seam.png"])
        across.deliver(across.generation(), "seam.png", image)
        assert across.data(across.index(0, 0), ThumbsModel.SizeRole) == 570

        class Pool:
            jobs = []

            def start(self, job):
                self.jobs.append(job)

        loader = Loader(rig.scheduler, Pool())
        loader.load(["seam.png"], 571, False, 1.5, lambda file, image: None)
        loader.load(["seam.png"], 120, True, 1.0, lambda file, image: None)
        assert [job.breadth for job in Pool.jobs] == [857, 120]
        loader.stop()
        return
    if case == "breadth":
        for size in (60, 300):
            rig = build(ui=("bottom", size, 200))
            win = _show(rig)
            _placed(rig, win, "bottom", size)
            # four rows of `size` px: 240 fit the 800 px screen, 1,200 scroll, and the
            # window is then higher by the bar while the viewport keeps the breadth
            scrolls = win.model.total() > _area()[2]
            assert scrolls is (size == 300), (size, win.model.total())
            assert win.breadth == size
            assert win.geometry().height() == size + (_bar(win) if scrolls else 0)
            assert _thumbs.pump(rig.scheduler,
                                lambda: win.view.viewport().height() == size), size
            heights = {win.model.data(win.model.index(row, 0),
                                      Qt.ItemDataRole.DecorationRole).height()
                       for row in range(4)}
            assert heights == {round(size * win.devicePixelRatioF())}, heights
            rig.close()
        return
    if case == "orientation":
        as_needed, off = (Qt.ScrollBarPolicy.ScrollBarAsNeeded,
                          Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        want = {"bottom": (QListView.Flow.LeftToRight, as_needed, off),
                "left": (QListView.Flow.TopToBottom, off, as_needed)}
        for position, (flow, horizontal, vertical) in want.items():
            rig = build(ui=(position, 120, 200))
            view = _show(rig).view
            assert isinstance(view, QListView) and view.flow() == flow, position
            assert view.isWrapping() is False
            assert (view.horizontalScrollBarPolicy(), view.verticalScrollBarPolicy()) == (
                horizontal, vertical), position
            rig.close()
        return
    if case == "limit_apply":
        rig = build(count=40, ui=("bottom", 120, 10))
        assert _show(rig, count=10).model.files() == rig.files[:10]
        return
    if case == "hover":
        rig = build(count=40, size=(64, 32), manual=True)
        win = _show(rig)
        bar = win.view.horizontalScrollBar()
        assert _thumbs.pump(rig.scheduler, lambda: bar.maximum() > 4000), bar.maximum()
        bar.setValue(2000)
        before = _thumbs.pending(rig.scheduler)
        _pointer(win, "enter", 0.1)
        _pointer(win, "move", 0.1)
        assert len(_thumbs.pending(rig.scheduler)) == len(before) + 1
        _steps(rig)
        low = bar.value()
        assert low < 2000, low
        assert len(_thumbs.pending(rig.scheduler)) == len(before) + 1
        _pointer(win, "move", 0.9)
        _steps(rig)
        high = bar.value()
        assert high > low, (low, high)
        win.pause_scrolling()
        _steps(rig)
        assert bar.value() == high
        win.resume_scrolling()
        _pointer(win, "move", 0.9)
        _steps(rig)
        assert bar.value() > high
        _pointer(win, "leave")
        assert _thumbs.pending(rig.scheduler) == before
        at_leave = bar.value()
        _steps(rig)
        assert bar.value() == at_leave
        return

    rig = build()
    if case == "click_other":
        newest_first = list(reversed(_thumbs.images(rig.engine.real_download_folder, 3,
                                                    prefix="dl")))
        for i, file in enumerate(reversed(newest_first)):
            os.utime(file, (1_700_000_000 + 60 * i, 1_700_000_000 + 60 * i))
        win = _show(rig, "downloads", 3)
        _click(win, 1)
        assert _thumbs.calls(rig.engine, "set_wallpaper") == [((newest_first[1],), {})]
        assert _thumbs.calls(rig.engine, "move_to_history_position") == []
        return
    win = _show(rig)
    if case == "click_history":
        _click(win, 2)
        assert _thumbs.calls(rig.engine, "move_to_history_position") == [((2,), {})]
        assert _thumbs.calls(rig.engine, "set_wallpaper") == []
    elif case == "close":
        win.close()
        assert _thumbs.pump(rig.scheduler, lambda: _thumbs.window(rig.shell) is None)
        assert rig.shell.thumbs_showing("history") is False
        assert len(_thumbs.calls(rig.engine, "update_indicator")) == 2
    else:
        assert case == "mark_paint"
        rig.port.thumbs_mark_active(rig.files[1], 1)
        assert win.model.active_row() == 1
        highlight = win.palette().color(QPalette.ColorRole.Highlight)
        ratio = win.devicePixelRatioF()
        image = win.grab().toImage()
        rows = [_row_rect(win, row) for row in range(4)]
        band = max(2, round(120 / 24)) * rows[1][2] * ratio * ratio
        counts = [_count(image, rect, highlight, ratio) for rect in rows]
        assert counts[0] == counts[2] == counts[3] == 0, counts
        assert 0.9 * band <= counts[1] <= 1.1 * band, (counts, band)
        # upstream `ThumbsWindow.py:346-353`: the bar is on the row's top
        # edge on a horizontal strip and on its left edge on a vertical one; no other
        # edge of the row holds the color. Known-bad `mark_outer_edge`: the bar on the
        # bottom edge of a `bottom` strip.
        for position, edge in (("bottom", "top"), ("left", "left")):
            if position != win.position:
                _thumbs.write_ui_conf(rig.profile, position, 120, 200)
                rig.port.thumbs_repaint()
                assert _thumbs.pump(rig.scheduler, lambda: (
                    _thumbs.window(rig.shell) is not None
                    and _thumbs.window(rig.shell).position == position
                    and _thumbs.window(rig.shell).model.rowCount() == 4))
                win = _thumbs.window(rig.shell)
                _thumbs.wait_loaded(rig.scheduler, win)
                rig.port.thumbs_mark_active(rig.files[1], 1)
                image = win.grab().toImage()
            x, y, w, h = _row_rect(win, 1)
            thick = max(2, round(120 / 24))
            strips = {"top": (x, y, w, thick), "bottom": (x, y + h - thick, w, thick),
                      "left": (x, y, thick, h), "right": (x + w - thick, y, thick, h)}
            inner = (x + thick, y + thick, w - 2 * thick, h - 2 * thick)
            held = {name: _count(image, rect, highlight, ratio) for name, rect in strips.items()}
            total = _count(image, (x, y, w, h), highlight, ratio)
            assert _count(image, inner, highlight, ratio) == 0, (position, held)
            assert held[edge] == total > 0, (position, edge, held, total)
            other = {"top": "bottom", "left": "right"}[edge]
            assert held[other] == 0, (position, held)


def test_tu01_ui_conf_at_start(build):
    """TU-01 [startup_read]: `ui.conf` with top, 180, 50 before the first show: the
    window is at the top edge of the available geometry, 180 high and its scroll bar's
    extent more (50 files scroll), and holds the first 50 of 80 files."""
    rig = build(count=80, ui=("top", 180, 50))
    win = _show(rig, count=50)
    assert (win.position, win.breadth) == ("top", 180)
    assert win.model.files() == rig.files[:50]
    _placed(rig, win, "top", 180)
    assert _bar(win) > 0
    assert (win.geometry().y(), win.geometry().height()) == (_area()[1], 180 + _bar(win))
    assert _thumbs.pump(rig.scheduler, lambda: win.view.viewport().height() == 180)


def test_ax01_thumbnail_window(build):
    """AX-01: the list view's accessible name is the window title and
    its role is neither `NoRole` nor `Client`; each row gives its file's base name, as
    `AccessibleTextRole` and as the name of a child of the view's interface, in row
    order."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAccessible

    rig = build()
    win = _show(rig)
    names = [os.path.basename(file) for file in rig.files]
    interface = QAccessible.queryAccessibleInterface(win.view)
    assert interface is not None and interface.isValid()
    assert interface.text(QAccessible.Text.Name) == win.windowTitle() == "Variety History"
    assert interface.role() not in (QAccessible.Role.NoRole, QAccessible.Role.Client)
    assert [win.model.data(win.model.index(row, 0), Qt.ItemDataRole.AccessibleTextRole)
            for row in range(4)] == names
    children = [interface.child(i) for i in range(interface.childCount())]
    got = [c.text(QAccessible.Text.Name) for c in children
           if c is not None and c.text(QAccessible.Text.Name) in names]
    assert got == names, got


def test_kb01_thumbnail_window_takes_no_focus(build):
    """KB-01 [no_focus] (upstream `set_accept_focus(False)`,
    `variety/ThumbsWindow.py:47`): the window, its view and every child widget have the
    focus policy `NoFocus`, so the Tab set is empty; no widget of the window has the focus
    after the show. The keyboard route to each kind is its tray entry."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QWidget

    rig = build()
    win = _show(rig)
    assert win.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    takers = [w.objectName() or type(w).__name__ for w in [win] + win.findChildren(QWidget)
              if w.focusPolicy() != Qt.FocusPolicy.NoFocus]
    assert takers == [], takers
    focus = QApplication.focusWidget()
    assert focus is None or not win.isAncestorOf(focus)
