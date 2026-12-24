"""A page of the Preferences notebook (review S14 FIX-69; W2-SE2 F-7).

`Page(dialog, page_id)` is the `ScrollBody` of one notebook page, named by its page id. Its
`body` holds one column of rows, `rows`. A page module (`wallpaper.py`) builds its page with:
- `heading(text, name)`: a bold `QLabel` in the column;
- `indented()`: a `QVBoxLayout` in the column, indented by the width of a check box indicator
  and its label spacing (the Glade pages indent the rows under a heading);
- `label(text, name, layout=None, *, wrap=False, italic=False)`: a `QLabel`; a text that
  holds a link gives a `LinkLabel` whose `linkActivated` goes out through the dialog's
  `link_activated`;
- `add(widget, name, layout=None)`: names the widget, adds it to `layout` and returns it;
- `end()`: the stretch under the last row.
`layout=None` is the column. A widget of a page has `body` as its parent.
"""

from PySide6.QtWidgets import QLabel, QStyle, QVBoxLayout

from variety.qt.dialogs._parts import LinkLabel, ScrollBody, bold, has_link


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

    def heading(self, text, name):
        return bold(self.label(text, name))

    def indented(self):
        style = self.style()
        indent = (style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth)
                  + style.pixelMetric(QStyle.PixelMetric.PM_CheckBoxLabelSpacing))
        layout = QVBoxLayout()
        layout.setContentsMargins(indent, 0, 0, 0)
        self.rows.addLayout(layout)
        return layout

    def end(self):
        self.rows.addStretch(1)
