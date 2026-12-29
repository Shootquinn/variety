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

"""TM-10: the thumbnail model (upstream `variety/ThumbsWindow.py:181-269`,
`:306-369`; `variety/ThumbsManager.py:334-341`).

Interface this suite fixes: `variety.qt.thumbs.model`.
- `ThumbsModel(kind=None, horizontal=True, parent=None)`, a `QAbstractListModel` of one
  column. `kind` is `history`, `downloads`, `selector` or None.
- Roles: `Qt.ItemDataRole.DecorationRole` → a `QPixmap`, null until the row's delivery;
  `ThumbsModel.FileRole` → the file; `ThumbsModel.SizeRole` → the thumbnail's extent along
  the strip in logical pixels (the width on a horizontal strip, the height on a vertical
  one), 0 before the delivery and for a file that did not decode; `ThumbsModel.ActiveRole`
  → True on the marked row.
- `set_files(files)` → the new generation (an `int` greater than the one before); the model
  is reset. `files()` → the files in row order. `total()` → the sum of the sizes.
- `deliver(generation, file, image)`: `image` a `QImage` or None. The row of `file` gets
  `QPixmap.fromImage(image)` and its size, and `dataChanged` is emitted once for that row. A
  generation other than the current one, and a file with no row, change nothing and emit
  nothing. It raises `AssertionError` off the GUI thread (TL-01 [deliver_off_thread]).
- `add(file, at_front)`: one row, first or last, with no pixmap; `remove(file)`.
- `mark(file=None, position=None)`: kind `history` marks the row `position`; any other kind
  the row of `file`. The mark is kept when no row matches and applies after the next
  `set_files`. `active_row()` → the marked row or None. With a file mark the mark stays on
  its file when rows are added or removed.
"""

import pytest

from tests.qt import _thumbs

FILES = ["C:\\w\\a.jpg", "C:\\w\\b.jpg", "C:\\w\\c.jpg", "C:\\w\\d.jpg", "C:\\w\\e.jpg"]
NEW = "C:\\w\\new.jpg"


def _model(kind=None, horizontal=True):
    from variety.qt.thumbs.model import ThumbsModel

    return ThumbsModel(kind=kind, horizontal=horizontal)


def _image(width=240, height=120, i=0):
    from PySide6.QtGui import QColor, QImage

    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(*_thumbs.color(i)))
    return image


def _data(model, row, role):
    return model.data(model.index(row, 0), role)


def _spy(signal):
    seen = []
    signal.connect(lambda *args: seen.append(args))
    return seen


def _active(model):
    return [row for row in range(model.rowCount()) if _data(model, row, model.ActiveRole)]


@pytest.mark.parametrize("case", ["rows", "deliver", "stale", "add_front", "add_back", "remove",
                                  "mark_file", "mark_position", "missing_file"])
