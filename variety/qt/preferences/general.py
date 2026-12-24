"""The General page of Preferences (TP-7.2b, `[7.2b1]`, `[7.2b2]`;
`variety/data/ui/PreferencesVarietyDialog.ui:176-725`, `:16-41` the time units; upstream
`variety/PreferencesVarietyDialog.py:133-140` load, `:956-968` apply, `:1155-1168` autostart
and the interval's sensitivity, `:474-508` the remove menu).

`build(dialog, page)` fills the `Page` `general_tab_box` (`add_button` and its menu join at
`[7.2b3]`):
- `label4`, the heading; `autostart`;
- the text size controls ([Q-20], no Glade origin; the ids of `ADDED_IDS`, one waiver row
  each): `text_size_system`, `text_size_label` (buddy: the slider), `text_size_percent` (100
  to 225, single step 5, page step 25) and `text_size_value`. A user move of the slider shows
  the percent and posts the apply; a change of the box shows the system percent or the user's
  (`bindings.show_text_size`);
- `change_enabled`, `change_interval_text` and `change_interval_time_unit` (`UNITS`: the item
  data is the unit in seconds), `change_on_start`;
- `internet_enabled` (the GtkSwitch is a check box, A7) with the upstream tooltip;
- `label_images` (buddy: the table); `sources_scrolled_window`, which holds `sources`, a
  `sources.SourcesTable`, and takes the page's spare height; `dialog.sources`, the
  `sources.Sources` part of that id; `buttonbox` with `open_folder`, `edit_source`,
  `remove_sources` and `use_button`. `remove_sources` holds the menu `remove_menu` with
  `remove_menu_keep_files` and `remove_menu_delete_files`. The texts of the two entries
  (singular with one row selected) and of `open_folder` ("View Image" while the one selected
  row is an image) follow the selection;
- `label6`, `label7` and `favorites_folder_chooser`, a `FolderChooser` and the part of that
  id.
The rows are in `bindings.TABLE`; the enabled states are rows of `bindings.SENSITIVITY`.
`tab_chain(dialog)` gives the controls in Tab order.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QMenu, QPushButton
from PySide6.QtWidgets import QSlider, QVBoxLayout, QWidget

from variety.Options import Options
from variety.qt.dialogs.folder_chooser import FolderChooser
from variety.qt.preferences import bindings
from variety.qt.preferences.sources import Sources, SourcesTable
from variety.Util import _

OPEN_FOLDER = "&Open Folder"
KEEP = ("Remove the source, keep the files", "Remove the sources, keep the files")
DELETE = ("Remove the source and delete the downloaded files",
          "Remove the sources and delete the downloaded files")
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

    images = page.heading(_("Images"), "label_images")
    frame = page.add(QWidget(body), "sources_scrolled_window")
    page.rows.setStretchFactor(frame, 1)
    frame_rows = QVBoxLayout(frame)
    frame_rows.setContentsMargins(0, 0, 0, 0)
    view = SourcesTable(frame)
    frame_rows.addWidget(view)
    view.setAccessibleName(_("Images"))
    images.setBuddy(view)
    part = dialog.sources = dialog.parts["sources"] = Sources(dialog, view)
    box = page.add(QWidget(body), "buttonbox")
    buttons = QHBoxLayout(box)
    buttons.setContentsMargins(0, 0, 0, 0)

    def button(text, name, tip):
        widget = page.add(QPushButton(_(text), box), name, buttons)
        widget.setToolTip(_(tip))
        return widget

    dialog.open_folder = button(OPEN_FOLDER, "open_folder", "Edit the selected source")
    dialog.edit_source = button("&Edit...", "edit_source", "Edit the selected source")
    dialog.remove_sources = button("&Remove...", "remove_sources",
                                   "Remove selected image sources")
    dialog.use_button = button("&Use", "use_button",
                               "Enable the selected sources and disable all others")
    buttons.addStretch(1)
    dialog.open_folder.clicked.connect(lambda _checked=False: part.open_folder())
    dialog.edit_source.clicked.connect(lambda _checked=False: part.edit_selected())
    dialog.use_button.clicked.connect(lambda _checked=False: part.use())
    menu = QMenu(dialog.remove_sources)
    menu.setObjectName("remove_menu")
    keep = menu.addAction("")
    keep.setObjectName("remove_menu_keep_files")
    keep.triggered.connect(lambda _checked=False: part.remove(False))
    delete = menu.addAction("")
    delete.setObjectName("remove_menu_delete_files")
    delete.triggered.connect(lambda _checked=False: part.remove(True))
    dialog.remove_sources.setMenu(menu)

    def selection_changed():
        """The texts that follow the selection (upstream `:484-502`, `:803-812`)."""
        state = part.state()
        one = len(state.selected) == 1
        keep.setText(_(KEEP[0] if one else KEEP[1]))
        delete.setText(_(DELETE[0] if one else DELETE[1]))
        dialog.open_folder.setText(_("View Image") if state.types == [Options.SourceType.IMAGE]
                                   else _(OPEN_FOLDER))

    part.on_selection = selection_changed
    selection_changed()

    page.heading(_("Favorites"), "label6")
    favorites_row = row()
    favorites_label = page.label(_("Copy favorite wallpapers to "), "label7", favorites_row)
    dialog.favorites = page.add(QPushButton(body), "favorites_folder_chooser", favorites_row)
    favorites_label.setBuddy(dialog.favorites)
    dialog.parts["favorites_folder_chooser"] = FolderChooser(dialog.favorites)
    favorites_row.addStretch(1)


def tab_chain(dialog):
    return [dialog.autostart, dialog.size_system, dialog.size_percent, dialog.change_enabled,
            dialog.interval, dialog.unit, dialog.change_on_start, dialog.internet,
            dialog.sources.view, dialog.open_folder, dialog.edit_source, dialog.remove_sources,
            dialog.use_button, dialog.favorites]
