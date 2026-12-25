"""A page of the Preferences notebook (review S14 FIX-69; W2-SE2 F-7).

`Page(dialog, page_id)` is the `ScrollBody` of one notebook page, named by its page id. Its
`body` holds one column of rows, `rows`. A page module (`wallpaper.py`) builds its page with:
- `heading(text, name, layout=None)`: a bold `QLabel`;
- `indent()`: the width of a check box indicator and its label spacing (the Glade pages
  indent the rows under a heading by it);
- `indented()`: a `QVBoxLayout` in the column, indented by `indent()`;
- `grid()`: a `QGridLayout` in the column, for rows that share their columns (review S18
  FIX-121). The grid has no indent of its own: a heading in it spans its columns and the
  first widget of a row under the heading is added through a `Cell` with `indent`;
- `label(text, name, layout=None, *, wrap=False, italic=False)`: a `QLabel`; a text that
  holds a link gives a `LinkLabel` whose `linkActivated` goes out through the dialog's
  `link_activated`;
- `add(widget, name, layout=None)`: names the widget, adds it to `layout` and returns it;
- `end()`: the stretch under the last row.
`layout=None` is the column. A widget of a page has `body` as its parent.

`Cell(grid, row, column, span=1, indent=0, alignment=None)` is one cell of a `QGridLayout`
as the `layout` of `add`, `label` and `heading`: the widget takes `span` columns; with
`indent` it stands that far right of the cell's left edge; with `alignment` it keeps its
size hint in that direction. The columns of a grid follow the size hints of their widgets,
so they hold after a change of the text size.
"""

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QStyle, QVBoxLayout

from variety.qt.dialogs._parts import LinkLabel, ScrollBody, bold, has_link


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

    def end(self):
        self.rows.addStretch(1)
