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

"""Privacy Notice (DL-01, DL-03; upstream `variety/PrivacyNoticeDialog.py:22`,
`variety/data/ui/PrivacyNoticeDialog.ui`; `VarietyWindow.py:2426-2443` at `07dab4c`).

`PrivacyNoticeDialog()`: `title`, `image`, `maintext` (two links), the row
`privacy_internet_label` + `internet_enabled` (the GtkSwitch as a `QCheckBox`;
checked at build, `PrivacyNoticeDialog.ui:144-151`; the label is its buddy) and, in
`action-area`, `accept_button` (the default button, focused) and `reject_button`.
`Shell.ask_privacy` runs it modal and reads `internet_enabled`; `reject_button`, Esc and the
window's close button all reject.
"""

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialogButtonBox, QHBoxLayout, QLabel

from variety.qt.dialogs._parts import BaseDialog, heading, rich
from variety.Util import _

TITLE = '<span font="15" weight="bold">Privacy Notice</span>'
MAINTEXT = (
    "Before we start, here are some things you need to be aware of and agree to:\n\n"
    "<b>Variety is an open-source application, provided as is, without any warranties</b>. By "
    "using it, you agree to the terms and conditions of the "
    "<a href=\"https://www.gnu.org/licenses/gpl-3.0.en.html\">GNU GPLv3 license</a> under which "
    "it is distributed.  \n\n"
    "<b>Variety is an internet-connected application.</b> With default settings, Variety "
    "downloads images from the internet. Web servers it downloads from may collect information "
    "about your device, like IP address. Variety does not send any personally identifiable "
    "information. By using Variety, you accept its use of internet connectivity. <b>Note that "
    "all internet connectivity can be disabled.</b> \n\n"
    "<b>Variety fetches and applies rate limiting settings defined by the development team.</b> "
    "This may affect the rate at which it downloads new images, but it helps ensure Variety can "
    "work regardless of how many people are running it. These settings will be downloaded from "
    "gist.github.com where we host them.\n\n"
    "<b>Some image sources require us to track additional information when enabled.</b> For "
    "example the terms of "
    "<a href=\"https://help.unsplash.com/en/articles/2511245-unsplash-api-guidelines\">Unsplash"
    "</a> require us to track and report when users download and view images from Unsplash.")
INTERNET = "<b>Use Internet Access:</b>\n<i>Can be changed later in Preferences</i>"
_TAG = re.compile(r"<[^>]+>")


def _plain(text):
    return _TAG.sub("", text)


INTERNET_TIP = (
    "Enabling internet access is highly recommended. Without it, many of the functions Variety "
    "provides are disabled. \n\nYou can change this setting later in Preferences.")


class PrivacyNoticeDialog(BaseDialog):
    def __init__(self):
        super().__init__("PrivacyNoticeDialog", _("Variety - Privacy Notice"))
        center = Qt.AlignmentFlag.AlignHCenter
        self.label(heading(_(TITLE)), "title").setAlignment(center)
        self.picture("vrty-cloud.png", "image")
        self.label(rich(_(MAINTEXT)), "maintext", wrap=True)
        row = QHBoxLayout()
        self.rows.addLayout(row)
        row.addStretch(1)
        label = self.add(QLabel(rich(_(INTERNET)), self.body), "privacy_internet_label", row)
        self.internet_enabled = self.add(QCheckBox(self.body), "internet_enabled", row)
        self.internet_enabled.setChecked(True)
        self.internet_enabled.setToolTip(_(INTERNET_TIP))
        self.internet_enabled.setAccessibleName(_plain(_(INTERNET).split("\n")[0]).rstrip(":"))
        label.setBuddy(self.internet_enabled)
        row.addStretch(1)
        box = self.button_box("action-area")
        accept = box.addButton(_("Accept and Continue"), QDialogButtonBox.ButtonRole.AcceptRole)
        accept.setObjectName("accept_button")
        reject = box.addButton(_("Reject and Quit"), QDialogButtonBox.ButtonRole.RejectRole)
        reject.setObjectName("reject_button")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        accept.setDefault(True)
        accept.setFocus()
