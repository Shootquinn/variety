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

"""The sources table of the General page (
`variety/data/ui/PreferencesVarietyDialog.ui:105-116` `sources_model`, `:430` `sources`;
upstream `variety/PreferencesVarietyDialog.py:289-295` load, `:510-541` toggle and the
refresher rule, `:669-705` `add_sources`, `:707-715` focus, `:717-735` remove, `:737-785` edit,
open folder and use, `:835-839` the row forms, `:890-896`, `:919-924` the add dialogs,
`:966-976` the write).

- `SourcesModel`: three columns (Enabled, Type, Location) over `rows`, one `[enabled, type,
  location]` per source, the location as the file holds it. Column 0 carries the flag as
  `CheckStateRole` and "Enabled: <location text>" as `AccessibleTextRole`; column 2 shows
  `Texts.SOURCES[type][1]` for a type of `Texts.SOURCES`. `setData` with `CheckStateRole` is
  the user's click on a check cell: it sets the flag and calls `on_toggle(row)`.
- `SourcesTable(parent)`: the `QTableView` `sources` over a `SourcesModel`; whole rows are
  selected, several at a time; Tab leaves the view. Its least height is the header, three
  rows of the default section size and the frame. The header does not highlight the
  sections of a selection.
- `SourcesDelegate(view)`: the view's delegate. Its size hint is the base hint widened by
  `HINT_MARGINS` × (`PM_FocusFrameHMargin` + 1). The header
  sizes a column from that hint, and the `windows11` style paints a cell's text in less
  than the base hint: with the native style plugin at scales 1.0, 1.5, 2.0, 3.0 and text
  size 2.25, "favorites" is cut in a column of 52 px at hint 51 px, a shortfall of 6 px at
  each point with `PM_FocusFrameHMargin` 2, so `HINT_MARGINS` is 2.
- `Sources(dialog, view)`: the part of the `sources` row of `bindings.TABLE` and the
  controller `sources` of `bindings.SENSITIVITY`.
  `load(sources)` shows the entries whose type is in
  `Options.get_all_supported_source_types()`, keeps the others in `kept` and clears the
  selection; `save(current)` returns the rows in table order, a `Texts.SOURCES` type with
  `Texts.SOURCES[type][0]`, then `kept`. `on_change` (set by `Binder.connect`) is called at a
  user change of a check cell, a row added, a row removed and a location edited. `state()`
  gives `State(selected, enabled, types)`: the selected row numbers, the enabled row
  numbers, the types of the selected rows; `on_state` (set by `Binder.connect`) and
  `on_selection` (set by the page) are called when it may have changed.
  `use()`, `open_folder()`, `remove(delete_files)`, `edit(row)`, `edit_selected()`,
  `add(type, locations) -> int` and `focus(source)` are the upstream handlers.
  `open_add_dialog(source, row=None)` opens `AddWallhavenDialog` (type `wallhaven`) or
  `AddConfigurableDialog` with the Preferences dialog as parent, window-modal (`open()`),
  and destroys it when it ends. A valid run adds the source, or writes the final query to
  the edited row. After a valid Wallhaven run the key goes to
  `Binder.write("wallhaven_api_key", key)` on the GUI thread.
  `add_images()` and `add_folders(type, title)` (upstream `:600-667`) ask
  `_blocking.get_open_file_names` and `_blocking.get_existing_directory` with the
  Preferences dialog as parent and add the picked images, or the picked folder.

  Thumbnail preview (upstream `:818-824`, `:841-887`): a selection change
  cancels the pending preview handle and, with a row selected, posts one through
  `shell.scheduler.call_later(PREVIEW_MS, ...)`; the handle calls
  `shell.thumbs_preview(<selected rows>, focused_image)`. `focus(source, image)` sets
  `focused_image`, the file the next preview shows first. `cancel_preview()` cancels the
  handle (Preferences close, `PreferencesDialog.shutdown`). `listing(rows)` gives
  `(images, folders, order)` for table rows: the `Shell` calls it with
  the enabled rows for the Wallpaper Selector and with the selected rows for the preview.

Difference from upstream: `open_folder()` calls `platform.open_path` (upstream runs `xdg-open`).
Difference from upstream: a preview still pending when Preferences closes is canceled (upstream
lets its 0.3 s timer show the window after the close).
"""

import collections
import logging
import os

from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, QSize, Qt
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QStyle, QStyledItemDelegate,
                               QTableView)

