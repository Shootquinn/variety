"""Fixture dialog for CS-01, CS-02, CS-04 (TP-6.4b; the About dialog replaces it at 7.1).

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
