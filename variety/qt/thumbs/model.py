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

"""`ThumbsModel`: the rows of the thumbnail strip (upstream
`variety/ThumbsWindow.py:181-269`, `:306-369`; `variety/ThumbsManager.py:334-341`).

One row a file. A row holds its file, a `QPixmap` (null until the row's delivery) and its
size: the thumbnail's extent along the strip in logical pixels, `floor(pixmap extent / device
pixel ratio)`, 0 before the delivery and for a file that did not decode (upstream
`:194-201`).

`set_files` starts a generation. `deliver(generation, file, image)` runs on the GUI thread
only: it raises `AssertionError` on any other thread, before it reads a row. A delivery of
another generation, or for a file with no row, changes nothing. `QPixmap.fromImage` is called
here and nowhere on a pool thread.

Mark: kind `history` marks the row at the position, any other kind the row of the file
(upstream `ThumbsManager.py:334-341`). The mark is kept while no row matches.
"""

import math
import os
import threading

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt
from PySide6.QtGui import QPixmap


class _Row:
    __slots__ = ("file", "pixmap", "size")

    def __init__(self, file):
        self.file = file
        self.pixmap = QPixmap()
        self.size = 0


class ThumbsModel(QAbstractListModel):
    FileRole = Qt.ItemDataRole.UserRole + 1
    SizeRole = Qt.ItemDataRole.UserRole + 2
    ActiveRole = Qt.ItemDataRole.UserRole + 3

    def __init__(self, kind=None, horizontal=True, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.horizontal = horizontal
        self._owner = threading.get_ident()
        self._rows = []
        self._generation = 0
        self._mark_file = None
        self._mark_position = None

    # ---- QAbstractListModel -------------------------------------------------------------------

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 1

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == Qt.ItemDataRole.DecorationRole:
            return row.pixmap
        if role == self.FileRole:
            return row.file
        if role == self.SizeRole:
            return row.size
        if role == self.ActiveRole:
            return index.row() == self.active_row()
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return os.path.basename(row.file)
        return None

    # ---- rows ---------------------------------------------------------------------------------

    def set_files(self, files):
        """Replace the rows; returns the new generation."""
        self.beginResetModel()
        self._rows = [_Row(file) for file in files]
        self._generation += 1
        self.endResetModel()
        return self._generation

    def generation(self):
        return self._generation

    def files(self):
        return [row.file for row in self._rows]

    def total(self):
        return sum(row.size for row in self._rows)

    def deliver(self, generation, file, image):
        """GUI thread. `image`: a `QImage` or None (the file did not decode)."""
        if threading.get_ident() != self._owner:
            raise AssertionError("ThumbsModel.deliver called off the GUI thread")
        if generation != self._generation or image is None:
            return
        pixmap = QPixmap.fromImage(image)
        extent = pixmap.width() if self.horizontal else pixmap.height()
        # `floor`: the row's device extent is at most the pixmap's, so no device pixel of
        # the row is left to the view's `Base` (571 px at 1.5 rounded to
        # 381, a row of 571.5 device pixels)
        size = int(math.floor(extent / pixmap.devicePixelRatio()))
        for number, row in enumerate(self._rows):
            if row.file == file:
                row.pixmap, row.size = pixmap, size
                index = self.index(number, 0)
                self.dataChanged.emit(index, index,
                                      [Qt.ItemDataRole.DecorationRole, self.SizeRole])

    def add(self, file, at_front):
        """One row with no pixmap, first or last."""
        number = 0 if at_front else len(self._rows)
        self.beginInsertRows(QModelIndex(), number, number)
        self._rows.insert(number, _Row(file))
        self.endInsertRows()

    def remove(self, file):
        for number in reversed(range(len(self._rows))):
            if self._rows[number].file == file:
                self.beginRemoveRows(QModelIndex(), number, number)
                del self._rows[number]
                self.endRemoveRows()

    # ---- the mark -----------------------------------------------------------------------------

    def mark(self, file=None, position=None):
        before = self.active_row()
        self._mark_file, self._mark_position = file, position
        after = self.active_row()
        if before != after:
            for number in (before, after):
                if number is not None:
                    index = self.index(number, 0)
                    self.dataChanged.emit(index, index, [self.ActiveRole])

    def active_row(self):
        """The marked row, or None."""
        if self.kind == "history":
            position = self._mark_position
            if position is not None and 0 <= position < len(self._rows):
                return position
            return None
        if self._mark_file is None:
            return None
        for number, row in enumerate(self._rows):
            if row.file == self._mark_file:
                return number
        return None