from variety import Texts
from variety.core import thumbs as core_thumbs
from variety.Options import Options
from variety.qt import _blocking
from variety.qt.dialogs.add_configurable import AddConfigurableDialog
from variety.qt.dialogs.add_wallhaven import AddWallhavenDialog
from variety.Util import Util, _

logger = logging.getLogger("variety")

HEADERS = ("Enabled", "Type", "Location")
REFRESHER = ("Using this source requires wallpaper changing enabled at intervals of %d minutes "
             "or less. Settings were adjusted automatically.")
IMAGE_FILTER = "Images (*.jpg *.jpeg *.png *.bmp *.tiff *.svg)"
State = collections.namedtuple("State", "selected enabled types")
HINT_MARGINS = 2
PREVIEW_MS = 300  # a selection shows its thumbnails this long after (upstream `:823`)


def shown(kind, location):
    """The text of the Location column (upstream `source_to_model_row`, `:837-839`)."""
    return Texts.SOURCES[kind][1] if kind in Texts.SOURCES else location


class SourcesModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []
        self.on_toggle = None

    # ---- the Qt model -------------------------------------------------------------------------

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return _(HEADERS[section])
        return super().headerData(section, orientation, role)

    def flags(self, index):
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        enabled, kind, location = self.rows[index.row()]
        if index.column() == 0:
            if role == Qt.ItemDataRole.CheckStateRole:
                return Qt.CheckState.Checked if enabled else Qt.CheckState.Unchecked
            if role == Qt.ItemDataRole.AccessibleTextRole:
                return _("Enabled: {}").format(shown(kind, location))
        elif role == Qt.ItemDataRole.DisplayRole:
            return kind if index.column() == 1 else shown(kind, location)
        return None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if not index.isValid() or index.column() != 0 or role != Qt.ItemDataRole.CheckStateRole:
            return False
        self.set_enabled(index.row(), Qt.CheckState(value) == Qt.CheckState.Checked)
        if self.on_toggle is not None:
            self.on_toggle(index.row())
        return True

    # ---- changes made by the code -------------------------------------------------------------

    def reset(self, rows):
        self.beginResetModel()
        self.rows = [list(row) for row in rows]
        self.endResetModel()

    def set_enabled(self, row, enabled):
        if self.rows[row][0] != bool(enabled):
            self.rows[row][0] = bool(enabled)
            self.dataChanged.emit(self.index(row, 0), self.index(row, 0))

    def set_location(self, row, location):
        self.rows[row][2] = location
        self.dataChanged.emit(self.index(row, 0), self.index(row, 2))

    def append(self, enabled, kind, location):
        row = len(self.rows)
        self.beginInsertRows(QModelIndex(), row, row)
        self.rows.append([bool(enabled), kind, location])
        self.endInsertRows()
        return row

    def remove(self, row):
        self.beginRemoveRows(QModelIndex(), row, row)
        del self.rows[row]
        self.endRemoveRows()


class SourcesDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        # the base hint and HINT_MARGINS text margins of the view's style
        hint = super().sizeHint(option, index)
        view = self.parent()
        margin = view.style().pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, option,
                                          view) + 1
        return QSize(hint.width() + HINT_MARGINS * margin, hint.height())


