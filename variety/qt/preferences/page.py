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

"""A page of the Preferences notebook.

`Page(dialog, page_id)` is the `ScrollBody` of one notebook page, named by its page id. Its
`body` holds one column of rows, `rows`. A page module (`wallpaper.py`) builds its page with:
- `heading(text, name, layout=None)`: a bold `QLabel`;
- `indent()`: the width of a check box indicator and its label spacing (the Glade pages
  indent the rows under a heading by it);
- `indented()`: a `QVBoxLayout` in the column, indented by `indent()`;
- `grid()`: a `QGridLayout` in the column, for rows that share their columns. The grid has no
  indent of its own: a heading in it spans its columns and the first widget of a row under
  the heading is added through a `Cell` with `indent`;
- `label(text, name, layout=None, *, wrap=False, italic=False)`: a `QLabel`; a text that
  holds a link gives a `LinkLabel` whose `linkActivated` goes out through the dialog's
  `link_activated`;
- `link(uri, name, text=None, layout=None)` (GtkLinkButton): a
  `LinkLabel` of one link to `uri`, routed as the links of `label`. It shows `text` with
  the URI as its tool tip, or the URI itself with no `text`;
- `add(widget, name, layout=None)`: names the widget, adds it to `layout` and returns it;
- `slider_row(grid, at, name, labels, *, maximum=100, single=1, page=10, scale=1, indent=0)`
  row `at` of `grid` in the columns `TITLE, LOW, TRACK, VALUE, HIGH`.
  `labels` is (title id, text, low id, text, high id, text); a row with no title id has no
  title label and its low label takes the indent and the buddy. It builds the `QSlider`
  `name` (0 to `maximum`) and the `ValueLabel` `<name>_value`, which shows the option
  value: the position with `scale` 1, `position / scale` with two decimals otherwise
  Returns the slider;
- `end()`: the stretch under the last row.
`layout=None` is the column. A widget of a page has `body` as its parent.

`Cell(grid, row, column, span=1, indent=0, alignment=None)` is one cell of a `QGridLayout`
as the `layout` of `add`, `label` and `heading`: the widget takes `span` columns; with
`indent` it stands that far right of the cell's left edge; with `alignment` it keeps its
size hint in that direction. The columns of a grid follow the size hints of their widgets,
so they hold after a change of the text size.
"""

import html

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QSlider, QStyle, QVBoxLayout

from variety.qt.dialogs._parts import LinkLabel, ScrollBody, bold, has_link
from variety.Util import _

TITLE, LOW, TRACK, VALUE, HIGH = range(5)  # the columns of a slider row
NO_MINIMUM = 0  # `QWidget.minimumWidth()` of a widget with no minimum set


def value_text(position, scale):
    """The option value a slider at `position` stands for, as the value label shows it."""
    return str(position) if scale == 1 else "%.2f" % (position / scale)


class ValueLabel(QLabel):
    """The value label of a slider row. Its minimum width is the width of its own size hint
    for the widest text of `texts`, taken at the build and at each `FontChange`, so the
    value column and the track beside it keep their width whatever value shows."""

    def __init__(self, text, texts, parent=None):
        super().__init__(text, parent)
        self.texts = tuple(texts)
        self.fit()

    def fit(self):
        metrics = self.fontMetrics()
        widest = max(self.texts, key=metrics.horizontalAdvance)
        shown = self.text()
        # `QLabel.sizeHint` grows to the minimum size in force; without this the width
        # would never go down after the font did
        self.setMinimumWidth(NO_MINIMUM)
        self.setText(widest)
        width = self.sizeHint().width()
        self.setText(shown)
        self.setMinimumWidth(width)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self.fit()


class Cell:
    def __init__(self, grid, row, column, span=1, indent=0, alignment=None):
        self.place = (grid, row, column)
        self.span = span
        self.indent = indent
        self.alignment = alignment

    def addWidget(self, widget):
        grid, row, column = self.place
        if self.indent:
            inner = QHBoxLayout()
            inner.setContentsMargins(self.indent, 0, 0, 0)
            inner.addWidget(widget)
            grid.addLayout(inner, row, column, 1, self.span)
        elif self.alignment is None:
            grid.addWidget(widget, row, column, 1, self.span)
        else:
            grid.addWidget(widget, row, column, 1, self.span, self.alignment)


class Page(ScrollBody):
    def __init__(self, dialog, page_id):
        super().__init__(dialog.notebook)
        self.setObjectName(page_id)
        self.dialog = dialog
        self.rows = QVBoxLayout(self.body)

    def add(self, widget, name, layout=None):
        widget.setObjectName(name)
        (self.rows if layout is None else layout).addWidget(widget)
        return widget

    def label(self, text, name, layout=None, *, wrap=False, italic=False):
        if has_link(text):
            widget = LinkLabel(text, self.body)
            widget.linkActivated.connect(self.dialog.link_activated)
        else:
            widget = QLabel(text, self.body)
        widget.setWordWrap(wrap)
        if italic:
            font = widget.font()
            font.setItalic(True)
            widget.setFont(font)
        return self.add(widget, name, layout)

    def link(self, uri, name, text=None, layout=None):
        shown = uri if text is None else text
        widget = LinkLabel('<a href="%s">%s</a>' % (html.escape(uri), html.escape(shown)),
                           self.body, wrap=False)
        widget.linkActivated.connect(self.dialog.link_activated)
        if text is not None:
            widget.setToolTip(uri)
        return self.add(widget, name, layout)

    def heading(self, text, name, layout=None):
        return bold(self.label(text, name, layout))

    def indent(self):
        style = self.style()
        return (style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth)
                + style.pixelMetric(QStyle.PixelMetric.PM_CheckBoxLabelSpacing))

    def indented(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(self.indent(), 0, 0, 0)
        self.rows.addLayout(layout)
        return layout

    def grid(self):
        layout = QGridLayout()
        self.rows.addLayout(layout)
        return layout

    def slider_row(self, grid, at, name, labels, *, maximum=100, single=1, page=10, scale=1,
                   indent=0):
        title_id, title, low_id, low, high_id, high = labels
        body = self.body
        named = None
        if title_id:
            named = self.label(_(title), title_id, Cell(grid, at, TITLE, indent=indent))
        low_label = self.label(_(low), low_id, Cell(grid, at, LOW, indent=0 if title_id
                                                    else indent))
        widget = self.add(QSlider(Qt.Orientation.Horizontal, body), name,
                          Cell(grid, at, TRACK))
        widget.setRange(0, maximum)
        widget.setSingleStep(single)
        widget.setPageStep(page)
        (named or low_label).setBuddy(widget)
        texts = [value_text(position, scale) for position in range(maximum + 1)]
        value = self.add(ValueLabel(value_text(widget.value(), scale), texts, body),
                         name + "_value", Cell(grid, at, VALUE))
        widget.valueChanged.connect(lambda held: value.setText(value_text(held, scale)))
        self.label(_(high), high_id, Cell(grid, at, HIGH))
        return widget

    def end(self):
        self.rows.addStretch(1)
