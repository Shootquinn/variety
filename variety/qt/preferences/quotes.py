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

"""The Quotes page of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:971-1792`, `:64-83` the four adjustments;
upstream `variety/PreferencesVarietyDialog.py:216-234` load, `:320-333` the quote source
check boxes, `:1067-1086` apply, `:1170-1176` the interval's sensitivity).

`build(dialog, page)` fills the `Page` `quotes_box`; the controls under each heading sit in a
`page.indented()` column:
- `label37`: `quotes_enabled`; `quotes_change_enabled` with `quotes_change_interval_text`
  and `quotes_change_interval_time_unit` (the units of the General page; a `time` row with
  the minimum 10 s, upstream `:586-592`);
- `label41`, four rows: `label54` with `quotes_text_color` and `label50` with
  `quotes_font` (a `font_control.FontControl`); `quotes_text_shadow`; `label51` with
  `quotes_bg_color`; `label53` with `quotes_bg_opacity` between `label64` and `label65`.
  Difference from Glade: Glade has two rows (`box28` `.ui:1121`, `box29` `.ui:1212`); the
  page's least width with two rows is 898 px in the offscreen font, over the 778 px a
  page has on an 800 px screen;
- `label43`: `quotes_hpos`, `quotes_width` and `quotes_vpos`, each between its two end
  labels, one a row. Difference from Glade: Glade puts `quotes_width` (`box32`, `.ui:1399`)
  in the row of `quotes_hpos`; three rows keep the page inside 640 px with no horizontal
  scroll bar. The four slider rows and the heading `label43` between
  them are rows of one `Page.grid()` with the columns title, low label, track, value, high
  label: the tracks share both ends and the values a column, at any text size. The three
  differences have waiver rows (`box28`, `box32`,
  `quotes_sources_grid` in `tests/qt/glade_waivers.csv`);
- `label42`: `label48`, `quotes_sources_grid`, `label49` (the link "More plugins"),
  `label38`, then `quotes_tags` and `quotes_authors` with their labels and examples.
A GtkScale is a `QSlider` (0 to 100, single step 1, page step 10, `.ui:64-83`) with a
`QLabel` `<id>_value` that shows its value and with its title label as buddy,
built by `Page.slider_row`: the value label's width follows the font.
The rows are in `bindings.TABLE`; the enabled states are rows of `bindings.SENSITIVITY`.
`tab_chain(dialog)` gives the widgets whose Tab order follows a load.

`ColorControl(button, on_change=None, name="", title="", default=None)` (GtkColorButton → a
swatch button that opens `QColorDialog`) is the part of `quotes_text_color`,
`quotes_bg_color` and, on the Filtering page, `desired_color`: `load(value)` takes the
option's three 0-255 components (`default` for an empty value: the Filtering page's option
starts at None, upstream `:188-195`) and shows them as the button's icon; `save(current)`
returns a tuple of three `int` (`current` while none was loaded; upstream `:1068-1071`). A
click asks `_blocking.get_color(<QColor of the held color>, <the button's window>, title)`;
a valid `QColor` is held, shown and followed by one `on_change()`; None or an invalid
`QColor` changes nothing. `dependents()` gives the button: a form row whose dependent is
the control's id acts on it. The button's accessible name is
`<name>: <r>, <g>, <b>`. The swatch is `SWATCH_CHARS` average characters wide and one line
high, with a frame of one logical pixel in the color of the button palette's role
`ButtonText` in the color group of the button's state (the color of a button label when
enabled, the disabled text color when disabled), so a color equal to the button face shows
its extent; the control is an event filter of its button and draws the swatch again on
`FontChange`, `PaletteChange`, `StyleChange`, `DevicePixelRatioChange` and `EnabledChange`.

`QuoteSources(parent, dialog)` is the part of the `quotes_disabled_sources` row, in
`dialog.parts` as `quotes_sources_grid` and as `quote_source_<name>` (the id of the option
list). `load(disabled)` builds one `QCheckBox` `quote_source_<name>` per plugin of
`facade.jumble.get_plugins(IQuoteSource)`, in that order, `SOURCE_COLUMNS` a row: the text
is the plugin's name, the tooltip its description, checked when the name is not in
`disabled` (upstream `:324-333`). `save(current)` returns the names of the unchecked boxes
in box order (`:1084-1086`), and `current` while the engine has no jumble (no box was
built). `dependents()` gives the boxes of the plugins whose tool the platform lacks
(`TOOLS`: plugin class name → `Capabilities` field; `FortuneSource` while
`dialog.caps.fortune` is False): the `SENSITIVITY` row of `quotes_sources_grid`, which
has no controller, disables them at each `Binder.evaluate()`; their
checked state and tooltip are as loaded. Difference from upstream: upstream lays the boxes
out four a row (`:331`); two a row keep six plugin names inside 640 px.
"""

from PySide6.QtCore import QEvent, QObject, QSize
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLineEdit
from PySide6.QtWidgets import QPushButton, QWidget

