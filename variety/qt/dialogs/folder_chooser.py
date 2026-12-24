"""Folder chooser (TP-7.1d DL-08; upstream `variety/FolderChooser.py:27-89`).

`FolderChooser(button, on_change=None)` turns a button of a dialog into a folder control: the
button shows a folder icon and `Util.collapseuser(folder)` with the folder as tooltip
(`:55-59`), and a click runs `browse()`. `browse()` asks
`_blocking.get_existing_directory(<the button's window>, "Choose a folder", <folder>)`, the
system's folder dialog (`:64-89`); the module name is read at the call, so a test replaces it
(DL-09). A path sets the folder and calls `on_change()` once; `""` (the user canceled)
changes nothing. The button's accessible name is "Choose a folder" and its accessible
description the folder. It is a part of a `part` row of the Preferences bindings (review S14
FIX-66): `load(value)` sets the folder with `~` expanded, `save(current)` returns the folder
(`current` while none is set).
"""

import logging
import os.path

from PySide6.QtWidgets import QStyle

from variety.qt import _blocking
from variety.Util import Util, _

logger = logging.getLogger("variety")


class FolderChooser:
    def __init__(self, button, on_change=None):
        self.button = button
        self.on_change = on_change
        self.folder = None
        button.setIcon(button.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
        button.setAccessibleName(_("Choose a folder"))
        button.clicked.connect(self.browse)

    def get_folder(self):
        return self.folder

    def set_folder(self, folder):
        self.folder = os.path.normpath(folder)
        self.button.setText(Util.collapseuser(self.folder).replace("&", "&&"))
        self.button.setToolTip(self.folder)
        self.button.setAccessibleDescription(self.folder)

    def load(self, value):
        self.set_folder(os.path.expanduser(value))

    def save(self, current):
        return current if self.folder is None else self.folder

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
