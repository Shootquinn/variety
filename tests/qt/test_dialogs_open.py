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

"""DL-01: six dialogs × open, accept path, dismiss path (upstream
`AboutVarietyDialog.py:25`, `WelcomeDialog.py:22`, `PrivacyNoticeDialog.py:22`,
`AbstractAddByQueryDialog.py:24-93`, `AddWallhavenDialog.py:26-44`,
`AddConfigurableDialog.py:30-44`, `EditFavoriteOperationsDialog.py:62-64`;
`VarietyWindow.py:185-200`, `:2414-2443` at `07dab4c`).

Interface this suite fixes (`tests/qt/_dialogs.py` holds the table and the builders):
- Package `variety/qt/dialogs/`. Every widget's `objectName` is its Glade id; the top-level's
  is the id of the `.ui` root object. A widget with no Glade id and no hand row has no
  `objectName`.
- `about.AboutDialog()` (`about_variety_dialog`), `welcome.WelcomeDialog()`
  (`welcome_dialog`), `privacy.PrivacyNoticeDialog()` (`PrivacyNoticeDialog`): `QDialog`s
  with no parent, built in `variety/qt/shell.py` only. Hand-row names in About: `about_close`
  (the Close button), `about_license_label`. `PrivacyNoticeDialog.internet_enabled` is a
  `QCheckBox`, checked at build (`PrivacyNoticeDialog.ui:144-151`); `accept_button` is the
  default button and holds the focus.
- `Shell.show_about()`: `Shell._open_once("about", <factory>)`, non-modal; `Shell._windows`
  maps `"about"` to the dialog; a second call shows and raises that instance.
  `Shell.show_welcome()`: `run_modal(WelcomeDialog(), hold_queue=True)`, then
  `deleteLater()`; returns None. `Shell.ask_privacy()`: the same with the privacy dialog;
  returns the `internet_enabled` state when the dialog was accepted and raises
  `variety.qt.shell.PrivacyRejected` (an `Exception`) on `reject_button`, window close or
  code 0.
- `add_by_query.AbstractAddByQueryDialog(scheduler, parent=None)`: builds `title`,
  `instruction`, `short_instruction`, `query`, `message`, `spinner` (a busy `QProgressBar`),
  `error`, `buttonbox`, `btn_ok`, `btn_cancel` (the ids both add `.ui` files share);
  `validate(query) -> (final_query, error or None)` and `commit(final_query)` are the
  subclass's; `set_edited_row(row)` writes `row[2]` to `query`. `btn_ok` with an empty query
  closes; else `validate` runs on a `threading.Thread` and its result comes back through
  `scheduler.call_soon`.
- `add_configurable.AddConfigurableDialog(scheduler, on_add, parent=None)` with
  `set_source(source)`; `commit` calls `on_add(source.get_source_type(), final_query,
  edited_row)` when the query is not empty. `add_wallhaven.AddWallhavenDialog(api_key,
  scheduler, on_add, parent=None)` adds `apikey`, which shows the passed key; `api_key` is
  that key until a valid run, then the typed key. The dialog writes no option.
- A `BaseDialog` built with a `BaseDialog` parent sends its `link_activated` to the
  parent's. At its first show a `BaseDialog` that was never resized takes
  `_dialogs.first_show_size(dialog)`.
- `edit_favorite_operations.EditFavoriteOperationsDialog(text, parent=None)`: `text` (a
  `QPlainTextEdit`), `reset`, `btn_ok`, `btn_cancel`; `result_text()` is the text when the
  dialog was accepted, else None.
- `folder_chooser.FolderChooser(button, on_change=None)`: `get_folder()`,
  `set_folder(folder)`, `set_sensitive(flag)`, `browse()`.
- `variety.qt._blocking`: `get_existing_directory(parent, title, folder) -> str` (`""` when
  the user cancels), `get_open_file_names`, `get_color`, `get_font` beside `run_modal`.
A child dialog is closed when `isVisible()` is False; its opener calls `deleteLater()`.
"""

import pytest

from tests.qt import _dialogs
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

CASES = ("open", "accept", "dismiss")


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _about(rig):
    rig.shell.show_about()
    spin(timeout=0.05)
    dialog = rig.shell._windows["about"]
    assert dialog.objectName() == "about_variety_dialog", dialog.objectName()
    return dialog


def _dl01_about(case, rig):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel

    from variety_lib import varietyconfig

    dialog = _about(rig)
    assert dialog.isVisible() and not dialog.isModal()
    if case == "open":
        assert dialog.size() == _dialogs.first_show_size(dialog), dialog.size()
        texts = [label.text() for label in dialog.findChildren(QLabel)]
        assert texts.count(varietyconfig.get_version()) == 1, texts
        return
    if case == "accept":
        _dialogs.child(dialog, "about_close", QAbstractButton).click()
        assert spin(lambda: not dialog.isVisible()), "Close left About visible"
        return
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert spin(lambda: not dialog.isVisible()), "Esc left About visible"
    rig.shell.show_about()
    spin(timeout=0.05)
    assert rig.shell._windows["about"] is dialog and dialog.isVisible()
    _dialogs.census()  # an About dialog of an earlier rig leaves with its deferred delete
    named = [w for w in QApplication.allWidgets()
             if w.objectName() == "about_variety_dialog"]
    assert named == [dialog], named


def _dl01_welcome(case, rig):
    from PySide6.QtWidgets import QAbstractButton

    seen, sizes = [], []

    def act(dialog):
        seen.append((dialog.isVisible(), dialog.isModal()))
        sizes.append((dialog.size(), _dialogs.first_show_size(dialog)))
        if case == "accept":
            _dialogs.child(dialog, "continue_button", QAbstractButton).click()
        else:
            dialog.close()  # the window's close button; [open] ends the same way

    timer = _dialogs.drive("welcome_dialog", act)
    result = rig.port.show_welcome()
    timer.stop()
    assert seen == [(True, True)], seen
    assert result is None, result
    if case == "open":
        assert sizes[0][0] == sizes[0][1], sizes