from variety.plugins.IQuoteSource import IQuoteSource
from variety.qt import _blocking
from variety.qt.preferences import bindings
from variety.qt.preferences.clock import font_row
from variety.qt.preferences.general import UNITS
from variety.qt.preferences.page import HIGH, TITLE, TRACK, Cell
from variety.Util import _

SOURCE_COLUMNS = 2
SWATCH_CHARS = 6  # the swatch's width in average character widths; its height is one line
# the changes of the button after which the swatch is drawn again
# `DevicePixelRatioChange`: Qt sends it to every child widget of a window whose
# ratio changed (`qwidgetwindow.cpp:772-796` at v6.12.1)
# `EnabledChange`: the frame is `ButtonText` in the color
# group of the button's state, and Qt sends the event after it sets `WA_Disabled`
# (`qwidget.cpp:3397`, `:3432-3433` at v6.12.1)
REDRAW_ON = (QEvent.Type.FontChange, QEvent.Type.PaletteChange, QEvent.Type.StyleChange,
             QEvent.Type.DevicePixelRatioChange, QEvent.Type.EnabledChange)
TOOLS = {"FortuneSource": "fortune"}
INTERVAL_TIP = "Minimum interval is 10 seconds"
COLOR_TITLE = "Pick a Color"  # the title of the GTK color chooser dialog
MORE = ("<small><a href='https://github.com/varietywalls/variety/wiki/Plugins'>More plugins"
        "</a></small>")
FILTER = "Show only these tags and authors. Leave empty to show random quotes."
# slider id: (title label id, text, low label id, text, high label id, text)
SLIDERS = {
    "quotes_bg_opacity": ("label53", "Backdrop opacity: ", "label64", " Transparent",
                          "label65", "Opaque"),
    "quotes_hpos": ("label57", "Horizontal position: ", "label59", "Left ", "label60", "Right"),
    "quotes_width": ("label44", "Quotes area width: ", "label55", "Narrow ", "label56", "Wide"),
    "quotes_vpos": ("label61", "Vertical position: ", "label62", "Top ", "label63", "Bottom"),
}
# grid1 (`.ui:1680`), by `top-attach`: entry id, label id, text, example label id, text
FILTERS = (("quotes_tags", "label45", "Tags: ", "label46", "Example: funny, inspirational"),
           ("quotes_authors", "label39", "Authors: ", "label40",
            "Example: Albert Einstein, Voltaire"))


def _name(text):
    """The text of a label as the start of an accessible name: no colon, no outer space."""
    return text.strip().rstrip(":").strip()


class ColorControl(QObject):
    def __init__(self, button, on_change=None, name="", title="", default=None):
        super().__init__(button)
        self.button = button
        self.on_change = on_change
        self.name = name
        self.title = title
        self.default = default
        self.value = None
        button.clicked.connect(self._clicked)
        button.installEventFilter(self)

    def load(self, value):
        self.value = tuple(int(c) for c in tuple(value or self.default)[:3])
        self._show()

    def save(self, current):
        return current if self.value is None else self.value

    def dependents(self):
        return (self.button,)

    def eventFilter(self, watched, event):
        if (watched is self.button and event.type() in REDRAW_ON
                and self.value is not None):
            self._show()
        return False

    def _show(self):
        button = self.button
        metrics = button.fontMetrics()
        size = QSize(SWATCH_CHARS * metrics.averageCharWidth(), metrics.height())
        ratio = button.devicePixelRatioF()
        swatch = QPixmap(size * ratio)
        edge = max(1, round(ratio))  # one logical pixel of frame, in device pixels
        swatch.fill(button.palette().color(QPalette.ColorRole.ButtonText))
        painter = QPainter(swatch)
        painter.fillRect(swatch.rect().adjusted(edge, edge, -edge, -edge),
                         QColor(*self.value))
        painter.end()
        swatch.setDevicePixelRatio(ratio)
        button.setIcon(QIcon(swatch))
        button.setIconSize(size)
        if self.name:
            button.setAccessibleName("%s: %d, %d, %d" % ((self.name,) + self.value))

    def _clicked(self, _checked=False):
        if self.value is None:
            return
        picked = _blocking.get_color(QColor(*self.value), self.button.window(), self.title)
        if picked is None or not picked.isValid():
            return
        self.value = (picked.red(), picked.green(), picked.blue())
        self._show()
        if self.on_change is not None:
            self.on_change()