def test_tm10_model(case):
    """TM-10. [rows] five files → five rows of one column, each with its file, a
    null pixmap, size 0 and no mark; a child index has no rows; a second `set_files`
    gives a greater generation and one model reset. [deliver] one `dataChanged` for the
    row; the pixmap has the image's size and color; the size is the width on a horizontal
    strip and the height on a vertical one; `total()` is the sum. [stale] a delivery of
    the generation before, and one for a file with no row: no signal, no pixmap.
    [add_front] the new file is row 0, one `rowsInserted(0, 0)`, the file mark moves with
    its file. [add_back] the new file is the last row. [remove] the row is gone with one
    `rowsRemoved`, `total()` falls by its size, the mark stays on its file; an unknown
    file changes nothing. [mark_file] kind `downloads` marks the file's row whatever the
    position; None clears; a file with no row marks none and applies after the next
    `set_files`. [mark_position] kind `history` marks the row `position` whatever the
    file; a position past the rows marks none. [missing_file] a delivery of None keeps
    the row with size 0 and a null pixmap."""
    from PySide6.QtCore import Qt

    decoration = Qt.ItemDataRole.DecorationRole
    model = _model(kind="downloads")
    resets = _spy(model.modelReset)
    first = model.set_files(FILES)
    if case == "rows":
        assert model.rowCount() == 5 and model.columnCount() == 1
        assert model.rowCount(model.index(0, 0)) == 0
        assert model.files() == FILES
        for row, file in enumerate(FILES):
            assert _data(model, row, model.FileRole) == file
            assert _data(model, row, decoration).isNull()
            assert _data(model, row, model.SizeRole) == 0
            assert _data(model, row, model.ActiveRole) is False
        assert model.total() == 0 and model.active_row() is None
        second = model.set_files(FILES[:2])
        assert isinstance(first, int) and second > first
        assert model.rowCount() == 2 and len(resets) == 2
        return
    changed = _spy(model.dataChanged)
    if case == "deliver":
        model.deliver(first, FILES[2], _image(240, 120, 7))
        assert [(a[0].row(), a[1].row()) for a in changed] == [(2, 2)]
        pixmap = _data(model, 2, decoration)
        assert (pixmap.width(), pixmap.height()) == (240, 120)
        assert _thumbs.center(pixmap) == _thumbs.color(7)
        assert _data(model, 2, model.SizeRole) == 240
        model.deliver(first, FILES[0], _image(60, 120))
        assert model.total() == 300
        assert [_data(model, row, model.SizeRole) for row in range(5)] == [60, 0, 240, 0, 0]
        vertical = _model(horizontal=False)
        generation = vertical.set_files(FILES)
        vertical.deliver(generation, FILES[1], _image(223, 111))
        assert _data(vertical, 1, vertical.SizeRole) == 111 and vertical.total() == 111
    elif case == "stale":
        second = model.set_files(FILES)
        del changed[:]
        model.deliver(first, FILES[2], _image())
        model.deliver(second, NEW, _image())
        assert changed == []
        assert all(_data(model, row, decoration).isNull() for row in range(5))
        assert model.total() == 0
        model.deliver(second, FILES[2], _image())
        assert len(changed) == 1 and not _data(model, 2, decoration).isNull()
    elif case in ("add_front", "add_back"):
        front = case == "add_front"
        inserted = _spy(model.rowsInserted)
        model.deliver(first, FILES[1], _image(i=3))
        model.mark(file=FILES[1])
        assert model.active_row() == 1
        model.add(NEW, front)
        assert model.files() == ([NEW] + FILES if front else FILES + [NEW])
        assert [(a[1], a[2]) for a in inserted] == [(0, 0) if front else (5, 5)]
        assert model.active_row() == (2 if front else 1) and _active(model) == [
            2 if front else 1]
        row = 0 if front else 5
        assert _data(model, row, decoration).isNull() and _data(model, row, model.SizeRole) == 0
        assert _thumbs.center(_data(model, 2 if front else 1, decoration)) == _thumbs.color(3)
    elif case == "remove":
        removed = _spy(model.rowsRemoved)
        model.deliver(first, FILES[1], _image(240, 120))
        model.deliver(first, FILES[3], _image(100, 120))
        model.mark(file=FILES[3])
        model.remove(FILES[1])
        assert model.files() == [FILES[0]] + FILES[2:]
        assert [(a[1], a[2]) for a in removed] == [(1, 1)]
        assert model.total() == 100 and model.active_row() == 2
        model.remove(NEW)
        assert model.rowCount() == 4 and len(removed) == 1
    elif case == "mark_file":
        model.mark(file=FILES[3], position=1)
        assert model.active_row() == 3 and _active(model) == [3]
        assert any(a[0].row() <= 3 <= a[1].row() for a in changed), "no dataChanged for the mark"
        model.mark(file=FILES[0], position=4)
        assert _active(model) == [0]
        model.mark(file=None, position=None)
        assert model.active_row() is None and _active(model) == []
        model.mark(file=NEW, position=2)
        assert _active(model) == []
        model.set_files(FILES + [NEW])
        assert model.active_row() == 5
    elif case == "mark_position":
        history = _model(kind="history")
        history.mark(file=FILES[3], position=1)
        assert history.active_row() is None  # no rows yet; the mark is kept
        history.set_files(FILES)
        assert history.active_row() == 1 and _active(history) == [1]
        history.mark(file=FILES[0], position=4)
        assert _active(history) == [4]
        history.mark(file=FILES[0], position=9)
        assert history.active_row() is None and _active(history) == []
        history.mark(file=FILES[0], position=None)
        assert _active(history) == []
    else:
        model.deliver(first, FILES[2], None)
        assert model.rowCount() == 5 and model.files() == FILES
        assert _data(model, 2, decoration).isNull()
        assert _data(model, 2, model.SizeRole) == 0 and model.total() == 0
