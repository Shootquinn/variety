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

"""The General page of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:176-725`, `:16-41` the time units; upstream
`variety/PreferencesVarietyDialog.py:133-140` load, `:956-968` apply, `:1155-1168` autostart
and the interval's sensitivity, `:402-472` the add menu, `:474-508` the remove menu).

`build(dialog, page)` fills the `Page` `general_tab_box`; the controls under each heading sit
in a `page.indented()` column:
- `label4`, the heading; `autostart`;
- the text size controls (no Glade origin; the ids of `ADDED_IDS`, one waiver row
  each): `text_size_system`, `text_size_label` (buddy: the slider), `text_size_percent` (100
  to 225, single step 5, page step 25) and `text_size_value`. A user move of the slider shows
  the percent and posts the apply; a change of the box shows the system percent or the user's
  (`bindings.show_text_size`);
- `change_enabled`, `change_interval_text` and `change_interval_time_unit` (`UNITS`: the item
  data is the unit in seconds), `change_on_start`;
- `internet_enabled` (the GtkSwitch is a check box) with the upstream tooltip. Glade's
  `label1` is not built: the check box carries its text (waiver row `label1`);
- `label_images` (buddy: the table); `sources_scrolled_window`, which holds `sources`, a
  `sources.SourcesTable`, and takes the page's spare height; `dialog.sources`, the
  `sources.Sources` part of that id; `buttonbox` with `add_button`, `open_folder`,
  `edit_source`, `remove_sources` and `use_button`. `add_button` holds the menu `add_menu`
  (tooltips shown): one entry `add_menu_<name>` per row of `FIXED`, `add_menu_separator`,
  then one per `Options.CONFIGURABLE_IMAGE_SOURCES` entry by name, read at the build
  (upstream builds the menu at each click); the text is the name and the tooltip upstream's
  second label line. `AddEntries` (the part `add_menu_<name>`) holds the entries of the
  sources that need the internet. `remove_sources` holds the menu `remove_menu` with
  `remove_menu_keep_files` and `remove_menu_delete_files`. The texts of the two entries
  (singular with one row selected) and of `open_folder` ("View Image" while the one selected
  row is an image) follow the selection;
- `label6`, `label7` and `favorites_folder_chooser`, a `FolderButton` under a `FolderChooser`,
  the part of that id, then `error_favorites`, the chooser's `error` label: "No write
  permissions" after a pick of a folder that cannot be written (upstream `:1207-1212`).
  The label takes the palette's text color, as `error` of the add dialogs does
  (Glade gives it a red foreground, `.ui:692`).
The rows are in `bindings.TABLE`; the enabled states are rows of `bindings.SENSITIVITY`.
`tab_chain(dialog)` gives the controls in Tab order.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QMenu, QPushButton
from PySide6.QtWidgets import QSlider, QVBoxLayout, QWidget

from variety.Options import Options
from variety.qt.dialogs.folder_chooser import FolderButton, FolderChooser
from variety.qt.preferences import bindings
from variety.qt.preferences.sources import Sources, SourcesTable
from variety.Util import _

OPEN_FOLDER = "&Open Folder"
KEEP = ("Remove the source, keep the files", "Remove the sources, keep the files")
DELETE = ("Remove the source and delete the downloaded files",
          "Remove the sources and delete the downloaded files")
ADDED_IDS = ("text_size_system", "text_size_label", "text_size_percent", "text_size_value")
# the fixed entries of the add menu (upstream `:405-431`, `:641-655`): name, second line,
# source type, the title of the folder dialog
FIXED = (
    ("Images", "Add individual wallpaper images", Options.SourceType.IMAGE, None),
    ("Folders", "Searched recursively for up to 10000 images, shown in random order",
     Options.SourceType.FOLDER,
     "Add Folders - Only add the root folders, subfolders are searched recursively"),
    ("Sequential Albums (order by filename)",
     "Searched recursively for images, shown in sequence (by filename)",
     Options.SourceType.ALBUM_FILENAME,
     "Add Sequential Albums (ordered by filename). Subfolders are searched recursively."),
    ("Sequential Albums (order by date)",
     "Searched recursively for images, shown in sequence (by file date)",
     Options.SourceType.ALBUM_DATE,
     "Add Sequential Albums (ordered by date). Subfolders are searched recursively."))
UNITS = (("seconds", 1), ("minutes", 60), ("hours", 3600), ("days", 86400))  # `.ui:16-41`
INTERVAL_TIP = "Minimum interval is 5 seconds"
INTERNET_TIP = ("Turning off means Variety will not download new images or quotes from online "
                "sources, or initiate other internet connections.")


def build(dialog, page):
    body = page.body
    group = []  # the indented column under the last heading

    def heading(text, name):
        label = page.heading(_(text), name)
        group[:] = [page.indented()]
        return label

    def row():
        layout = QHBoxLayout()
        group[0].addLayout(layout)
        return layout

    def check(text, name, layout=None):
        return page.add(QCheckBox(_(text), body), name, group[0] if layout is None else layout)

    heading("General", "label4")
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
    # `.ui:251` `focus-out-event`: leaving the interval field posts the apply (upstream
    # `delayed_apply`)
    dialog.interval.editingFinished.connect(
        lambda: dialog.binder.post(bindings.FAST_MS))

    images = heading("Images", "label_images")
    frame = page.add(QWidget(body), "sources_scrolled_window", group[0])
    group[0].setStretchFactor(frame, 1)
    page.rows.setStretchFactor(group[0], 1)
    frame_rows = QVBoxLayout(frame)
    frame_rows.setContentsMargins(0, 0, 0, 0)
    view = SourcesTable(frame)
    frame_rows.addWidget(view)
    view.setAccessibleName(_("Images"))
    images.setBuddy(view)
    part = dialog.sources = dialog.parts["sources"] = Sources(dialog, view)
    box = page.add(QWidget(body), "buttonbox", group[0])
    buttons = QHBoxLayout(box)
    buttons.setContentsMargins(0, 0, 0, 0)

    def button(text, name, tip):
        widget = page.add(QPushButton(_(text), box), name, buttons)
        widget.setToolTip(_(tip))
        return widget

    dialog.add_button = button("&Add...", "add_button",
                               "Add images, folders or online image sources")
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

    # the add menu (upstream `build_add_button_menu`, `:402-472`): the name as the text and
    # upstream's second label line as the tooltip
    add_menu = QMenu(dialog.add_button)
    add_menu.setObjectName("add_menu")
    add_menu.setToolTipsVisible(True)
    entries = dialog.parts["add_menu_<name>"] = AddEntries()

    def entry(name, text, tip, slot):
        action = add_menu.addAction(text)
        action.setObjectName("add_menu_" + name)
        action.setToolTip(tip)
        action.triggered.connect(slot)
        return action

    for name, tip, kind, title in FIXED:
        if kind == Options.SourceType.IMAGE:
            entry(name, _(name), _(tip), lambda _checked=False: part.add_images())
        else:
            entry(name, _(name), _(tip), lambda _checked=False, kind=kind,
                  title=title: part.add_folders(kind, title))
    add_menu.addSeparator().setObjectName("add_menu_separator")
    for source in sorted(Options.CONFIGURABLE_IMAGE_SOURCES,
                         key=lambda s: s.get_source_name()):
        action = entry(source.get_source_name(), source.get_source_name(),
                       source.get_ui_short_description(),
                       lambda _checked=False, source=source: part.open_add_dialog(source))
        if source.needs_internet():
            entries.online.append(action)
    dialog.add_button.setMenu(add_menu)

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

    heading("Favorites", "label6")
    favorites_row = row()
    favorites_label = page.label(_("Copy favorite wallpapers to "), "label7", favorites_row)
    dialog.favorites = page.add(FolderButton(body), "favorites_folder_chooser", favorites_row)
    favorites_label.setBuddy(dialog.favorites)
    # `.ui:688`: the third widget of the row; upstream `on_favorites_changed`, `:1207-1212`
    error = page.label("", "error_favorites", favorites_row)
    error.setTextFormat(Qt.TextFormat.PlainText)
    dialog.parts["favorites_folder_chooser"] = FolderChooser(dialog.favorites, error=error)
    favorites_row.addStretch(1)


class AddEntries:
    """The dependent `add_menu_<name>` of `bindings.SENSITIVITY`: `dependents()` gives the
    add-menu entries of the sources that need the internet (`online`)."""

    def __init__(self):
        self.online = []

    def dependents(self):
        return list(self.online)


def tab_chain(dialog):
    return [dialog.autostart, dialog.size_system, dialog.size_percent, dialog.change_enabled,
            dialog.interval, dialog.unit, dialog.change_on_start, dialog.internet,
            dialog.sources.view, dialog.add_button, dialog.open_folder, dialog.edit_source,
            dialog.remove_sources, dialog.use_button, dialog.favorites]
