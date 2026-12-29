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

"""The font control of Preferences (GtkFontButton → a button that shows the font and opens
`QFontDialog`; upstream
`variety/PreferencesVarietyDialog.py:213-214`, `:217` `set_font_name`, `:1063-1066`
`get_font_name`).

`FontControl(button, default, on_change=None, name="")` is the part of a `part` row of
`bindings.TABLE` (`clock_font`, `clock_date_font`, `quotes_font`). It holds the option
string.
- `load(value)` keeps `value` and shows it: the button's text is the family of
  `fontspec.parse(value)` through `fontspec.windows_family`, the words Bold and Italic and
  the size. A string `parse` rejects (a `px` size, an empty string) shows `default` and
  logs one warning; the stored string stays.
- `save(current)` returns the held string byte for byte (`current` while none was loaded):
  an untouched control writes back what the file held.
- A click asks `_blocking.get_font(<QFont of the shown font>, <the button's window>,
  <title>)`. A `QFont` makes the held string `fontspec.format` of its family, weight
  `bold` when `font.bold()`, style `italic` when `font.italic()` and `font.pointSize()`
  (with Pango's comma after the family), shows it and calls `on_change()` once.
  None (the user canceled) changes nothing.
- `name` (the text of the control's label) starts the button's accessible name:
  `<name>: <the shown font>`.
"""

import logging

from PySide6.QtGui import QFont

from variety.core import fontspec
from variety.qt import _blocking
from variety.Util import _

logger = logging.getLogger("variety")

TITLE = "Pick a Font"  # the title of the GTK font chooser dialog


class FontControl:
    def __init__(self, button, default, on_change=None, name=""):
        self.button = button
        self.default = default
        self.on_change = on_change
        self.name = name
        self.value = None
        self.spec = fontspec.parse(default)
        button.clicked.connect(self._clicked)
        self._show()

    def load(self, value):
        self.value = value
        try:
            self.spec = fontspec.parse(value)
        except ValueError as e:
            logger.warning("preferences: the font %r is not shown (%s); the control shows %r "
                           "and the stored text stays until a font is picked", value, e,
                           self.default)
            self.spec = fontspec.parse(self.default)
        self._show()

    def save(self, current):
        return current if self.value is None else self.value

    def _show(self):
        spec = self.spec
        words = [fontspec.windows_family(spec.family)]
        words += [word.title() for word in (spec.weight, spec.style) if word != "normal"]
        if spec.size is not None:
            words.append("%g" % spec.size)
        text = " ".join(words)
        self.button.setText(text.replace("&", "&&"))
        if self.name:
            self.button.setAccessibleName("%s: %s" % (self.name, text))

    def font(self):
        """The `QFont` of the shown font: what the font dialog opens on."""
        font = QFont(fontspec.windows_family(self.spec.family))
        if self.spec.size is not None:
            font.setPointSizeF(float(self.spec.size))
        font.setBold(self.spec.weight != "normal" and self.spec.weight in BOLD)
        font.setItalic(self.spec.style != "normal")
        return font

    def _clicked(self, _checked=False):
        picked = _blocking.get_font(self.font(), self.button.window(), _(TITLE))
        if picked is None:
            return
        size = picked.pointSize()
        self.spec = fontspec.FontSpec(picked.family(), "bold" if picked.bold() else "normal",
                                      "italic" if picked.italic() else "normal",
                                      size if size > 0 else None)
        self.value = fontspec.format(self.spec)
        self._show()
        if self.on_change is not None:
            self.on_change()


# the Pango weight words a `QFont` shows as bold (`QFont.bold()`: a weight over Medium)
BOLD = ("semi-bold", "demi-bold", "bold", "ultra-bold", "extra-bold", "heavy", "black",
        "ultra-black", "extra-black")
