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

"""The Slideshow page of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:2008-2664`, `:84-104` the four adjustments;
upstream `variety/PreferencesVarietyDialog.py:236-287` load, `:1091-1130` apply,
`:1298-1306` the two buttons, `:80-82` the folder chooser). The dialog builds the page only
with `caps.slideshow` (upstream `:84-85`); its 12 rows of `bindings.TABLE` carry
`needs="slideshow"`.

`build(dialog, page)` fills the `Page` `slideshow_box`; the controls under each heading sit
in a `page.indented()` column:
- `Folders` (the heading "Images for slideshow"): `slideshow_favorites_enabled`,
  `slideshow_sources_enabled`, `slideshow_downloads_enabled`; `slideshow_custom_enabled`
  with `slideshow_custom_chooser`, a `FolderButton` under a `FolderChooser` (the part of
  that id; it writes a folder only while `os.access(folder, os.R_OK)`), and
  `error_fetched1`, which no upstream line writes and which stays empty; `label34` with
  `slideshow_sort_order` (`SORT`: the item data is the option value);
- `label76`: `label75` with `slideshow_monitor` (`monitor_items()`: "All", then one entry
  per screen of `screens()`, filled at each load by `bindings.MONITOR_ROW`); `label77` with
  `slideshow_mode` (`MODES`);
- `label78`: `label79` with `slideshow_seconds`, a `QDoubleSpinBox` from 0.5 to 1000 in
  steps of 0.5 with one decimal, and `label83`; the three rows of `SLIDERS` through
  `Page.slider_row` with `scale` 100 (a row has no title label: its low label is the
  buddy), ranges 0-100, 0-100 and 0-20 for the option ranges 0-1, 0-1 and 0-0.20;
  `btn_slideshow_reset` sets 6, 0.4, 0.2 and 0.05 (upstream `:1298-1302`);
- `label80` and `btn_slideshow_start`: the pending apply is dropped, `Binder.save()` runs
  now, then `facade.on_start_slideshow()` (upstream `:1304-1306`).
`slideshow_sources_enabled` posts the apply like the other boxes; upstream names no handler
on it (`.ui:2068`) and writes it at the next apply.

`screens()` gives `(name, width, height)` per screen of `QGuiApplication.screens()`, the
size in device pixels (upstream reads the GDK monitor's plug name and geometry, `:260-265`).
"""

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QPushButton

from variety.qt.dialogs.folder_chooser import FolderButton, FolderChooser
from variety.qt.preferences import bindings
from variety.qt.preferences.page import TRACK
from variety.Util import _

# option value, entry text (`.ui:2188-2192`; upstream `:244-255`)
SORT = (("Random", "Random"), ("Name, asc", "By name, A to Z"),
        ("Name, desc", "By name, Z to A"), ("Date, asc", "By date, oldest first"),
        ("Date, desc", "By date, newest first"))
# `.ui:2299-2302`; upstream `:273-282`
MODES = (("Fullscreen", "Fullscreen"), ("Desktop", "Desktop (stays below other windows)"),
         ("Maximized", "Maximized window"), ("Window", "Normal window"))
# slider id: (labels of `Page.slider_row`, maximum, single step, page step); `.ui:84-104`
SLIDERS = {
    "slideshow_fade": (("", "", "label84", "Quick fade ", "label85", "Slow fade"), 100, 5, 10),
    "slideshow_zoom": (("", "", "label86", "Less zoom", "label88", "More zoom"), 100, 5, 10),
    "slideshow_pan": (("", "", "label87", "Less pan", "label89", "More pan"), 20, 1, 5),
}
SECONDS = (0.5, 1000.0, 0.5)  # least, greatest, step (`.ui:94-99`)
DEFAULTS = (6, 40, 20, 5)  # upstream `:1298-1302`: 6 s; 0.4, 0.2 and 0.05 as positions
RESTART = "Changes on this page take effect after the slideshow is restarted"


def screens():
    found = []
    for screen in QGuiApplication.screens():
        size, ratio = screen.size(), screen.devicePixelRatio()
        found.append((screen.name(), round(size.width() * ratio), round(size.height() * ratio)))
    return found


