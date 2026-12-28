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

"""DN-01: the Downloading page of Preferences
(`variety/data/ui/PreferencesVarietyDialog.ui:2675-2922`; upstream
`variety/PreferencesVarietyDialog.py:147-150` load, `:981-988` apply, `:1214-1219` the
folder's error text, `:1221-1224` the clipboard state, `:76-78` the folder chooser). Every
dialog is built by `_builder.build_prefs` on a profile under `tmp_path`; no folder dialog
opens: `_blocking.get_existing_directory` is replaced.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- `bindings.DONE_TABS` holds `fetch_box`. Page `fetch_box` holds by `objectName`:
  `fetched_folder_chooser` (a `FolderButton`; its `FolderChooser` is the part of that id
  and has `error_fetched` as its error label); `error_fetched` (a `QLabel`, plain text, no
  style sheet); `clipboard_enabled`, `clipboard_use_whitelist` (`QCheckBox`);
  `clipboard_hosts` (a `QPlainTextEdit` with `tabChangesFocus`); the labels `label12`,
  `label15`, `label16`, `label17`, `label18`.
- `fetched_folder` is written when `os.access(folder, os.W_OK)` holds; the option keeps
  its value otherwise.
- `clipboard_hosts`: the load shows one host a line; the save writes `Util.split(text)`;
  the apply is posted at `FocusOut` of the edit and not at a change of its text.
"""

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

PAGE = "fetch_box"
NO_WRITE = "No write permissions"


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(conf="")` → a `build_prefs` rig on a `ManualScheduler`, the Downloading page
    current and the load guard over; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rigs = []

    def _make(conf=""):
        assert PAGE in bindings.DONE_TABS, bindings.DONE_TABS
        r = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler())
        rigs.append(r)
        r.prefs.select_page(PAGE)
        r.scheduler.advance(bindings.LOADING_MS)
        assert r.prefs.binder.loading is False
        return r

    yield _make
    for r in rigs:
        r.close()


@pytest.mark.parametrize("case", ["fetched_folder", "fetched_unwritable", "hosts",
                                  "hosts_focus_out"])
def test_dn01_downloading_tab(case, make, tmp_path, monkeypatch):
    """DN-01. [fetched_folder] the chooser shows the profile's `Fetched` folder; a
    pick through its button writes the folder after 100 ms and `error_fetched` is empty.
    [fetched_unwritable] a pick of a folder `os.access` refuses shows "No write
    permissions" in `error_fetched` (plain text, no style sheet, right of the button's
    left edge on the page) and the apply leaves the option; a writable pick clears the
    text and is written; a text shown again is empty after `on_save_clicked` and after
    `reject`. [hosts] a file with `a.com,b.org` shows two lines; the text
    `a.com, c.net` is written as `["a.com", "c.net"]`; `clipboard_hosts` is enabled with
    `clipboard_enabled` off and on, and has `tabChangesFocus`. [hosts_focus_out] four keys
    typed into the edit post no apply (0 `write` after 5 s); `FocusOut` posts one: 0
    `write` at 99 ms, one at 100 ms."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox, QLabel, QPlainTextEdit, QPushButton

    from variety.qt.preferences import bindings

    rig = make('clipboard_hosts = "a.com,b.org"\n' if case == "hosts" else "")
    dialog, clock = rig.prefs, rig.scheduler
    writes = _prefs.count_writes(monkeypatch)

    def applied(count):
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == count - 1, len(writes)
        clock.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (count, count)

    if case in ("fetched_folder", "fetched_unwritable"):
        answers = _prefs.folder_answers(monkeypatch)
        button = _dialogs.child(dialog, "fetched_folder_chooser", QPushButton)
        error = _dialogs.child(dialog, "error_fetched", QLabel)
        chooser = dialog.find("fetched_folder_chooser")
        start = _prefs.file_options().fetched_folder
        assert chooser is dialog.parts["fetched_folder_chooser"]
        assert _prefs.same_folder(chooser.get_folder(), start), chooser.get_folder()
        assert _prefs.same_folder(start, rig.profile / "Fetched"), start
        assert (error.text(), error.textFormat(), error.styleSheet()) == (
            "", Qt.TextFormat.PlainText, "")
        picked, locked = tmp_path / "fetched here", tmp_path / "locked fetched"
        for folder in (picked, locked):
            folder.mkdir()
        if case == "fetched_folder":
            answers.append(str(picked))
            button.click()
            assert error.text() == ""
            applied(1)
            assert _prefs.same_folder(_prefs.file_options().fetched_folder, picked)
            return
        _prefs.refuse_access(monkeypatch, locked)
        answers.append(str(locked))
        button.click()
        assert error.text() == NO_WRITE, error.text()
        assert dialog.pages[PAGE].isAncestorOf(error)
        applied(1)
        assert _prefs.same_folder(_prefs.file_options().fetched_folder, start)
        answers.append(str(picked))
        button.click()
        assert error.text() == ""
        applied(2)
        assert _prefs.same_folder(_prefs.file_options().fetched_folder, picked)
        # upstream `close`, `:925-927`: the text does not outlive the
        # window, by Save and by Cancel
        left = {}
        for name, close in (("save", dialog.on_save_clicked), ("reject", dialog.reject)):
            answers.append(str(locked))
            button.click()
            assert error.text() == NO_WRITE, (name, error.text())
            close()
            left[name] = error.text()
        assert left == {"save": "", "reject": ""}, left
        return
    edit = _dialogs.child(dialog, "clipboard_hosts", QPlainTextEdit)
    if case == "hosts":
        assert _prefs.file_options().clipboard_hosts == ["a.com", "b.org"]
        assert edit.toPlainText() == "a.com\nb.org", edit.toPlainText()
        assert edit.tabChangesFocus() is True
        enabled = _dialogs.child(dialog, "clipboard_enabled", QCheckBox)
        states = [edit.isEnabled()]
        enabled.setChecked(not enabled.isChecked())
        states.append(edit.isEnabled())
        assert states == [True, True], states
        applied(1)
        edit.setPlainText("a.com, c.net")
        _prefs.focus_out(edit)
        applied(2)
        assert _prefs.file_options().clipboard_hosts == ["a.com", "c.net"]
        return
    lines = len(edit.toPlainText().splitlines())
    assert lines == 7, edit.toPlainText()
    QTest.keyClicks(edit, "x.io")
    assert "x.io" in edit.toPlainText()
    clock.advance(5000)
    assert len(writes) == 0
    _prefs.focus_out(edit)
    applied(1)
    assert "x.io" in " ".join(_prefs.file_options().clipboard_hosts)