class SourcesTable(QTableView):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("sources")
        self.setModel(SourcesModel(self))
        self.setItemDelegate(SourcesDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTabKeyNavigation(False)
        self.verticalHeader().hide()
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        header.setHighlightSections(False)

    def minimumSizeHint(self):
        # never lower than the header and three rows
        hint = super().minimumSizeHint()
        rows = 3 * self.verticalHeader().defaultSectionSize()
        return QSize(hint.width(), self.horizontalHeader().sizeHint().height() + rows
                     + 2 * self.frameWidth())


class Sources:
    def __init__(self, dialog, view):
        self.dialog = dialog
        self.view = view
        self.model = view.model()
        self.kept = []
        self.on_change = None
        self.on_state = None
        self.on_selection = None
        self.model.on_toggle = self._toggled
        self.focused_image = None
        self._preview = None
        view.selectionModel().selectionChanged.connect(self._state_changed)
        view.selectionModel().selectionChanged.connect(self._selection_changed)
        view.doubleClicked.connect(lambda index: self.edit(index.row()))

    # ---- the part -----------------------------------------------------------------------------

    def load(self, sources):
        supported = Options.get_all_supported_source_types()
        self.kept = [list(s) for s in sources if s[1] not in supported]
        self.view.clearSelection()
        self.model.reset(s for s in sources if s[1] in supported)
        self._state_changed()

    def save(self, _current):
        return ([self.source(row) for row in range(len(self.model.rows))]
                + [list(s) for s in self.kept])

    def source(self, row):
        """The row as `Options.sources` holds it (upstream `model_row_to_source`, `:835`)."""
        enabled, kind, location = self.model.rows[row]
        return [enabled, kind, Texts.SOURCES[kind][0] if kind in Texts.SOURCES else location]

    def listing(self, rows):
        """`(images, folders, order)` for the rows `rows`: the locations of the image rows,
        the folder of each other row that has one, and the order of the folder images
        (upstream `:841-870`; `VarietyWindow.py:812-822`)."""
        images, folders = [], []
        for row in rows:
            source = self.source(row)
            if source[1] == Options.SourceType.IMAGE:
                images.append(source[2])
            else:
                folder = self.dialog.shell.facade.get_folder_of_source(source)
                if folder:
                    folders.append(folder)
        return images, folders, core_thumbs.source_order(self.model.rows[row][1] for row in rows)

    def state(self):
        selected = self.selected()
        return State(selected,
                     [row for row, source in enumerate(self.model.rows) if source[0]],
                     [self.model.rows[row][1] for row in selected])

    def selected(self):
        return sorted({index.row() for index in self.view.selectionModel().selectedIndexes()})

    def select(self, row):
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        index = self.model.index(row, 0)
        self.view.selectionModel().select(index, flags)
        self.view.scrollTo(index)

    def _changed(self):
        if self.on_change is not None:
            self.on_change()

    def _state_changed(self, *_args):
        for call in (self.on_state, self.on_selection):
            if call is not None:
                call()

    # ---- the thumbnail preview (upstream `:818-824`, `:841-887`) ------------------------------

    def _selection_changed(self, *_args):
        self.cancel_preview()
        if self.selected():
            self._preview = self.dialog.shell.scheduler.call_later(PREVIEW_MS,
                                                                   self._show_preview)

    def _show_preview(self):
        self._preview = None
        rows = self.selected()
        if rows:
            first, self.focused_image = self.focused_image, None
            self.dialog.shell.thumbs_preview(rows, first)

    def cancel_preview(self):
        if self._preview is not None:
            self.dialog.shell.scheduler.cancel(self._preview)
            self._preview = None

    # ---- the check cells ----------------------------------------------------------------------

    def _toggled(self, row):
        self._changed()
        self._state_changed()
        self._refresher(row)

    def _refresher(self, row):
        """An enabled row of a refresher downloader's type needs the wallpaper changed at
        the refresher's interval or less (upstream `:515-541`)."""
        enabled, kind, _location = self.model.rows[row]
        refreshers = [d for d in Options.SIMPLE_DOWNLOADERS
                      if d.get_source_type() == kind and d.is_refresher()]
        if not enabled or not refreshers:
            return
        seconds = refreshers[0].get_refresh_interval_seconds()
        binder, updated = self.dialog.binder, False
        if not binder.held("change_enabled"):
            self.dialog.find("change_enabled").setChecked(True)
            updated = True
        interval = binder.held("change_interval")
        if interval is not None and interval > seconds:
            binder.show("change_interval", seconds)
            self._changed()
            updated = True
        if updated:
            self.dialog.shell.facade.show_notification(
                refreshers[0].get_description(), _(REFRESHER) % int(seconds / 60))

    def use(self):
        """The selected rows become the enabled rows (upstream `:762-771`)."""
        selected = set(self.selected())
        for row in range(len(self.model.rows)):
            self.model.set_enabled(row, row in selected)
        self._changed()
        self._state_changed()
        for row in range(len(self.model.rows)):
            self._refresher(row)

    # ---- the buttons --------------------------------------------------------------------------

    def open_folder(self):
        selected = self.selected()
        if len(selected) != 1:
            return
        _enabled, kind, location = self.model.rows[selected[0]]
        shell = self.dialog.shell
        if kind in Options.SourceType.LOCAL_PATH_TYPES:
            path = os.path.realpath(location)
        elif kind == Options.SourceType.FAVORITES:
            path = shell.facade.options.favorites_folder
        elif kind == Options.SourceType.FETCHED:
            path = shell.facade.options.fetched_folder
        else:
            path = shell.facade.get_folder_of_source(self.source(selected[0]))
        if not path:
            return
        try:
            shell.platform.open_path(path)
        except (OSError, ValueError) as e:
            logger.warning("preferences: could not open %s: %s: %s", path, type(e).__name__, e)

    def remove(self, delete_files=False):
        selected = self.selected()
        if delete_files:
            for row in selected:
                if self.model.rows[row][1] in Options.get_editable_source_types():
                    self.dialog.shell.facade.delete_files_of_source(self.source(row))
        removable = Options.get_removable_source_types()
        gone = [row for row in selected if self.model.rows[row][1] in removable]
        for row in reversed(gone):
            self.model.remove(row)
        if gone:
            self._changed()
        self._state_changed()

    def edit_selected(self):
        selected = self.selected()
        if len(selected) == 1:
            self.edit(selected[0])

    def edit(self, row):
        kind = self.model.rows[row][1]
        if (kind in Options.get_editable_source_types()
                and kind in Options.CONFIGURABLE_IMAGE_SOURCES_MAP):
            self.open_add_dialog(Options.CONFIGURABLE_IMAGE_SOURCES_MAP[kind], row)

    def open_add_dialog(self, source, row=None):
        dialog, shell = self.dialog, self.dialog.shell
        edited = None if row is None else list(self.model.rows[row])

        def on_add(kind, final_query, edited_row):
            if edited_row is None:
                self.add(kind, [final_query])
                return
            rows = [r for r, held in enumerate(self.model.rows) if held[1:] == edited_row[1:]]
            if not rows:
                logger.warning("preferences: the edited source %r is no longer listed",
                               edited_row[1:])
                return
            self.model.set_location(row if row in rows else rows[0], final_query)
            self._changed()

        if source.get_source_type() == Options.SourceType.WALLHAVEN:
            key = getattr(shell.facade.options, "wallhaven_api_key", "")
            child = AddWallhavenDialog(key, shell.scheduler, on_add, dialog)
            child.accepted.connect(
                lambda: dialog.binder.write("wallhaven_api_key", child.api_key))
        else:
            child = AddConfigurableDialog(shell.scheduler, on_add, dialog)
        child.set_source(source)
        if edited is not None:
            child.set_edited_row(edited)
        child.finished.connect(lambda _code=0: child.deleteLater())
        child.open()

    def add_images(self):
        """Upstream `add_images` (`:600-629`): the picked files that are images are added."""
        picked = _blocking.get_open_file_names(self.dialog, _("Add Images"), "", IMAGE_FILTER)
        images = [f for f in picked if Util.is_image(f) and os.path.isfile(f)]
        if images:
            self.add(Options.SourceType.IMAGE, images)

    def add_folders(self, kind, title):
        """Upstream `add_folders` (`:631-667`) for Folders and the two album entries. The Qt
        folder dialog gives one folder."""
        folder = _blocking.get_existing_directory(self.dialog, _(title), "")
        if folder and os.path.isdir(folder):
            self.add(kind, [folder])

    # ---- members the dialog forwards to -------------------------------------------------------

    def add(self, kind, locations):
        """Upstream `add_sources` (`:669-705`): a location already listed for the type is
        enabled and selected, a new one is appended enabled and selected. Returns the
        number of new rows."""
        self.view.clearSelection()
        local = kind in Options.SourceType.LOCAL_PATH_TYPES
        existing = {}
        for row, (_enabled, held_kind, location) in enumerate(self.model.rows):
            if held_kind == kind:
                existing[os.path.normpath(location) if local else self.source(row)[2]] = row
        added, changed = 0, False
        for location in locations:
            if local:
                location = os.path.normpath(location)
            elif kind not in Options.get_editable_source_types():
                # a type with one fixed entry: the listed entry is used, no second one is added
                location = next(iter(existing), Texts.SOURCES.get(kind, (location,))[0])
            if location in existing:
                row = existing[location]
                if not self.model.rows[row][0]:
                    self.model.set_enabled(row, True)
                    changed = True
            else:
                row = existing[location] = self.model.append(True, kind, location)
                added += 1
                changed = True
            self.select(row)
        if changed:
            self._changed()
        self._state_changed()
        return added

    def focus(self, source, image=None):
        """The row whose type and location are the source's is the selection, and `image`
        comes first in its preview (upstream `focus_source_and_image`, `:707-715`)."""
        self.view.clearSelection()
        for row in range(len(self.model.rows)):
            if self.source(row)[1:] == list(source[1:]):
                self.focused_image = image
                self.select(row)
                break
        self._state_changed()
