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

"""Fixture dialog for CS-01, CS-02, CS-04.

`build(state)` → a 320 × 160 `QDialog` (`about_stub`) for `state` "defaults" or "all_on":
`lbl_title`, `chk_option` (checked in `all_on`), `btn_extra` (enabled in `all_on`), `lbl_note`,
`btn_close`. `VISIBLE` lists the child `objectName`s a sidecar must hold.
"""

from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QPushButton, QVBoxLayout

SIZE = (320, 160)
VISIBLE = ["lbl_title", "chk_option", "btn_extra", "lbl_note", "btn_close"]
TEXT = {"lbl_title": "Variety fixture", "chk_option": "&Enable option", "btn_extra": "Extra",
        "lbl_note": "Note", "btn_close": "Close"}


def build(state):
    if state not in ("defaults", "all_on"):
        raise ValueError(state)
    on = state == "all_on"
    dialog = QDialog()
    dialog.setObjectName("about_stub")
    dialog.setFixedSize(*SIZE)
    layout = QVBoxLayout(dialog)
    for name, cls in (("lbl_title", QLabel), ("chk_option", QCheckBox),
                      ("btn_extra", QPushButton), ("lbl_note", QLabel),
                      ("btn_close", QPushButton)):
        widget = cls(TEXT[name], dialog)
        widget.setObjectName(name)
        layout.addWidget(widget)
    dialog.findChild(QCheckBox, "chk_option").setChecked(on)
    dialog.findChild(QPushButton, "btn_extra").setEnabled(on)
    return dialog
