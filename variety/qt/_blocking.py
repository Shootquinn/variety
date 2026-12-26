"""Blocking calls of the Qt shell (TP-7.1a; TP-7.1d DL-09; phase 3 plan harness rule 16).

Production reaches every call that spins a nested event loop through this module, by the
module name read at the call (`_blocking.get_existing_directory(...)`; never `from
variety.qt._blocking import ...`), so a test replaces the name here or drives the dialog by
timer. This is the only module under `variety/qt/` that calls `QFileDialog.get*`,
`QColorDialog.getColor`, `QFontDialog.getFont`, `QInputDialog.get*`, a `QMessageBox` static or
`.exec(` (`exec_app` of `variety/qt/app.py` apart).
- `run_modal(dialog)` returns `dialog.exec()`; `Shell.run_modal` is its one caller.
- `get_existing_directory(parent, title, folder) -> str`: the system's folder dialog; `""`
  when the user cancels.
- `get_open_file_names(parent, title, folder, name_filter="") -> list[str]`: the system's file
  dialog; `[]` when the user cancels.
- `get_open_file(parent, title, folder, name_filter="") -> str`: the system's file dialog for
  one file; `""` when the user cancels.
- `get_color(initial, parent, title) -> QColor or None`: the system's color dialog; None when
  the user cancels.
- `get_font(initial, parent, title) -> QFont or None`: the system's font dialog; None when
  the user cancels.
Each getter takes the opening window as `parent`. The five open native dialogs, whose modal
loop `QCoreApplication.quit()` does not end (declared difference ND-1); no test opens one.
"""

from PySide6.QtWidgets import QColorDialog, QFileDialog, QFontDialog


def run_modal(dialog):
    return dialog.exec()


def get_existing_directory(parent, title, folder):
    return QFileDialog.getExistingDirectory(parent, title, folder or "")


def get_open_file_names(parent, title, folder, name_filter=""):
    return QFileDialog.getOpenFileNames(parent, title, folder or "", name_filter)[0]


def get_open_file(parent, title, folder, name_filter=""):
    return QFileDialog.getOpenFileName(parent, title, folder or "", name_filter)[0]


def get_color(initial, parent, title):
    color = QColorDialog.getColor(initial, parent, title)
    return color if color.isValid() else None


def get_font(initial, parent, title):
    ok, font = QFontDialog.getFont(initial, parent, title)
    return font if ok else None
