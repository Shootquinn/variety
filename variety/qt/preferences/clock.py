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

"""The Clock page of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:1803-1997`; upstream
`variety/PreferencesVarietyDialog.py:212-214` load, `:1063-1065` apply).

`build(dialog, page)` fills the `Page` `clock_box`:
- `label28`, the heading; under it `clock_enabled` with the upstream tooltip, in which each
  `~/.config/variety/` of the `.ui` text (`:1832`) is the profile folder,
  `get_profile_path()` (both files the text names are in the profile folder on Windows);
- `label52`, the heading "Appearance"; under it `label47` with `clock_font` and `label29`
  with `clock_date_font` (GtkFontButton → a `QPushButton` under a
  `font_control.FontControl`, the part of that id in `dialog.parts`), each
  label the buddy of its button, then the help label `label11` with its two links. The
  two font rows are rows of one grid: the labels share a column, so both buttons start at
  one x and keep their own width.
The three rows are in `bindings.TABLE`. The font defaults are those of a new profile
(`variety/Options.py:735-736`).
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QGridLayout, QPushButton

from variety.profile import get_profile_path
from variety.qt.preferences.font_control import FontControl
from variety.qt.preferences.page import Cell
from variety.Util import _

LABEL, BUTTON = 0, 1  # the columns of the font rows; the column after them takes the rest

ENABLED = "Show a nice big digital clock on the desktop, displaying the current time and date"
# `.ui:1832`, with `{PROFILE_PATH}` for the folder upstream names
ENABLED_TIP = ("To configure the clock's appearance edit the clock_filter property in Variety's "
               "settings file ({PROFILE_PATH}variety.conf). Use the comments in "
               "{PROFILE_PATH}variety_latest_default.conf as a guide.")
HELP = ("These don't work? <a href=\"https://answers.launchpad.net/variety/+faq/2138\">Read here"
        "</a>. How to further configure the clock? <a href=\"https://github.com/varietywalls/"
        "variety/wiki/Configuring-the-clock\">Read here</a>.")
# id -> (label id, label text, the default of a new profile)
FONTS = (("clock_font", "label47", "Clock font: ", "Serif 70"),
         ("clock_date_font", "label29", "Date font: ", "Serif 30"))


def font_row(dialog, page, label_at, button_at, name, label_id, text, default):
    """One font control of a page: the label added to the layout `label_at`, then the
    button to `button_at` (a row layout for both on the Quotes page; two cells of
    one grid here). The `FontControl` is entered in `dialog.parts` under `name`; returns
    the button."""
    label = page.label(_(text), label_id, label_at)
    button = page.add(QPushButton(page.body), name, button_at)
    label.setBuddy(button)
    dialog.parts[name] = FontControl(button, default, name=_(text).strip().rstrip(":").strip())
    return button


def build(dialog, page):
    page.heading(_("Clock"), "label28")
    top = page.indented()
    dialog.clock_enabled = page.add(QCheckBox(_(ENABLED), page.body), "clock_enabled", top)
    dialog.clock_enabled.setToolTip(_(ENABLED_TIP).replace("{PROFILE_PATH}", get_profile_path()))
    page.heading(_("Appearance"), "label52")
    fonts = page.indented()
    grid = QGridLayout()
    fonts.addLayout(grid)
    left = Qt.AlignmentFlag.AlignLeft
    for at, (name, label_id, text, default) in enumerate(FONTS):
        font_row(dialog, page, Cell(grid, at, LABEL), Cell(grid, at, BUTTON, alignment=left),
                 name, label_id, text, default)
    grid.setColumnStretch(BUTTON + 1, 1)
    page.label(_(HELP), "label11", fonts, wrap=True)
    page.end()
