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

"""Welcome (DL-01, DL-03; upstream `variety/WelcomeDialog.py:22`,
`variety/data/ui/WelcomeDialog.ui`; `VarietyWindow.py:2414-2424` at `07dab4c`).

`WelcomeDialog()`: `title`, `message`, `image1` (the tray screenshot), `message2` (with the
donate link), `message3` and `continue_button` in `dialog-action_area1`. `Shell.show_welcome`
runs it modal; `continue_button` and the window's close button both end it.
"""

from PySide6.QtWidgets import QDialogButtonBox

from variety.qt.dialogs._parts import BaseDialog, heading, rich
from variety.Util import _

MESSAGE = (
    "Variety is an automatic wallpaper changer. It rotates your desktop wallpaper on a regular "
    "basis using local images or images downloaded from various online sources. It runs quietly "
    "in the background - to control it, click this icon in your system tray:")
MESSAGE2 = (
    "Variety is open-source software, created by Peter Levi, a software developer from Bulgaria. "
    "If you like it, please <a href=\"https://www.paypal.com/donate/?business=DHQUELMQRQW46&amp;"
    "no_recurring=0&amp;item_name=Variety+Wallpaper+Changer&amp;currency_code=EUR\">donate</a>.")
MESSAGE3 = "Now please take some time to set your preferences on the following screens."


class WelcomeDialog(BaseDialog):
    def __init__(self):
        super().__init__("welcome_dialog", _("Welcome to Variety!"))
        self.label(heading(_("Welcome to Variety!")), "title")
        self.label(rich(_(MESSAGE)), "message", wrap=True)
        self.picture("tray-screenshot.png", "image1")
        self.label(rich(_(MESSAGE2)), "message2", wrap=True)
        self.label(rich(_(MESSAGE3)), "message3", wrap=True)
        box = self.button_box("dialog-action_area1")
        button = box.addButton(_("Continue"), QDialogButtonBox.ButtonRole.AcceptRole)
        button.setObjectName("continue_button")
        box.accepted.connect(self.accept)
        button.setDefault(True)
        button.setFocus()
