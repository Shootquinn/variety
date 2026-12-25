"""The Clock page of Preferences (TP-7.3, `[7.3a]`;
`variety/data/ui/PreferencesVarietyDialog.ui:1803-1997`; upstream
`variety/PreferencesVarietyDialog.py:212-214` load, `:1063-1065` apply).

`build(dialog, page)` fills the `Page` `clock_box`:
- `label28`, the heading; under it `clock_enabled` with the upstream tooltip, in which each
  `~/.config/variety/` of the `.ui` text (`:1832`) is the profile folder,
  `get_profile_path()` (review S16 FIX-105: both files the text names are in the profile
  folder on Windows);
- `label52`, the heading "Appearance"; under it `label47` with `clock_font` and `label29`
  with `clock_date_font` (GtkFontButton → a `QPushButton` under a
  `font_control.FontControl`, the part of that id in `dialog.parts`; standard A7), each
  label the buddy of its button, then the help label `label11` with its two links.
The three rows are in `bindings.TABLE`. The font defaults are those of a new profile
(`variety/Options.py:735-736`).
"""

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton

from variety.profile import get_profile_path
from variety.qt.preferences.font_control import FontControl
from variety.Util import _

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


def font_row(dialog, page, layout, name, label_id, text, default, row=None):
    """One font control of a page: the label, then the button, in a new row of `layout`,
    or in `row` (the Quotes page, `[7.3b]`) with no stretch after them. The `FontControl`
    is entered in `dialog.parts` under `name`; returns the button."""
    own = row is None
    if own:
        row = QHBoxLayout()
        layout.addLayout(row)
    label = page.label(_(text), label_id, row)
    button = page.add(QPushButton(page.body), name, row)
    label.setBuddy(button)
    if own:
        row.addStretch(1)
    dialog.parts[name] = FontControl(button, default, name=_(text).strip().rstrip(":").strip())
    return button


def build(dialog, page):
    page.heading(_("Clock"), "label28")
    top = page.indented()
    dialog.clock_enabled = page.add(QCheckBox(_(ENABLED), page.body), "clock_enabled", top)
    dialog.clock_enabled.setToolTip(_(ENABLED_TIP).replace("{PROFILE_PATH}", get_profile_path()))
    page.heading(_("Appearance"), "label52")
    fonts = page.indented()
    for name, label_id, text, default in FONTS:
        font_row(dialog, page, fonts, name, label_id, text, default)
    page.label(_(HELP), "label11", fonts, wrap=True)
    page.end()
