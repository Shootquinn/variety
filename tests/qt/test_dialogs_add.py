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

"""DL-04..DL-08: the add dialogs, Edit Favorite Operations and the folder chooser (moved here
from `tests/qt/test_dialogs.py`). The interface is stated in the docstring of
`tests/qt/test_dialogs_open.py`; the builders are in `tests/qt/_dialogs.py`.
"""

import os
import threading

import pytest

from tests.qt import _dialogs
from tests.qt._util import best_row_contrast, contrast, spin, watchdog  # noqa: F401 (fixture)

RESET_TEXT = "Downloaded:Copy\nFetched:Move\nOthers:Copy"


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


# ---- DL-04 ------------------------------------------------------------------------------------

def _fixture_dialog(rig, validate):
    from variety.qt.dialogs.add_by_query import AbstractAddByQueryDialog

    class Fixture(AbstractAddByQueryDialog):
        def __init__(self):
            super().__init__(rig.scheduler)
            self.validated, self.committed = [], []

        def validate(self, query):
            self.validated.append((query, threading.get_ident()))
            return validate(query)

        def commit(self, final_query):
            self.committed.append((final_query, threading.get_ident()))

    return Fixture()


def _busy(dialog):
    """(`buttonbox` enabled, `query` enabled, `message` visible, `spinner` visible)."""
    return (_dialogs.child(dialog, "buttonbox").isEnabled(),
            _dialogs.child(dialog, "query").isEnabled(),
            _dialogs.child(dialog, "message").isVisibleTo(dialog),
            _dialogs.child(dialog, "spinner").isVisibleTo(dialog))


