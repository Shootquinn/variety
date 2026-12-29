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

"""The Filtering page of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:2933-3375`; upstream
`variety/PreferencesVarietyDialog.py:187-211` load, `:1031-1060` apply, `:1178-1192` the six
enabled states).

`build(dialog, page)` fills the `Page` `filtering_box`. `label8` heads the page; the controls
under each of the four headings below it sit in a `page.indented()` column:
- `label13` (Size): `landscape_enabled`; `min_size_enabled` with `min_size` (the entries of
  `bindings.MIN_SIZES`; `bindings.MIN_SIZE_ROW`) and `min_size_label`;
- `label36` (Color): `lightness_enabled` with `lightness` (`LIGHTNESS`: the item data is the
  option value); `desired_color_enabled` with `desired_color`, a swatch button under a
  `quotes.ColorControl` (the part of that id; a stored None shows `GRAY`, and every apply
  writes the color the control holds, upstream `:188-195`, `:1032-1033`), and the italic
  note `label9`, disabled in every state (`.ui:3179`, `:3184`);
- `label32` (Rating): `min_rating_enabled` with `min_rating` (`1` to `5`, the item data the
  number);
- `label68` (Name): `name_regex_enabled` with `name_regex`.
The control behind a check box takes that box's text as its accessible name. The rows are in
`bindings.TABLE`; the enabled states are rows of `bindings.SENSITIVITY`.
"""

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QPushButton

from variety.Options import Options
from variety.qt.preferences import bindings
from variety.qt.preferences.quotes import COLOR_TITLE, ColorControl
from variety.Util import _

GRAY = (160, 160, 160)  # upstream `:188-190`: the color shown while none is stored
# option value, entry text (`.ui:3120-3121`; upstream `:205-207`, `:1044-1048`)
LIGHTNESS = ((Options.LightnessMode.DARK, "Dark"), (Options.LightnessMode.LIGHT, "Light"))
RATINGS = (1, 2, 3, 4, 5)  # `.ui:3261-3265`
NOTE = "(Takes effect after some initial searching)"


def _name(text):
    return text.strip().rstrip(":").strip()


def build(dialog, page):
    body = page.body
    group = []  # the indented column under the last heading

    def heading(text, name):
        page.heading(_(text), name)
        group[:] = [page.indented()]

    def row(text, name):
        """A row that starts with the check box `name`; returns (layout, box)."""
        layout = QHBoxLayout()
        group[0].addLayout(layout)
        return layout, page.add(QCheckBox(_(text), body), name, layout)

    def combo(layout, box, name, items):
        widget = page.add(QComboBox(body), name, layout)
        for value, shown in items:
            widget.addItem(_(shown), value)
        widget.setAccessibleName(_name(box.text()))
        return widget

    page.heading(_("When possible use images that:"), "label8")
    heading("Size", "label13")
    page.add(QCheckBox(_("Have landscape orientation"), body), "landscape_enabled", group[0])
    size_row, size_box = row("Are big at least ", "min_size_enabled")
    size = combo(size_row, size_box, "min_size", [(n, str(n)) for n in bindings.MIN_SIZES])
    size.currentIndexChanged.connect(
        lambda _index: dialog.binder.changed(bindings.MIN_SIZE_ROW))
    page.label(_("% of the screen resolution"), "min_size_label", size_row)
    size_row.addStretch(1)

    heading("Color", "label36")
    light_row, light_box = row("Are dark or light:", "lightness_enabled")
    combo(light_row, light_box, "lightness", LIGHTNESS)
    light_row.addStretch(1)
    color_row, color_box = row("Contain this color: ", "desired_color_enabled")
    button = page.add(QPushButton(body), "desired_color", color_row)
    dialog.parts["desired_color"] = ColorControl(button, name=_name(color_box.text()),
                                                 title=_(COLOR_TITLE), default=GRAY)
    page.label(_(NOTE), "label9", color_row, italic=True)
    color_row.addStretch(1)

    heading("Rating", "label32")
    rating_row, rating_box = row("Have EXIF rating at least ", "min_rating_enabled")
    combo(rating_row, rating_box, "min_rating", [(n, str(n)) for n in RATINGS])
    rating_row.addStretch(1)

    heading("Name", "label68")
    regex_row, regex_box = row("Matches RegEx: ", "name_regex_enabled")
    regex = page.add(QLineEdit(body), "name_regex", regex_row)
    regex.setAccessibleName(_name(regex_box.text()))
    regex_row.setStretchFactor(regex, 1)
    page.end()
