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

"""Folder chooser (DL-08; upstream `variety/FolderChooser.py:27-89`).

`FolderChooser(button, on_change=None, error=None)` turns a button of a dialog into a folder
control: the
button shows a folder icon and `Util.collapseuser(folder)` with the folder as tooltip
(`:55-59`), and a click runs `browse()`. `browse()` asks
`_blocking.get_existing_directory(<the button's window>, "Choose a folder", <folder>)`, the
system's folder dialog (`:64-89`); the module name is read at the call, so a test replaces it
(DL-09). A path sets the folder and calls `on_change()` once; `""` (the user canceled)
changes nothing. The button's accessible name is "Choose a folder" and its accessible
description the folder. It is a part of a `part` row of the Preferences bindings:
`load(value)` sets the folder with `~` expanded, `save(current)` returns the folder
(`current` while none is set). `error` is an optional label of the
dialog: after a pick it reads "No write permissions" while `os.access(folder, os.W_OK)` is
False and is empty otherwise (upstream `variety/PreferencesVarietyDialog.py:1207-1212`);
`clear_error()` empties it (upstream `close`, `:927`). `access` is an optional
`os.access` mode: `save(current)` returns `current` while the folder fails
`os.access(folder, access)` (upstream `:1099-1100`, the slideshow folder with `os.R_OK`).

`FolderButton(parent=None)` is the push button of a chooser on a page
that scrolls. `set_path(text)` gives it the path to show: the button shows it whole while it
is wide enough and elided in the middle at any smaller width, at the call and at each
resize. `sizeHint()` is the hint of `HINT_CHARS` average characters and `minimumSizeHint()`
the hint of `MIN_CHARS`, whatever the path, so the folder changes the
width of no page and of no dialog; the tooltip holds the folder.
A button that was never given a size shows the whole path. `FolderChooser.set_folder` calls
`set_path` on a button that has it and `setText` on any other button.
"""

import logging
import os.path

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import QPushButton, QSizePolicy, QStyle, QStyleOptionButton

from variety.qt import _blocking
from variety.Util import Util, _

logger = logging.getLogger("variety")

ICON_GAP = 4  # the width `QPushButton.sizeHint` adds beside an icon
MIN_CHARS = 12  # the least text a `FolderButton` shows, in average character widths
HINT_CHARS = 40  # the text its size hint has room for, in average character widths


class FolderButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = ""
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Preferred)
        self.setSizePolicy(policy)

    def set_path(self, path):
        self._path = path
        self.updateGeometry()
        self._elide()

    def _hint(self, text_width):
        """The size of the button for a text `text_width` wide (`QPushButton.sizeHint`)."""
        option = QStyleOptionButton()
        self.initStyleOption(option)
        width, height = text_width, self.fontMetrics().height()
        if not option.icon.isNull():
            width += option.iconSize.width() + ICON_GAP
            height = max(height, option.iconSize.height())
        return self.style().sizeFromContents(QStyle.ContentsType.CT_PushButton, option,
                                             QSize(width, height), self)

    def _least(self):
        return MIN_CHARS * self.fontMetrics().averageCharWidth()

    def sizeHint(self):
        return self._hint(HINT_CHARS * self.fontMetrics().averageCharWidth())

    def minimumSizeHint(self):
        return self._hint(self._least())

    def _elide(self):
        metrics = self.fontMetrics()
        whole = metrics.horizontalAdvance(self._path)
        room = self.width() - (self._hint(whole).width() - whole)
        shown = self._path
        if self.testAttribute(Qt.WidgetAttribute.WA_Resized) and room < whole:
            shown = metrics.elidedText(self._path, Qt.TextElideMode.ElideMiddle, max(room, 0))
        shown = shown.replace("&", "&&")
        if shown != self.text():
            self.setText(shown)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.updateGeometry()
            self._elide()


class FolderChooser:
    def __init__(self, button, on_change=None, error=None, access=None):
        self.button = button
        self.on_change = on_change
        self.error = error
        self.access = access
        self.folder = None
        button.setIcon(button.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
        button.setAccessibleName(_("Choose a folder"))
        button.clicked.connect(self.browse)

    def get_folder(self):
        return self.folder

    def set_folder(self, folder):
        self.folder = os.path.normpath(folder)
        text = Util.collapseuser(self.folder)
        if hasattr(self.button, "set_path"):
            self.button.set_path(text)
        else:
            self.button.setText(text.replace("&", "&&"))
        self.button.setToolTip(self.folder)
        self.button.setAccessibleDescription(self.folder)

    def load(self, value):
        self.set_folder(os.path.expanduser(value))

    def save(self, current):
        if self.folder is None:
            return current
        if self.access is not None and not os.access(self.folder, self.access):
            return current
        return self.folder

    def set_sensitive(self, sensitive):
        self.button.setEnabled(sensitive)

    def browse(self, _checked=False):
        picked = _blocking.get_existing_directory(self.button.window(), _("Choose a folder"),
                                                  self.folder or "")
        if not picked:
            return
        self.set_folder(picked)
        try:
            if self.on_change:
                self.on_change()
        except Exception:
            logger.exception("Exception during FolderChooser on_change:")
        if self.error is not None:
            writable = os.access(self.folder, os.W_OK)
            self.error.setText("" if writable else _("No write permissions"))

    def clear_error(self):
        if self.error is not None:
            self.error.setText("")