def monitor_items():
    """The entries of `slideshow_monitor` (upstream `:257-265`)."""
    return [_("All")] + ["%d - %s, %dx%d" % (i + 1, name, width, height)
                         for i, (name, width, height) in enumerate(screens())]


def build(dialog, page):
    body = page.body
    group = []  # the indented column under the last heading

    def heading(text, name):
        page.heading(_(text), name)
        group[:] = [page.indented()]

    def row():
        layout = QHBoxLayout()
        group[0].addLayout(layout)
        return layout

    def check(text, name, layout=None):
        return page.add(QCheckBox(_(text), body), name, group[0] if layout is None else layout)

    def combo(text, label_id, name, items=()):
        layout = row()
        label = page.label(_(text), label_id, layout)
        box = page.add(QComboBox(body), name, layout)
        for value, shown in items:
            box.addItem(_(shown), value)
        label.setBuddy(box)
        layout.addStretch(1)
        return box

    heading("Images for slideshow", "Folders")
    check("Favorite images", "slideshow_favorites_enabled")
    check("Images in all enabled image sources", "slideshow_sources_enabled")
    check("All images in the Downloads folder", "slideshow_downloads_enabled")
    custom_row = row()
    custom = check("Custom folder (includes images in subfolders) ", "slideshow_custom_enabled",
                   custom_row)
    button = page.add(FolderButton(body), "slideshow_custom_chooser", custom_row)
    page.label("", "error_fetched1", custom_row)
    dialog.parts["slideshow_custom_chooser"] = FolderChooser(button, access=os.R_OK)
    button.setAccessibleName("%s: %s" % (custom.text().split(" (")[0],
                                         button.accessibleName()))
    custom_row.addStretch(1)
    combo("Order of images in slideshow ", "label34", "slideshow_sort_order", SORT)

    heading("Screen", "label76")
    monitor = combo("Run on monitor", "label75", "slideshow_monitor")
    monitor.currentIndexChanged.connect(
        lambda _index: dialog.binder.changed(bindings.MONITOR_ROW))
    combo("Window mode for the slideshow ", "label77", "slideshow_mode", MODES)

    heading("Dynamics", "label78")
    seconds_row = row()
    seconds_label = page.label(_("Interval between image changes "), "label79", seconds_row)
    seconds = page.add(QDoubleSpinBox(body), "slideshow_seconds", seconds_row)
    seconds.setRange(SECONDS[0], SECONDS[1])
    seconds.setSingleStep(SECONDS[2])
    seconds.setDecimals(1)
    seconds_label.setBuddy(seconds)
    page.label(_(" seconds"), "label83", seconds_row)
    seconds_row.addStretch(1)
    scales = page.grid()
    scales.setColumnStretch(TRACK, 1)
    sliders = []
    for at, (name, (labels, maximum, single, step)) in enumerate(SLIDERS.items()):
        sliders.append(page.slider_row(scales, at, name, labels, maximum=maximum,
                                       single=single, page=step, scale=100,
                                       indent=page.indent()))
    group[:] = [page.indented()]  # under the grid, which is a row of the page's column
    reset_row = row()
    reset = page.add(QPushButton(_("Reset to defaults"), body), "btn_slideshow_reset",
                     reset_row)
    reset_row.addStretch(1)

    def on_reset(_checked=False):
        for widget, value in zip([seconds] + sliders, DEFAULTS):
            widget.setValue(value)

    def on_start(_checked=False):
        dialog.binder.cancel()
        dialog.binder.save()
        dialog.shell.facade.on_start_slideshow()

    reset.clicked.connect(on_reset)
    page.label(_(RESTART), "label80", page.indented(), wrap=True, italic=True).setAlignment(
        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    start_row = QHBoxLayout()
    page.rows.addLayout(start_row)
    start_row.addStretch(1)
    start = page.add(QPushButton(_("Start slideshow now"), body), "btn_slideshow_start",
                     start_row)
    start.clicked.connect(on_start)
    page.end()
