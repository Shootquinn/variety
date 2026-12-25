"""`ThumbsWindow`: the thumbnail strip's top-level (TP-8.3 `[8.3a3]`; upstream
`variety/ThumbsWindow.py`, `variety/ThumbsManager.py:343-394`).

At `[8.3a3]` the window holds a `QListView` on a `ThumbsModel` and a `Loader` on the
scheduler it is given, and nothing else. `Shell` builds it (QB-02) and passes its scheduler.

- `kind`: `history`, `downloads`, `selector` or None. `position`, `breadth`, `limit`: the
  `ui.conf` values in force when it was built. `folders`: the folders its files came from,
  or None.
- `start(files)`: the rows are the first `limit` files; one decode job a row; the window
  shows when it has a row (upstream builds no window for an empty list,
  `ThumbsManager.py:361-362`). `all_files` keeps the list before the limit.
- `list(lister)`: `lister()` runs in a `ListJob`; its result reaches `start` on the GUI
  thread.
- `add(file)`: one row at the front with its decode job. `remove(file)`.
- `shutdown()`: stops the loader. `Shell` calls it before it hides and deletes the window,
  so no delivery reaches a deleted model.
"""

import functools

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QAbstractItemView, QListView, QVBoxLayout, QWidget

from variety.core import thumbs as core_thumbs
from variety.qt.thumbs.loader import Loader
from variety.qt.thumbs.model import ThumbsModel


class ThumbsWindow(QWidget):
    def __init__(self, scheduler, kind, options, folders=None, parent=None):
        super().__init__(parent)
        self.setObjectName("thumbs_window")
        self.kind = kind
        self.position = options.position
        self.breadth = options.breadth
        self.limit = options.limit
        self.folders = folders
        self.all_files = []
        self.horizontal = core_thumbs.is_horizontal(self.position)
        self.model = ThumbsModel(kind, self.horizontal, self)
        self.loader = Loader(scheduler)
        self.view = QListView(self)
        self.view.setObjectName("thumbs_view")
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setModel(self.model)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)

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

    def remove(self, file):
        self.all_files = [f for f in self.all_files if f != file]
        self.model.remove(file)

    def shutdown(self):
        self.loader.stop()

    def _load(self, files):
        area = QGuiApplication.primaryScreen().availableGeometry()
        across = core_thumbs.strip_breadth((area.x(), area.y(), area.width(), area.height()),
                                           self.position, self.breadth)
        self.loader.load(files, across, self.horizontal, self.devicePixelRatioF(),
                         functools.partial(self.model.deliver, self.model.generation()))
