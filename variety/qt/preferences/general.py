"""The General page of Preferences, first half (TP-7.2b, `[7.2b1]`;
`variety/data/ui/PreferencesVarietyDialog.ui:176-725`, `:16-41` the time units; upstream
`variety/PreferencesVarietyDialog.py:133-140` load, `:956-968` apply, `:1155-1168` autostart
and the interval's sensitivity).

`build(dialog, page)` fills the `Page` `general_tab_box` with the controls outside the sources
table and its menus (those join at `[7.2b2]` and `[7.2b3]`):
- `label4`, the heading; `autostart`;
- the text size controls ([Q-20], no Glade origin; the ids of `ADDED_IDS`, one waiver row
  each): `text_size_system`, `text_size_label` (buddy: the slider), `text_size_percent` (100
  to 225, single step 5, page step 25) and `text_size_value`. A user move of the slider shows
  the percent and posts the apply; a change of the box shows the system percent or the user's
  (`bindings.show_text_size`);
- `change_enabled`, `change_interval_text` and `change_interval_time_unit` (`UNITS`: the item
  data is the unit in seconds), `change_on_start`;
- `internet_enabled` (the GtkSwitch is a check box, A7) with the upstream tooltip;
- `label6`, `label7` and `favorites_folder_chooser`, a `FolderChooser` and the part of that
  id.
The rows are in `bindings.TABLE`; the enabled states are rows of `bindings.SENSITIVITY`.
`tab_chain(dialog)` gives the controls in Tab order.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QPushButton, QSlider

from variety.qt.dialogs.folder_chooser import FolderChooser
from variety.qt.preferences import bindings
from variety.Util import _

ADDED_IDS = ("text_size_system", "text_size_label", "text_size_percent", "text_size_value")
UNITS = (("seconds", 1), ("minutes", 60), ("hours", 3600), ("days", 86400))  # `.ui:16-41`
INTERVAL_TIP = "Minimum interval is 5 seconds"
INTERNET_TIP = ("Turning off means Variety will not download new images or quotes from online "
                "sources, or initiate other internet connections.")


def build(dialog, page):
    body = page.body

    def row():
        layout = QHBoxLayout()
        page.rows.addLayout(layout)
        return layout

    def check(text, name, layout=None):
        return page.add(QCheckBox(_(text), body), name, layout)

    page.heading(_("General"), "label4")
    dialog.autostart = check("Start Variety when the computer starts", "autostart")
    dialog.autostart.toggled.connect(lambda _on: dialog.binder.changed(bindings.AUTOSTART_ROW))

    dialog.size_system = check("Use the Windows text size", "text_size_system")
    size_row = row()
    size_label = page.label(_("Text size:"), "text_size_label", size_row)
    dialog.size_percent = page.add(QSlider(Qt.Orientation.Horizontal, body), "text_size_percent",
                                   size_row)
    dialog.size_percent.setRange(100, 225)
    dialog.size_percent.setSingleStep(5)
    dialog.size_percent.setPageStep(25)
    size_label.setBuddy(dialog.size_percent)
    size_value = page.label("", "text_size_value", size_row)

    def moved(percent):
        size_value.setText("%d %%" % percent)
        dialog.binder.changed(bindings.TEXT_SIZE_ROW)

    dialog.size_percent.valueChanged.connect(moved)
    dialog.size_system.toggled.connect(lambda _on: bindings.show_text_size(dialog.binder))

    change_row = row()
    dialog.change_enabled = check("Change wallpaper every ", "change_enabled", change_row)
    dialog.interval = page.add(QLineEdit(body), "change_interval_text", change_row)
    dialog.interval.setAccessibleName(_("Change interval"))
    dialog.unit = page.add(QComboBox(body), "change_interval_time_unit", change_row)
    dialog.unit.setAccessibleName(_("Unit of the change interval"))
    for text, seconds in UNITS:
        dialog.unit.addItem(_(text), seconds)
    for widget in (dialog.interval, dialog.unit):
        widget.setToolTip(_(INTERVAL_TIP))
    change_row.addStretch(1)
    dialog.change_on_start = check("Change wallpaper on start", "change_on_start")
    internet_row = row()
    dialog.internet = check("Use Internet Access", "internet_enabled", internet_row)
    dialog.internet.setToolTip(_(INTERNET_TIP))
    internet_row.addStretch(1)

    page.heading(_("Favorites"), "label6")
    favorites_row = row()
    favorites_label = page.label(_("Copy favorite wallpapers to "), "label7", favorites_row)
    dialog.favorites = page.add(QPushButton(body), "favorites_folder_chooser", favorites_row)
    favorites_label.setBuddy(dialog.favorites)
    dialog.parts["favorites_folder_chooser"] = FolderChooser(dialog.favorites)
    favorites_row.addStretch(1)
    page.end()


def tab_chain(dialog):
    return [dialog.autostart, dialog.size_system, dialog.size_percent, dialog.change_enabled,
            dialog.interval, dialog.unit, dialog.change_on_start, dialog.internet,
            dialog.favorites]
