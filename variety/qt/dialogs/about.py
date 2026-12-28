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

"""About (DL-01, DL-02; upstream `variety/AboutVarietyDialog.py:25`,
`variety_lib/AboutDialog.py:24`, `variety/data/ui/AboutVarietyDialog.ui:12-18`, `:31-32`).

`AboutDialog()`: the logo, the program name, the version of `varietyconfig.get_version()`,
the comments, the website link, the copyright, the GTK `gpl-3-0` license line with its link
(`about_license_label`; GTK shows this line for `license-type`, never the `.ui` `license`
text, and no License or Credits button: `gtkaboutdialog.c:2466-2515`, `:720` at `gtk-3-24`)
and one Close button (`about_close`) in `dialog-action_area1`. Close and Esc hide it; the
`Shell` keeps the one instance (`Shell._open_once`). Non-modal.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialogButtonBox

from variety.qt.dialogs._parts import BaseDialog, heading
from variety.Util import _
from variety_lib import varietyconfig

WEBSITE = "https://github.com/varietywalls/variety"
LICENSE_URL = "https://www.gnu.org/licenses/gpl-3.0.html"
COPYRIGHT = "Copyright (c) 2012-2026, Peter Levi, James Lu & Variety contributors"


class AboutDialog(BaseDialog):
    def __init__(self):
        super().__init__("about_variety_dialog", _("About Variety"))
        center = Qt.AlignmentFlag.AlignHCenter
        self.picture("variety128.png")
        for text in (heading("Variety"), varietyconfig.get_version(),
                     _("An automatic wallpaper changer, downloader and manager.")):
            self.label(text).setAlignment(center)
        self.label('<a href="%s">%s</a>' % (WEBSITE, _(WEBSITE)), wrap=False).setAlignment(center)
        copyright_label = self.label(_(COPYRIGHT))
        copyright_label.setTextFormat(Qt.TextFormat.PlainText)
        copyright_label.setAlignment(center)
        terms = _("This program comes with absolutely no warranty. See the %s for details.") % (
            '<a href="%s">%s</a>' % (
                LICENSE_URL, _("GNU General Public License, version 3 or later")))
        self.label(terms, "about_license_label", wrap=True).setAlignment(center)
        box = self.button_box("dialog-action_area1")
        close = box.addButton(QDialogButtonBox.StandardButton.Close)
        close.setObjectName("about_close")
        box.rejected.connect(self.reject)
        close.setDefault(True)
        close.setFocus()
