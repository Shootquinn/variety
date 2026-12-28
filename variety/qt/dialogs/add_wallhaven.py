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

"""Add Wallhaven (DL-01, DL-05; upstream `variety/AddWallhavenDialog.py:26-44`,
`variety/data/ui/AddWallhavenDialog.ui`).

`AddWallhavenDialog(api_key, scheduler, on_add, parent=None)`: Add Configurable with the API
key rows `wallhaven_separator`, `title1`, `wallhaven_nsfw_notice`, `apikey_instruction` (the
buddy of `apikey`) and `apikey`, which holds the stripped `api_key` at build. The key is
read from `apikey` on the GUI thread in the `btn_ok` slot and handed to the worker (upstream
reads the entry on the worker, `:35`). `validate` writes nothing.
`api_key` is the key passed in until a valid run commits, on the GUI thread, and the typed
key of that run after it; an error leaves it. The dialog holds no `Options` and writes no
file: its opener writes `api_key` on the GUI thread (upstream writes on the worker,
`:36-41`). The empty label after the entry
(`AddWallhavenDialog.ui:227`) is not built (waiver row `wallhaven_apikey_spacer_label`).
"""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QWidget

from variety.qt.dialogs._parts import heading, rich
from variety.qt.dialogs.add_configurable import AddConfigurableDialog
from variety.Util import _

TITLE = '<b><span size="x-large">Wallhaven API key</span></b>'
NOTICE = (
    "To fetch <b>NSFW</b> images, you can provide your own "
    "<a href='https://wallhaven.cc/settings/account'>Wallhaven API key</a>. You need a free "
    "Wallhaven account, log in, go to "
    "<a href='https://wallhaven.cc/settings/account'>Account Settings</a>, find it under "
    "<b>API Key</b>. Without an API key, even if your search shows NSFW images in the browser, "
    "Variety will not be able to fetch them. Even with an API key, in order to fetch <b>NSFW</b> "
    "images, you need to provide a full search URL, not just keywords. \n\n"
    "<b>Note: This is a global setting which affects all Wallhaven sources</b>")


class AddWallhavenDialog(AddConfigurableDialog):
    def __init__(self, api_key, scheduler, on_add, parent=None):
        super().__init__(scheduler, on_add, parent, "add_wallhaven_dialog")
        self.api_key = (api_key or "").strip()
        self._typed = ""
        line = self.add(QFrame(self.body), "wallhaven_separator", self.extra)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Plain)
        self.label(heading(_(TITLE)), "title1", layout=self.extra)
        notice = self.label(rich(_(NOTICE)), "wallhaven_nsfw_notice", wrap=True,
                            layout=self.extra)
        row = QHBoxLayout()
        self.extra.addLayout(row)
        label = self.add(QLabel(_("API Key:"), self.body), "apikey_instruction", row)
        self.apikey = self.add(QLineEdit(self.body), "apikey", row, stretch=1)
        label.setBuddy(self.apikey)
        self.apikey.setText(self.api_key)
        for first, second in ((self.query, notice), (notice, self.apikey),
                              (self.apikey, self.btn_ok)):
            QWidget.setTabOrder(first, second)

    def on_btn_ok_clicked(self, _checked=False):
        self._typed = self.apikey.text().strip()
        super().on_btn_ok_clicked()

    def validate(self, query):
        return self.source.validate(query, api_key=self._typed)

    def commit(self, final_query):
        self.api_key = self._typed
        super().commit(final_query)