def _dl01_privacy(case, rig):
    from PySide6.QtWidgets import QAbstractButton, QCheckBox

    from variety.qt.shell import PrivacyRejected

    seen, sizes = [], []

    def act(dialog):
        focus = dialog.focusWidget()
        sizes.append((dialog.size(), _dialogs.first_show_size(dialog)))
        seen.append((dialog.isVisible(), dialog.isModal(),
                     focus.objectName() if focus is not None else None,
                     _dialogs.child(dialog, "internet_enabled", QCheckBox).isChecked()))
        button = "reject_button" if case == "dismiss" else "accept_button"
        _dialogs.child(dialog, button, QAbstractButton).click()

    timer = _dialogs.drive("PrivacyNoticeDialog", act)
    try:
        if case == "dismiss":
            with pytest.raises(PrivacyRejected):
                rig.port.ask_privacy()
        else:
            assert rig.port.ask_privacy() is True
    finally:
        timer.stop()
    assert seen == [(True, True, "accept_button", True)], seen
    if case == "open":
        assert sizes[0][0] == sizes[0][1], sizes


def _dl01_add(name, case, rig, monkeypatch):
    from PySide6.QtWidgets import QAbstractButton, QLineEdit

    added, writes = [], _dialogs.no_writes(monkeypatch)
    source = _dialogs.FakeSource()
    dialog = _dialogs.make(name, rig, added=added, source=source)
    try:
        dialog.show()
        spin(timeout=0.05)
        assert dialog.isVisible()
        if case == "open":
            assert dialog.size() == _dialogs.first_show_size(dialog), dialog.size()
            hidden = {n: _dialogs.child(dialog, n).isVisibleTo(dialog)
                      for n in ("message", "spinner")}
            assert hidden == {"message": False, "spinner": False}, hidden
            error = _dialogs.child(dialog, "error")
            assert not error.isVisibleTo(dialog) or not error.text().strip(), error.text()
            if name == "add_wallhaven":
                assert _dialogs.child(dialog, "apikey", QLineEdit).text() == "stored-key"
            return
        assert _dialogs.child(dialog, "query", QLineEdit).text() == ""
        if name == "add_wallhaven":
            _dialogs.child(dialog, "apikey", QLineEdit).setText("typed-key")
        button = "btn_ok" if case == "accept" else "btn_cancel"
        _dialogs.child(dialog, button, QAbstractButton).click()
        assert spin(lambda: not dialog.isVisible()), "%s left %s visible" % (button, name)
        spin(timeout=0.05)
        assert added == [] and source.validated == [], (added, source.validated)
        assert writes == [], writes
        if name == "add_wallhaven":
            assert dialog.api_key == _dialogs.STORED_KEY, dialog.api_key
    finally:
        dialog.close()
        dialog.deleteLater()


def _dl01_edit(case, rig):
    from PySide6.QtWidgets import QAbstractButton, QPlainTextEdit

    dialog = _dialogs.make("edit_favorite_operations", rig)
    try:
        dialog.show()
        spin(timeout=0.05)
        assert dialog.isVisible()
        text = _dialogs.child(dialog, "text", QPlainTextEdit)
        assert text.toPlainText() == _dialogs.FAVORITE_TEXT, text.toPlainText()
        if case == "open":
            assert dialog.size() == _dialogs.first_show_size(dialog), dialog.size()
            return
        text.setPlainText("Fetched:Move")
        button = "btn_ok" if case == "accept" else "btn_cancel"
        _dialogs.child(dialog, button, QAbstractButton).click()
        assert spin(lambda: not dialog.isVisible()), "%s left the dialog visible" % button
        want = "Fetched:Move" if case == "accept" else None
        assert dialog.result_text() == want, dialog.result_text()
    finally:
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("name", list(_dialogs.DIALOGS))
def test_dl01(name, case, rig, monkeypatch):
    """DL-01, the dialog table. About: [open] shown, not modal, one label equal
    to `get_version()`; [accept] `about_close` → hidden; [dismiss] Esc → hidden, a second
    `show_about()` shows the same instance and the application holds one About dialog.
    Welcome (through `QtUIPort.show_welcome`): [open] shown, modal; [accept]
    `continue_button` → returns None; [dismiss] window close → returns None. Privacy Notice
    (through `QtUIPort.ask_privacy`): shown, modal, `accept_button` focused,
    `internet_enabled` checked; [accept] → True; [dismiss] `reject_button` →
    `PrivacyRejected`. Add Configurable, Add Wallhaven: [open] shown, `message` and
    `spinner` hidden, `error` hidden or blank, `apikey` holds the option value; [accept]
    `btn_ok` with an empty query → closed, no `validate`, no add callback, 0 `Options.write`
    calls and `api_key` the stored key (a typed key is not kept); [dismiss] `btn_cancel` →
    the same. Edit Favorite Operations: [open] `text` holds the passed value; [accept]
    `btn_ok` → `result_text()` is the edited text; [dismiss] `btn_cancel` → None. Each
    [open] case: the shown dialog has the size of `_dialogs.first_show_size`."""
    _dialogs.cls_of(name)  # fails when the `variety.qt.dialogs` package is missing
    if name == "about":
        _dl01_about(case, rig)
    elif name == "welcome":
        _dl01_welcome(case, rig)
    elif name == "privacy":
        _dl01_privacy(case, rig)
    elif name == "edit_favorite_operations":
        _dl01_edit(case, rig)
    else:
        _dl01_add(name, case, rig, monkeypatch)