@pytest.mark.parametrize("case", ["empty", "off_thread", "invalid", "valid", "edited_row"])
def test_dl04_add_by_query(case, rig):
    """DL-04 (a fixture subclass of `AbstractAddByQueryDialog`). [empty] (zero) a
    blank query and `btn_ok` → closed, `validate` not called. [off_thread] `validate` runs
    on another thread with the stripped query; while it runs `buttonbox` and `query` are
    disabled, `message` and `spinner` visible and the dialog open; released → closed.
    [invalid] the error text shows in `error`, the dialog stays open, `buttonbox` and
    `query` enabled, `message` and `spinner` hidden, no `commit`. [valid] `commit` once with
    the final query on the GUI thread, then closed; `btn_ok` is the default button of the
    built, unshown dialog and of the shown one, `btn_cancel` is not, and the run starts
    with Return in `query`, no click (`AddConfigurableDialog.ui:50`,
    `:136`). [edited_row] `set_edited_row(row)` writes `row[2]` to `query` and keeps the
    row."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit

    gui = threading.get_ident()
    gate = threading.Event()
    answers = {"off_thread": lambda q: (gate.wait(5), (q, None))[1],
               "invalid": lambda q: (q, "Not a fixture query"),
               "valid": lambda q: ("final " + q, None)}
    dialog = _fixture_dialog(rig, answers.get(case, lambda q: (q, None)))
    try:
        query = _dialogs.child(dialog, "query", QLineEdit)
        ok = _dialogs.child(dialog, "btn_ok", QAbstractButton)
        cancel = _dialogs.child(dialog, "btn_cancel", QAbstractButton)
        built = (ok.isDefault(), cancel.isDefault())  # what an unshown grab draws
        dialog.show()
        dialog.activateWindow()
        spin(timeout=0.05)
        assert _busy(dialog) == (True, True, False, False), _busy(dialog)
        if case == "edited_row":
            row = [True, "fixture", "a stored location"]
            dialog.set_edited_row(row)
            assert query.text() == "a stored location" and dialog.edited_row is row
            return
        query.setText("   " if case == "empty" else "  a query ")
        if case == "valid":
            assert built == (True, False), built
            assert (ok.isDefault(), cancel.isDefault()) == (True, False)
            query.setFocus()
            QTest.keyClick(query, Qt.Key.Key_Return)
        else:
            ok.click()
        if case == "empty":
            assert spin(lambda: not dialog.isVisible()), "an empty query left the dialog open"
            spin(timeout=0.1)
            assert dialog.validated == [] and dialog.committed == []
            return
        assert spin(lambda: dialog.validated), "validate was not called"
        assert dialog.validated[0][0] == "a query" and dialog.validated[0][1] != gui, (
            dialog.validated, gui)
        if case == "off_thread":
            assert spin(lambda: _busy(dialog) == (False, False, True, True)), _busy(dialog)
            assert dialog.isVisible() and dialog.committed == []
            gate.set()
            assert spin(lambda: not dialog.isVisible()), "the dialog stayed open"
            return
        if case == "invalid":
            error = _dialogs.child(dialog, "error", QLabel)
            assert spin(lambda: error.text() == "Not a fixture query"), error.text()
            assert error.isVisibleTo(dialog) and dialog.isVisible()
            assert _busy(dialog) == (True, True, False, False), _busy(dialog)
            assert dialog.committed == []
            return
        assert spin(lambda: not dialog.isVisible()), "a valid query left the dialog open"
        assert dialog.committed == [("final a query", gui)], dialog.committed
        assert len(dialog.validated) == 1, dialog.validated
    finally:
        gate.set()
        dialog.close()
        dialog.deleteLater()


# ---- DL-05, DL-06, DL-07 ----------------------------------------------------------------------

def _style_name():
    from PySide6.QtWidgets import QApplication

    return QApplication.style().name()


@pytest.mark.parametrize("case", ["saved", "invalid_key"])
def test_dl05_add_wallhaven(case, rig, monkeypatch):
    """DL-05 (`AddWallhavenDialog.py:34-41`). [saved] a valid run passes the typed key
    to `source.validate(query, api_key=...)` on a thread other than the GUI thread and
    commits; `dialog.api_key` is the stored key before the run and the typed key after it;
    the run makes 0 `Options.write` calls (the opener writes the key on
    the GUI thread); the dialog is built under a `BaseDialog` parent that went through
    `Shell._linked`, and one `linkActivated` of `wallhaven_nsfw_notice` gives one
    `Platform.open_url`; before the run the grab of
    `wallhaven_separator` on the shown dialog holds a pixel row whose contrast against
    `palette.window` is at least 3, under the style of the test process (`fusion`) and
    under the `windows11` style set on the line (control:
    `contrast` of black on white is 21, of `#dadada` on `#f3f3f3` under 1.3).
    [invalid_key] `validate` returning
    an error leaves `dialog.api_key` at the stored key, makes 0 `Options.write` calls, shows
    the error and keeps the dialog open."""
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QAbstractButton, QFrame, QLabel, QLineEdit, QStyleFactory

    from variety.qt.dialogs._parts import BaseDialog

    added, writes = [], _dialogs.no_writes(monkeypatch)
    source = _dialogs.FakeSource(error=None if case == "saved" else "Bad API key")
    parent = rig.shell._linked(BaseDialog("fixture_parent", "Fixture parent"))
    dialog = _dialogs.make("add_wallhaven", rig, added=added, source=source, parent=parent)
    try:
        assert dialog.api_key == _dialogs.STORED_KEY, dialog.api_key
        dialog.show()
        if case == "saved":
            assert round(contrast(QColor("#000000"), QColor("#ffffff")), 1) == 21.0
            assert contrast(QColor("#dadada"), QColor("#f3f3f3")) < 1.3
            spin(timeout=0.05)
            line = _dialogs.child(dialog, "wallhaven_separator", QFrame)
            window = dialog.palette().color(QPalette.ColorRole.Window)
            assert line.width() > 100 and line.height() >= 1, line.geometry()
            ratio = best_row_contrast(line.grab().toImage(), window)
            assert ratio >= 3, (ratio, window.name(), _style_name())
            flat = line.grab().toImage()
            flat.fill(window)
            assert round(best_row_contrast(flat, window), 2) == 1.0
            native = QStyleFactory.create("windows11")  # None where Qt lacks the style
            if native is not None:
                line.setStyle(native)
                spin(timeout=0.05)
                ratio = best_row_contrast(line.grab().toImage(), window)
                assert ratio >= 3, (ratio, window.name(), "windows11")
        _dialogs.child(dialog, "apikey", QLineEdit).setText("  typed-key ")
        _dialogs.child(dialog, "query", QLineEdit).setText("landscape")
        _dialogs.child(dialog, "btn_ok", QAbstractButton).click()
        assert spin(lambda: source.validated), "validate was not called"
        assert source.validated[0][:2] == ("landscape", {"api_key": "typed-key"}), (
            source.validated)
        assert source.validated[0][2] != threading.get_ident(), "validate ran on the GUI thread"
        if case == "saved":
            assert spin(lambda: not dialog.isVisible()), "the dialog stayed open"
            assert (dialog.api_key, writes) == ("typed-key", []), (dialog.api_key, writes)
            assert added == [("fixture", "landscape", None)], added
            address = "https://wallhaven.cc/settings/account"
            assert [c for c in rig.platform.calls if c[0] == "open_url"] == []
            _dialogs.child(dialog, "wallhaven_nsfw_notice", QLabel).linkActivated.emit(address)
            opened = [c for c in rig.platform.calls if c[0] == "open_url"]
            assert opened == [("open_url", (address,))], opened
            return
        error = _dialogs.child(dialog, "error", QLabel)
        assert spin(lambda: error.text() == "Bad API key"), error.text()
        assert dialog.isVisible() and added == []
        assert (dialog.api_key, writes) == (_dialogs.STORED_KEY, []), (dialog.api_key, writes)
    finally:
        dialog.close()
        dialog.deleteLater()
        parent.deleteLater()


@pytest.mark.parametrize("case", ["set_source", "commit"])
def test_dl06_add_configurable(case, rig):
    """DL-06 (`AddConfigurableDialog.py:30-44`). [set_source] the window title is
    `Variety - add <name> source`; `title`, `instruction` and `short_instruction` show the
    source's name and two instructions. [commit] with an edited row, the add callback gets
    (source type, stripped query, that row) once."""
    from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit

    added, source = [], _dialogs.FakeSource()
    dialog = _dialogs.make("add_configurable", rig, added=added, source=source)
    try:
        if case == "set_source":
            assert dialog.windowTitle() == "Variety - add Fixture source", dialog.windowTitle()
            got = {n: _dialogs.child(dialog, n, QLabel).text()
                   for n in ("title", "instruction", "short_instruction")}
            assert got == {"title": source.get_source_name(),
                           "instruction": source.get_ui_instruction(),
                           "short_instruction": source.get_ui_short_instruction()}, got
            return
        row = [True, "fixture", "old query"]
        dialog.show()
        dialog.set_edited_row(row)
        query = _dialogs.child(dialog, "query", QLineEdit)
        assert query.text() == "old query"
        query.setText(" new query ")
        _dialogs.child(dialog, "btn_ok", QAbstractButton).click()
        assert spin(lambda: not dialog.isVisible()), "the dialog stayed open"
        assert len(added) == 1 and added[0][:2] == ("fixture", "new query"), added
        assert added[0][2] is row, added
    finally:
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize("case", ["reset", "roundtrip"])
def test_dl07_edit_favorite_operations(case, rig):
    """DL-07 (`EditFavoriteOperationsDialog.py:62-64`). [reset] `reset` writes the
    three-line default and leaves the dialog open; the dialog is shown at its size hint
    and with the three lines the vertical scroll bar of `text` is hidden with `maximum()`
    0, while 200 lines show it (control). [roundtrip] for three texts:
    text in, `btn_ok`, `result_text()` equals it."""
    from PySide6.QtWidgets import QAbstractButton, QPlainTextEdit

    texts = ["something else"] if case == "reset" else [RESET_TEXT, "", "A:Copy\n\nB:Move\n"]
    for value in texts:
        dialog = _dialogs.make("edit_favorite_operations", rig, text=value)
        try:
            dialog.resize(dialog.sizeHint())
            dialog.show()
            text = _dialogs.child(dialog, "text", QPlainTextEdit)
            assert text.toPlainText() == value, text.toPlainText()
            if case == "reset":
                bar = text.verticalScrollBar()
                text.setPlainText("\n".join("Folder %d:Copy" % n for n in range(200)))
                spin(timeout=0.05)
                assert bar.isVisible() and bar.maximum() > 0, (bar.isVisible(), bar.maximum())
                _dialogs.child(dialog, "reset", QAbstractButton).click()
                assert text.toPlainText() == RESET_TEXT, text.toPlainText()
                assert dialog.isVisible()
                spin(timeout=0.05)
                assert (bar.isVisible(), bar.maximum()) == (False, 0), (
                    bar.isVisible(), bar.maximum(), text.size())
                continue
            _dialogs.child(dialog, "btn_ok", QAbstractButton).click()
            assert spin(lambda: not dialog.isVisible()), "the dialog stayed open"
            assert dialog.result_text() == value, (value, dialog.result_text())
        finally:
            dialog.close()
            dialog.deleteLater()


# ---- DL-08 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["set", "browse_ok", "browse_cancel", "disabled"])
def test_dl08_folder_chooser(case, monkeypatch, watchdog):  # noqa: F811
    """DL-08 (`FolderChooser.py:52-89`). [set] the button text is
    `Util.collapseuser(normpath(folder))`, its tooltip and `get_folder()` the normalized
    folder. [browse_ok] a click calls the replaced `_blocking.get_existing_directory`
    once with the button's window, the title `Choose a folder` and the current folder; the
    returned path becomes the folder and `on_change` runs once. [browse_cancel] `""` →
    folder unchanged, `on_change` not called. [disabled] `set_sensitive(False)` disables the
    button, `True` enables it. The watchdog is armed: a
    production that bound the getter at import would open Qt's own folder dialog."""
    from PySide6.QtWidgets import QPushButton, QWidget

    from variety.qt import _blocking
    from variety.qt.dialogs.folder_chooser import FolderChooser
    from variety.Util import Util

    home = os.path.expanduser("~")
    raw = os.path.join(home, "Pictures", "..", "Pictures", "Variety")
    folder = os.path.normpath(raw)
    window = QWidget()
    button = QPushButton(window)
    changes, asked = [], []
    chooser = FolderChooser(button, on_change=lambda: changes.append(chooser.get_folder()))
    try:
        chooser.set_folder(raw)
        assert chooser.get_folder() == folder and changes == [], (chooser.get_folder(), changes)
        if case == "set":
            assert button.text() == Util.collapseuser(folder), button.text()
            assert button.text().startswith("~") and button.toolTip() == folder
            return
        if case == "disabled":
            chooser.set_sensitive(False)
            assert not button.isEnabled()
            chooser.set_sensitive(True)
            assert button.isEnabled()
            return
        picked = os.path.join(home, "Pictures", "Other") if case == "browse_ok" else ""

        def get_existing_directory(parent, title, start):
            asked.append((parent, title, start))
            return picked

        monkeypatch.setattr(_blocking, "get_existing_directory", get_existing_directory)
        button.click()
        assert asked == [(window, "Choose a folder", folder)], asked
        if case == "browse_ok":
            assert chooser.get_folder() == os.path.normpath(picked), chooser.get_folder()
            assert changes == [os.path.normpath(picked)], changes
            assert button.toolTip() == os.path.normpath(picked), button.toolTip()
        else:
            assert chooser.get_folder() == folder and changes == [], (chooser.get_folder(),
                                                                       changes)
    finally:
        window.deleteLater()