class QuoteSources(QWidget):
    def __init__(self, parent, dialog):
        super().__init__(parent)
        self.dialog = dialog
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.boxes = []  # (plugin name, check box) in plugin order
        self.missing = []  # the boxes of the plugins whose tool the platform lacks
        self.loaded = False
        self.on_change = None
        self.on_fill = None

    def load(self, disabled):
        for _plugin, box in self.boxes:
            self.grid.removeWidget(box)
            box.hide()
            box.setParent(None)
            box.deleteLater()
        self.boxes, self.missing = [], []
        jumble = self.dialog.shell.facade.jumble
        self.loaded = jumble is not None
        plugins = jumble.get_plugins(IQuoteSource) if self.loaded else []
        for i, plugin in enumerate(plugins):
            name = plugin["info"]["name"]
            box = QCheckBox(name.replace("&", "&&"), self)
            box.setObjectName("quote_source_" + name)
            box.setToolTip(plugin["info"]["description"])
            box.setChecked(name not in disabled)
            box.toggled.connect(self._changed)
            self.grid.addWidget(box, i // SOURCE_COLUMNS, i % SOURCE_COLUMNS)
            self.boxes.append((name, box))
            capability = TOOLS.get(plugin["class"].__name__)
            if capability is not None and not getattr(self.dialog.caps, capability):
                self.missing.append(box)
        if self.on_fill is not None:
            self.on_fill()

    def save(self, current):
        if not self.loaded:
            return current
        return [name for name, box in self.boxes if not box.isChecked()]

    def dependents(self):
        return list(self.missing)

    def _changed(self, _checked=False):
        if self.on_change is not None:
            self.on_change()


def build(dialog, page):
    body = page.body
    indent = page.indent()

    def row(column):
        layout = QHBoxLayout()
        column.addLayout(layout)
        return layout

    def check(text, name, layout):
        return page.add(QCheckBox(_(text), body), name, layout)

    def color(layout, name, label_id, text):
        label = page.label(_(text), label_id, layout)
        button = page.add(QPushButton(body), name, layout)
        label.setBuddy(button)
        dialog.parts[name] = ColorControl(button, name=_name(_(text)), title=_(COLOR_TITLE))
        return button

    def slider(grid, at, name):
        return page.slider_row(grid, at, name, SLIDERS[name], indent=indent)

    page.heading(_("Quotes"), "label37")
    top = page.indented()
    dialog.quotes_enabled = check("Show random wise quotes on the desktop", "quotes_enabled", top)
    change = row(top)
    dialog.quotes_change_enabled = check("Change quote every ", "quotes_change_enabled", change)
    interval = page.add(QLineEdit(body), "quotes_change_interval_text", change)
    interval.setAccessibleName(_("Quote change interval"))
    unit = page.add(QComboBox(body), "quotes_change_interval_time_unit", change)
    unit.setAccessibleName(_("Unit of the quote change interval"))
    for text, seconds in UNITS:
        unit.addItem(_(text), seconds)
    for widget in (interval, unit):
        widget.setToolTip(_(INTERVAL_TIP))
    change.addStretch(1)
    # `.ui:1053` `focus-out-event`: leaving the interval field posts the apply
    interval.editingFinished.connect(lambda: dialog.binder.post(bindings.FAST_MS))

    page.heading(_("Appearance"), "label41")
    looks = page.indented()
    text_row = row(looks)
    color(text_row, "quotes_text_color", "label54", "Text color: ")
    font_row(dialog, page, text_row, text_row, "quotes_font", "label50", "Text font: ",
             "Serif 30")
    text_row.addStretch(1)
    check("Draw a text shadow", "quotes_text_shadow", looks)
    backdrop = row(looks)
    color(backdrop, "quotes_bg_color", "label51", "Backdrop color: ")
    backdrop.addStretch(1)
    # the four slider rows are rows of one grid, the heading between
    scales = page.grid()
    scales.setColumnStretch(TRACK, 1)
    slider(scales, 0, "quotes_bg_opacity")
    page.heading(_("Placement"), "label43", Cell(scales, 1, TITLE, span=HIGH + 1))
    for at, name in enumerate(("quotes_hpos", "quotes_width", "quotes_vpos"), 2):
        last = slider(scales, at, name)

    page.heading(_("Sources and filtering"), "label42")
    sources = page.indented()
    page.label(_("Show quotes from these sources: "), "label48", sources)
    grid = dialog.quote_sources = page.add(QuoteSources(body, dialog), "quotes_sources_grid",
                                           sources)
    dialog.parts["quotes_sources_grid"] = dialog.parts["quote_source_<name>"] = grid
    more = page.label(_(MORE), "label49", sources)
    page.label(_(FILTER), "label38", sources, wrap=True)
    form = QGridLayout()
    sources.addLayout(form)
    for i, (name, label_id, text, example_id, example) in enumerate(FILTERS):
        label = page.label(_(text), label_id, Cell(form, i, 0))
        entry = page.add(QLineEdit(body), name, Cell(form, i, 1))
        label.setBuddy(entry)
        page.label(_(example), example_id, Cell(form, i, 2))
    dialog.quotes_tab = (last, more)
    page.end()


def tab_chain(dialog):
    """`quotes_vpos`, the quote source check boxes of the last load, `label49`: the boxes
    are built after the widgets that follow them."""
    last, more = dialog.quotes_tab
    return [last] + [box for _plugin, box in dialog.quote_sources.boxes] + [more]
