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

"""Edit Favorite Operations (DL-01, DL-07; upstream
`variety/EditFavoriteOperationsDialog.py:62-64`,
`variety/data/ui/EditFavoriteOperationsDialog.ui`).

`EditFavoriteOperationsDialog(text, parent=None)`: `label1`, `label2` (the buddy of `text`),
`text` (the GtkTextView as a `QPlainTextEdit` holding `text`; Tab leaves it), `label3` and,
in `dialog-action_area1`, `reset` (writes `RESET_TEXT`), `btn_ok` and `btn_cancel` (the two
are attributes of the dialog too).
`result_text()` is the edited text once the dialog was accepted, else None. The
GtkScrolledWindow around the text view is not built: a `QPlainTextEdit` scrolls itself
(waiver row `scrolled_window`).
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit

from variety.qt.dialogs._parts import BaseDialog, bold
from variety.Util import _

RESET_TEXT = "Downloaded:Copy\nFetched:Move\nOthers:Copy"
LABEL2 = ("Select whether your prefer 'Copy to Favorites' or 'Move to Favorites' in the menu "
          "depending on the image location:")
LABEL3 = (
    "Please enter one entry per line, each entry in the form <Folder>:<Copy, Move or Both>, "
    "where Folder can be Downloaded, Fetched, Others or a specific folder path.\n"
    "Order is important. When an image is shown, the first folder in this list which contains "
    "the image will determine which operations will be shown in Variety's menu. 'Others' "
    "matches any file and should be last in the list.\n\n"
    "Example:\n\tDownloaded:Copy\n\tFetched:Move\n\t/pics/RandomImages:Move\n"
    "\t/pics/OrganizedAlbums:Copy\n\tOthers:Both")


class EditFavoriteOperationsDialog(BaseDialog):
    def __init__(self, text, parent=None):
        title = _("Copy to Favorites vs. Move to Favorites")
        super().__init__("edit_favorite_operations_dialog", title, parent)
        bold(self.label(title, "label1"))
        label2 = self.label(_(LABEL2), "label2", wrap=True)
        self.text = self.add(QPlainTextEdit(self.body), "text")
        self.text.setPlainText(text)
        self.text.setTabChangesFocus(True)
        self.text.setAccessibleName(title)
        label2.setBuddy(self.text)
        label3 = self.label(_(LABEL3), "label3", wrap=True)
        for label in (label2, label3):
            label.setTextFormat(Qt.TextFormat.PlainText)
        box = self.button_box("dialog-action_area1")
        reset = box.addButton(_("Reset to Default"), QDialogButtonBox.ButtonRole.ResetRole)
        reset.setObjectName("reset")
        ok = self.btn_ok = box.addButton(QDialogButtonBox.StandardButton.Ok)
        ok.setObjectName("btn_ok")
        cancel = self.btn_cancel = box.addButton(QDialogButtonBox.StandardButton.Cancel)
        cancel.setObjectName("btn_cancel")
        reset.clicked.connect(self.on_reset_clicked)
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        self.text.setFocus()

    def on_reset_clicked(self, _checked=False):
        self.text.setPlainText(RESET_TEXT)

    def result_text(self):
        if self.result() == QDialog.DialogCode.Accepted:
            return self.text.toPlainText()
        return None
