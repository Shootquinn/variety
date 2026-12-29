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

"""`ThumbsWindow`: the thumbnail strip's top-level (upstream
`variety/ThumbsWindow.py`, `variety/ThumbsManager.py:308-322`, `:343-394`).

A frameless top-level that takes no focus (upstream `set_decorated(False)`,
`set_accept_focus(False)`, `ThumbsWindow.py:46-47`), with the title of its kind and the
Variety icon. It holds a `QListView` on a `ThumbsModel`, painted by `ThumbsDelegate`, and a
`Loader` on the scheduler and the pool it is given. `Shell` builds it (QB-02) and passes its
scheduler and its `QThreadPool`: `ThumbsWindow(scheduler, pool, kind, options,
folders=None, parent=None)`.

- `kind`: `history`, `downloads`, `selector` or None (the Preferences preview). `position`,
  `breadth`, `limit`: the `ui.conf` values in force when it was built. `folders`: the
  folders its files came from, or None. `pinned`: True for a kind; a left click on a row
  sets it (upstream `ThumbsManager.py:310`). An unpinned window is hidden when Preferences
  closes.
- The view flows along the strip without wrapping. The scroll bar along the strip shows
  when needed and the other never (upstream `:62-71`). No widget of the window takes focus.
- Place: the window's rectangle is `core.thumbs.strip_rect` of the primary screen's
  available geometry and the model's total, set at the start and after each change of the
  total (upstream `:277-302`). A strip longer than the screen is wider across by the
  extent of its scroll bar (`strip_rect(..., bar=)`), so the viewport's
  extent across stays `across` and no row is cut by the bar.
- `start(files)`: the rows are the first `limit` files; one decode job a row, at the
  strip's breadth × the device pixel ratio; the window shows when it has a row (upstream
  builds no window for an empty list, `ThumbsManager.py:361-362`). `all_files` keeps the
  list before the limit.
- `list(lister)`: `lister()` runs in a `ListJob`; its result reaches `start` on the GUI
  thread.
- `add(file)`: one row at the front with its decode job. `remove(file)`.
- A left click on a row pins the window and calls `on_click(row, file)`; `close()` calls
  `on_close()`. `Shell` sets both.
- `context_menu(file)`: the unshown `QMenu` that `menu_builder(file)` gives
  (`Shell` sets it to `variety.qt.thumbs.menu.build_menu`); a right click on a row pins
  the window, pauses the hover scroll until the menu closes and opens the menu at
  `core.thumbs.menu_origin` of the pointer (upstream `ThumbsManager.py:323-331`).
- Hover scroll (upstream `:76-105`, `:381-434`): the viewport has mouse tracking (Qt drops a
  move with no button otherwise). `Enter` arms one scheduler handle that runs every
  `HOVER_MS`; each run calls `core.thumbs.hover_step` with the pointer's coordinate along
  the strip and sets the scroll bar. The scroll position is kept as a float between runs.
  `Leave` cancels the handle. `pause_scrolling()` stops the steps until
  `resume_scrolling()` and the next move (an open context menu).
- `shutdown()`: stops the loader and cancels the hover handle. `Shell` calls it before it
  hides and deletes the window, so no delivery reaches a deleted model. A job still running
  then posts one `Loader._deliver` later, and that call returns at its stopped test
  (`variety/qt/thumbs/loader.py`). It waits for no job (`Loader.stop`).
"""

import functools

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QAbstractItemView, QFrame, QListView, QStyle, QWidget

from variety.core import thumbs as core_thumbs
from variety.qt.thumbs.delegate import ThumbsDelegate, mark_thickness
from variety.qt.thumbs.loader import Loader
from variety.qt.thumbs.model import ThumbsModel
from variety.Util import _
from variety_lib import varietyconfig

HOVER_MS = 5  # the period of the hover scroll (upstream `ThumbsWindow.py:414`)


