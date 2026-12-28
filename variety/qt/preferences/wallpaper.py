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

"""The Wallpaper page of Preferences (`.ui:735-960`).

`build(dialog, page)` fills the `Page` `effects_box`: `wallpaper_auto_rotate`;
`wallpaper_display_mode` with its label as buddy, `wallpaper_mode_description` (the
description of the current mode, empty with no current mode, upstream
`variety/PreferencesVarietyDialog.py:898-907`) and the note on experimental modes;
`filters_grid`. It sets `dialog.rotate`, `dialog.mode`, `dialog.description` and
`dialog.filters`, and enters the grid in `dialog.parts`.

`FilterGrid` is the part of the `filters` row: one `QCheckBox` `filter_<name>` per
`options.filters` entry, four a row (upstream `:303-317`), built again at every load.
`load(filters)` builds the check boxes; `save(filters)` sets the flag of each entry that has a
check box, in place (upstream `:1088-1089`), and returns the list; `boxes` maps a filter name
to its check box; `on_change` is called at a user change and `on_fill` after a load.
"""

from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QWidget

from variety import Texts
from variety.Util import _

FILTER_COLUMNS = 4  # upstream `:316`
EXPERIMENTAL = ("Experimental: Some options may not work well in all desktop environments or "
                "multi-monitor configurations.")
EFFECTS = ("Randomly apply these effects to the displayed wallpapers (thanks to the wonderful "
           "ImageMagick):")


class FilterGrid(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.boxes = {}
        self.on_change = None
        self.on_fill = None

    def load(self, filters):
        for box in self.boxes.values():
            self.grid.removeWidget(box)
            box.hide()
            box.setParent(None)
            box.deleteLater()
        self.boxes = {}
        for i, (enabled, name, *_rest) in enumerate(filters):
            box = QCheckBox(Texts.FILTERS.get(name, name), self)
            box.setObjectName("filter_" + name)
            box.setChecked(bool(enabled))
            box.toggled.connect(self._changed)
            self.grid.addWidget(box, i // FILTER_COLUMNS, i % FILTER_COLUMNS)
            self.boxes[name] = box
        if self.on_fill is not None:
            self.on_fill()

    def save(self, filters):
        for f in filters:
            if f[1] in self.boxes:
                f[0] = self.boxes[f[1]].isChecked()
        return filters

    def _changed(self, _checked=False):
        if self.on_change is not None:
            self.on_change()


def build(dialog, page):
    body = page.body
    page.heading(_("Alignment and scaling"), "label58")
    options = page.indented()
    dialog.rotate = page.add(QCheckBox(_("Auto-rotate the image according to EXIF data"), body),
                             "wallpaper_auto_rotate", options)
    mode_row = QHBoxLayout()
    options.addLayout(mode_row)
    mode_label = page.label(_("Display mode"), "display_mode_label", mode_row)
    dialog.mode = page.add(QComboBox(body), "wallpaper_display_mode", mode_row)
    mode_row.addStretch(1)
    mode_label.setBuddy(dialog.mode)
    dialog.description = page.label("", "wallpaper_mode_description", options, wrap=True,
                                    italic=True)
    page.label(_(EXPERIMENTAL), "display_mode_experimental_note", options, wrap=True,
               italic=True)
    page.heading(_("Effects"), "label14")
    effects = page.indented()
    page.label(_(EFFECTS), "label2", effects, wrap=True)
    dialog.filters = dialog.parts["filters_grid"] = page.add(FilterGrid(body), "filters_grid",
                                                             effects)
    page.end()
