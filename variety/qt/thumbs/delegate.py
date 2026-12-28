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

"""`ThumbsDelegate`: one thumbnail of the strip (upstream
`variety/ThumbsWindow.py:203-245`, `:345-360`).

A row is as long as its thumbnail (`ThumbsModel.SizeRole`, 0 before the delivery and for a
file that did not decode) and as wide as the strip. The delegate paints the pixmap and
nothing of the style: no selection, hover or focus mark.

The active row (`ThumbsModel.ActiveRole`) gets a bar along its top edge on a horizontal
strip and along its left edge on a vertical one, whatever the window's position (upstream
`valign` `START`, `halign` `START`, `:346-353`). The bar is `mark_thickness(breadth)` thick:
5 px at breadth 120, upstream's fixed 5. Its color is the palette's `Highlight`; upstream
paints a fixed orange (`:360`).
"""

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QStyledItemDelegate

from variety.qt.thumbs.model import ThumbsModel

MARK_DIVISOR = 24  # breadth 120 gives upstream's 5 px
MARK_MIN = 2


def mark_thickness(breadth):
    return max(MARK_MIN, int(round(breadth / MARK_DIVISOR)))


class ThumbsDelegate(QStyledItemDelegate):
    def __init__(self, across, thickness, horizontal, parent=None):
        super().__init__(parent)
        self.across = across
        self.thickness = thickness
        self.horizontal = horizontal

    def sizeHint(self, option, index):
        along = index.data(ThumbsModel.SizeRole) or 0
        return QSize(along, self.across) if self.horizontal else QSize(self.across, along)

    def paint(self, painter, option, index):
        rect = option.rect
        pixmap = index.data(Qt.ItemDataRole.DecorationRole)
        if pixmap is not None and not pixmap.isNull():
            painter.drawPixmap(rect.topLeft(), pixmap)
        if index.data(ThumbsModel.ActiveRole):
            bar = (QRect(rect.x(), rect.y(), rect.width(), self.thickness) if self.horizontal
                   else QRect(rect.x(), rect.y(), self.thickness, rect.height()))
            painter.fillRect(bar, option.palette.brush(QPalette.ColorRole.Highlight))
