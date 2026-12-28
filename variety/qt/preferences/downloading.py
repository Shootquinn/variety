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

"""The Downloading page of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:2675-2922`; upstream
`variety/PreferencesVarietyDialog.py:147-150` load, `:981-988` apply, `:1214-1219` the
folder's error text, `:1221-1224` the clipboard state, `:76-78` the folder chooser).

`build(dialog, page)` fills the `Page` `fetch_box`; the controls under each heading sit in a
`page.indented()` column:
- `label12`: `label15` with `fetched_folder_chooser`, a `FolderButton` under a
  `FolderChooser` (the part of that id; it writes a folder only while
  `os.access(folder, os.W_OK)`), and `error_fetched`, the chooser's `error` label;
- `label16`: `label17`, the text on the drop target;
- `label18`: `clipboard_enabled`, `clipboard_use_whitelist` (enabled with
  `clipboard_enabled`, the `SENSITIVITY` row of upstream `:1222`) and `clipboard_hosts`, a
  `QPlainTextEdit` that scrolls itself (`hosts_scrolled_window` has a waiver row), one
  host a line. Tab leaves it (`tabChangesFocus`). It stays enabled in every state
  (upstream `:1223`). A change of its text posts no apply; `FocusOut` posts one
  (`.ui:2899`), through `LeaveWatch`.
"""

import os

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPlainTextEdit

from variety.qt.dialogs.folder_chooser import FolderButton, FolderChooser
from variety.qt.preferences import bindings
from variety.Util import _

DROP = ("Variety's icon in the launcher serves as a drop target. Drop any image URL or file "
        "on it and it will be saved to your fetch folder. You can then press Next to see it "
        "on your desktop.\nTo show the icon in the launcher choose About or Preferences. You "
        "may wish to lock it there for easy drag-and-drop access.")
WHITELIST = "But fetch only when the URL host is one of these:"


class LeaveWatch(QObject):
    """Calls `on_leave()` at each `FocusOut` of the widget it is a child of."""

    def __init__(self, widget, on_leave):
        super().__init__(widget)
        self.on_leave = on_leave
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.FocusOut:
            self.on_leave()
        return False


def build(dialog, page):
    body = page.body

    page.heading(_("Fetch folder"), "label12")
    folder_row = QHBoxLayout()
    page.indented().addLayout(folder_row)
    label = page.label(_("Save manually downloaded wallpapers to "), "label15", folder_row)
    button = page.add(FolderButton(body), "fetched_folder_chooser", folder_row)
    label.setBuddy(button)
    error = page.label("", "error_fetched", folder_row)
    error.setTextFormat(Qt.TextFormat.PlainText)
    dialog.parts["fetched_folder_chooser"] = FolderChooser(button, error=error,
                                                           access=os.W_OK)
    button.setAccessibleName("%s: %s" % (label.text().strip(), button.accessibleName()))
    folder_row.addStretch(1)

    page.heading(_("Drag and drop"), "label16")
    page.label(_(DROP), "label17", page.indented(), wrap=True)

    page.heading(_("Clipboard monitoring"), "label18")
    column = page.indented()
    page.add(QCheckBox(_("Monitor clipboard for image URLs and fetch them"), body),
             "clipboard_enabled", column)
    page.add(QCheckBox(_(WHITELIST), body), "clipboard_use_whitelist", column)
    hosts = page.add(QPlainTextEdit(body), "clipboard_hosts", column)
    hosts.setTabChangesFocus(True)
    hosts.setAccessibleName(_(WHITELIST).rstrip(":"))
    LeaveWatch(hosts, lambda: dialog.binder.changed(bindings.HOSTS_ROW))
    page.end()