def title_of(kind):
    """Upstream `ThumbsManager.py:379-386`."""
    if kind == "history":
        return _("Variety History")
    if kind == "downloads":
        return _("Variety Recent Downloads")
    return _("Variety Images")


def work_area():
    """`(x, y, width, height)` of the primary screen's available geometry."""
    area = QGuiApplication.primaryScreen().availableGeometry()
    return area.x(), area.y(), area.width(), area.height()


class ThumbsWindow(QWidget):
    def __init__(self, scheduler, pool, kind, options, folders=None, parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setObjectName("thumbs_window")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(title_of(kind))
        self.setWindowIcon(QIcon(varietyconfig.get_data_file("media", "variety.svg")))
        self.scheduler = scheduler
        self.kind = kind
        self.pinned = kind is not None
        self.position = options.position
        self.breadth = options.breadth
        self.limit = options.limit
        self.folders = folders
        self.all_files = []
        self.on_click = None
        self.on_close = None
        self.menu_builder = None
        self._menu = None
        self.horizontal = core_thumbs.is_horizontal(self.position)
        self.across = core_thumbs.strip_breadth(work_area(), self.position, self.breadth)
        self.model = ThumbsModel(kind, self.horizontal, self)
        self.loader = Loader(scheduler, pool)
        self.view = view = QListView(self)
        view.setObjectName("thumbs_view")
        view.setAccessibleName(self.windowTitle())
        view.setFrameShape(QFrame.Shape.NoFrame)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        view.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        view.setFlow(QListView.Flow.LeftToRight if self.horizontal
                     else QListView.Flow.TopToBottom)
        view.setWrapping(False)
        view.setMovement(QListView.Movement.Static)
        view.setAutoScroll(False)
        view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        as_needed, off = (Qt.ScrollBarPolicy.ScrollBarAsNeeded,
                          Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setHorizontalScrollBarPolicy(as_needed if self.horizontal else off)
        view.setVerticalScrollBarPolicy(off if self.horizontal else as_needed)
        view.setItemDelegate(ThumbsDelegate(self.across, mark_thickness(self.breadth),
                                            self.horizontal, view))
        view.setModel(self.model)
        view.clicked.connect(self._clicked)
        view.viewport().setMouseTracking(True)
        view.viewport().installEventFilter(self)
        for widget in [self] + self.findChildren(QWidget):
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._stopped = False
        self._hover = None  # the pending hover handle while the pointer is inside
        self._pointer = None  # the pointer in viewport coordinates, from the last move
        self._speed = 0
        self._value = None  # the scroll position as a float
        self._paused = False
        self._locked = False
        for signal in (self.model.dataChanged, self.model.rowsInserted, self.model.rowsRemoved,
                       self.model.modelReset):
            signal.connect(self._place)

    # ---- rows ---------------------------------------------------------------------------------

    def start(self, files):
        self.all_files = list(files)
        shown = core_thumbs.limited(self.all_files, self.limit)
        self.model.set_files(shown)
        self._load(shown)
        if shown:
            self.show()

    def list(self, lister):
        self.loader.list(lister, self.start)

    def add(self, file):
        self.all_files.insert(0, file)
        self.model.add(file, True)
        self._load([file])
        if self.model.rowCount():  # a window over no file is unshown
            self.show()

    def remove(self, file):
        self.all_files = [f for f in self.all_files if f != file]
        self.model.remove(file)

    def shutdown(self):
        self._stopped = True
        self.loader.stop()
        self._leave()

    def _load(self, files):
        self.loader.load(files, self.across, self.horizontal, self.devicePixelRatioF(),
                         functools.partial(self.model.deliver, self.model.generation()))

    # ---- place --------------------------------------------------------------------------------

    def _bar_extent(self):
        """The extent across the strip that the scroll bar along it takes from the view; 0
        under a style whose scroll bars lie over the content."""
        bar = (self.view.horizontalScrollBar() if self.horizontal
               else self.view.verticalScrollBar())
        if bar.style().styleHint(QStyle.StyleHint.SH_ScrollBar_Transient, None, bar):
            return 0
        hint = bar.sizeHint()
        return hint.height() if self.horizontal else hint.width()

    def _place(self, *_args):
        """The window's rectangle for the rows of this moment. A strip longer than the
        screen is wider across by its scroll bar, so the viewport keeps `across`."""
        total = max(self.model.total(), self.model.rowCount() and 1)
        rect = core_thumbs.strip_rect(work_area(), self.position, self.breadth, total,
                                      bar=self._bar_extent())
        if rect != (self.x(), self.y(), self.width(), self.height()):
            self.setGeometry(*rect)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.view.setGeometry(self.rect())

    # ---- click and close ----------------------------------------------------------------------

    def _clicked(self, index):
        """A left click on a row (upstream `on_click`, `ThumbsManager.py:308-322`)."""
        self.pinned = True
        self.pause_scrolling()
        if self.on_click is not None:
            self.on_click(index.row(), index.data(ThumbsModel.FileRole))
        self.resume_scrolling()

    def closeEvent(self, event):
        if self.on_close is not None:
            self.on_close()
        event.accept()

    # ---- context menu -------------------------------------------------------------------------

    def context_menu(self, file):
        """The unshown context menu of `file`, built now; the menu built before it is
        deleted."""
        if self._menu is not None:
            self._menu.deleteLater()
        self._menu = self.menu_builder(file)
        return self._menu

    def _popup(self, index, at):
        """A right click on a row (upstream `on_click`, `ThumbsManager.py:308-331`): the
        window is pinned, the hover scroll pauses until the menu closes, and the menu opens
        at `core.thumbs.menu_origin` of the pointer."""
        self.pinned = True
        self.pause_scrolling()
        menu = self.context_menu(index.data(ThumbsModel.FileRole))
        menu.aboutToHide.connect(self.resume_scrolling)
        x, y = core_thumbs.menu_origin(at.x(), at.y(), menu.sizeHint().height())
        menu.popup(QPoint(x, y))

    # ---- hover scroll -------------------------------------------------------------------------

    def pause_scrolling(self):
        self._speed = 0
        self._paused = True
        self._locked = True

    def resume_scrolling(self):
        self._locked = False

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.Enter:
            self._speed = 0
            if self._hover is None and not self._stopped:
                self._hover = self.scheduler.call_later(HOVER_MS, self._hover_step)
        elif kind == QEvent.Type.MouseMove:
            self._pointer = event.position()
            if not self._locked:
                self._paused = False
        elif kind == QEvent.Type.Leave:
            self._leave()
        elif kind == QEvent.Type.ContextMenu and self.menu_builder is not None:
            index = self.view.indexAt(event.pos())
            if index.isValid():
                self._popup(index, event.globalPos())
                return True
        return False

    def _leave(self):
        if self._hover is not None:
            self.scheduler.cancel(self._hover)
            self._hover = None
        self._pointer = None
        self._speed = 0
        self._value = None

    def _hover_step(self):
        self._hover = self.scheduler.call_later(HOVER_MS, self._hover_step)
        if self._pointer is None or self._paused:
            return
        viewport = self.view.viewport()
        if self.horizontal:
            bar, length = self.view.horizontalScrollBar(), viewport.width()
            current, other = self._pointer.x(), self._pointer.y()
        else:
            bar, length = self.view.verticalScrollBar(), viewport.height()
            current, other = self._pointer.y(), self._pointer.x()
        if other <= 0 or length <= 0:
            return
        value = self._value
        if value is None or int(round(value)) != bar.value():
            value = float(bar.value())  # the bar was moved by something else
        page = bar.pageStep()
        value, self._speed = core_thumbs.hover_step(
            value, bar.minimum(), bar.maximum() + page, page, length, current, self._speed)
        self._value = min(max(value, bar.minimum()), bar.maximum())
        bar.setValue(int(round(self._value)))
