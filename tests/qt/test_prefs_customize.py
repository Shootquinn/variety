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

"""CZ-01, LS-01: the Customize page of Preferences and its lock-screen box
(`variety/data/ui/PreferencesVarietyDialog.ui:3386-3889`; upstream
`variety/PreferencesVarietyDialog.py:152-185` load, `:990-1029` apply, `:1226-1296` the
handlers). Every dialog is built by `_builder.build_prefs` on a profile under `tmp_path`.
No file dialog, folder dialog or blocking dialog opens: `_blocking.get_open_file` and the
folder getter are replaced, and the Edit Favorite Operations dialog is driven by a timer
(`_dialogs.drive`). `customize.copyto_state` is replaced in every node.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- `bindings.DONE_TABS` holds `customize_box`. Page `customize_box` holds by `objectName`:
  the `QComboBox` `icon` (nine entries) and `favorites_operations` (four); the `QLineEdit`
  `icon_chooser` with the `QPushButton` `icon_chooser_browse`; the `QPushButton`
  `edit_favorites_operations`, `copyto_folder_chooser`, `copyto_use_default`,
  `copyto_fix_permissions`; the `QCheckBox` `change_lock_screen_box`, `copyto_enabled`; the
  `LinkLabel` `copyto_faq_link`; `copyto_encrypted_note`, `copyto_permissions_box` and the
  two warnings.
- `icon`: index ↔ `_prefs.ICONS`; index 7 saves the text of `icon_chooser` when that file
  is readable, else `Light`. A text set on `icon_chooser` posts the apply.
- `favorites_operations`: index 0, 1, 2 ↔ `_prefs.FAVOPS`; index 3 keeps the held list.
  `edit_favorites_operations` runs `EditFavoriteOperationsDialog` (object name
  `edit_favorite_operations_dialog`) through `Shell.run_modal`.
- `copyto_fix_permissions`: reads `customize.copyto_state(folder)`, builds the mode
  (`a+`, `r` when not readable, `w` when not writable), calls `Util.superuser_exec("chmod",
  mode, folder)` through the class `variety.Util.Util`; an exception gives one
  `show_notification("Could not adjust permissions", <text that names the folder>)` on the
  engine; then the state is read again (`on_change`).
- `VISIBILITY` holds one row on `change_lock_screen_box` with no controller; the rig's
  platform capability `lock_screen` decides it. `Binder(visibility=None)` reads
  `bindings.VISIBILITY` at construction.
"""

import os
import types

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

PAGE = "customize_box"


@pytest.fixture
def make(tmp_path, watchdog, monkeypatch):  # noqa: F811
    """`make(conf="", **kwargs)` → a `build_prefs` rig on a `ManualScheduler`, the
    Customize page current, the load guard over, the engine's default copy-to folder made;
    `rig.copyto` is the `copyto_fixture` record. Every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rigs = []

    def _make(conf="", **kwargs):
        assert PAGE in bindings.DONE_TABS, bindings.DONE_TABS
        held = _prefs.copyto_fixture(monkeypatch)
        os.makedirs(tmp_path / "profile" / "Copyto default", exist_ok=True)
        r = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler(), **kwargs)
        rigs.append(r)
        r.copyto = held
        r.prefs.select_page(PAGE)
        r.scheduler.advance(bindings.LOADING_MS)
        assert r.prefs.binder.loading is False
        return r

    yield _make
    for r in rigs:
        r.close()


def _reload(rig, text):
    from variety.qt.preferences import bindings

    rig.conf.write_text(text, encoding="utf-8")
    rig.prefs.reload()
    rig.scheduler.advance(bindings.LOADING_MS)


def _applier(rig, writes):
    from variety.qt.preferences import bindings

    def applied(count):
        rig.scheduler.advance(bindings.FAST_MS - 1)
        assert len(writes) == count - 1, len(writes)
        rig.scheduler.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (count, count)

    return applied


def _lines(operations):
    return ";".join(":".join(pair) for pair in operations)


@pytest.mark.parametrize("case", ["icon", "icon_file", "favops", "favops_edit", "copyto",
                                  "copyto_default", "fix_permissions", "icon_row"])
def test_cz01_customize_tab(case, make, tmp_path, monkeypatch):
    """CZ-01. [icon_row] on the unshown dialog,
    200 px wider than its hint: `icon` has one x and one width with the entry "Light"
    (`icon_chooser` hidden), with "Custom image..." (shown) and with "Light" again; that
    width is the combo's hint width and `label71` has its hint width. [icon] the nine
    entries; each of the eight named values of
    `_prefs.ICONS` stored shows its index, and each index chosen writes its value. [icon_file]
    a stored readable image path shows index 7 and `icon_chooser` holds the path; at index
    7 the Browse button asks `_blocking.get_open_file` once (title `Select an icon`) and
    the answered readable file is written; an empty answer changes nothing; a text that
    names no readable file writes `Light`. [favops] index 0, 1, 2 both ways with
    `_prefs.FAVOPS`; a stored custom list shows index 3, and an apply of another control
    keeps it. [favops_edit] the button opens the dialog with the list as `a:b` lines; OK
    with a new text writes the parsed list 100 ms later; Cancel writes nothing and keeps
    the list. [copyto] the chooser shows the engine's actual folder; another folder is
    written as its normalized path; the default folder as `Default`. [copyto_default] with
    another folder stored and `copyto_enabled` on, `copyto_use_default` is enabled; one
    click sets the default folder, disables the button and posts one apply that writes
    `Default`. [fix_permissions] with `copyto_state` unwritable the permissions box shows;
    one click calls `Util.superuser_exec("chmod", "a+w", folder)` once and reads the
    state again (now writable: the box hides); a raising `superuser_exec` gives one
    `show_notification` titled `Could not adjust permissions` that names the folder."""
    from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QPushButton

    from variety.Util import Util

    other = tmp_path / "copy here"
    other.mkdir()
    image = tmp_path / "my icon.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")
    conf = {"icon_file": "icon = %s\n" % image,
            "favops": "favorites_operations = A:Copy;B:Move\n",
            "favops_edit": "favorites_operations = A:Copy;B:Move\n",
            "copyto_default": "copyto_enabled = True\ncopyto_folder = %s\n" % other,
            "fix_permissions": "copyto_enabled = True\ncopyto_folder = %s\n" % other,
            }.get(case, "")
    answers = _prefs.file_answers(monkeypatch)
    rig = make(conf)
    dialog, clock = rig.prefs, rig.scheduler
    writes = _prefs.count_writes(monkeypatch)
    applied = _applier(rig, writes)

    if case == "icon_row":
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QLabel

        combo = _dialogs.child(dialog, "icon", QComboBox)
        line = _dialogs.child(dialog, "icon_chooser", QLineEdit)
        label = _dialogs.child(dialog, "label71", QLabel)
        hint = dialog.sizeHint()
        dialog.resize(hint.width() + 200, hint.height())
        seen = {}
        for index in (0, 7, 0):
            combo.setCurrentIndex(index)
            for _pass in range(2):  # an unshown dialog lays out at a grab
                dialog.grab()
                rig.app.processEvents()
            assert line.isVisibleTo(dialog) is (index == 7), index
            seen.setdefault(index, []).append(
                (combo.mapTo(dialog, QPoint(0, 0)).x(), combo.width(), label.width()))
        print("CZ-01 icon_row: %r, combo hint %d, label hint %d"
              % (seen, combo.sizeHint().width(), label.sizeHint().width()))
        assert len({row for rows in seen.values() for row in rows}) == 1, seen
        assert seen[0][0][1:] == (combo.sizeHint().width(), label.sizeHint().width()), seen
        return
    if case == "icon":
        combo = _dialogs.child(dialog, "icon", QComboBox)
        assert combo.count() == 9 and combo.currentIndex() == 0
        named = [(i, v) for i, v in enumerate(_prefs.ICONS) if v is not None]
        for index, value in named:
            _reload(rig, "icon = %s\n" % value)
            assert combo.currentIndex() == index, (value, combo.currentIndex())
        assert len(writes) == 0
        count = 0
        for index, value in named:  # the load left index 8
            combo.setCurrentIndex(index)
            if index == 8:
                continue
            count += 1
            applied(count)
            assert _prefs.file_options().icon == value, (index, _prefs.file_options().icon)
        combo.setCurrentIndex(0)
        combo.setCurrentIndex(8)
        applied(count + 1)
        assert _prefs.file_options().icon == "None"
        return
    if case == "icon_file":
        combo = _dialogs.child(dialog, "icon", QComboBox)
        line = _dialogs.child(dialog, "icon_chooser", QLineEdit)
        browse = _dialogs.child(dialog, "icon_chooser_browse", QPushButton)
        assert combo.currentIndex() == 7
        assert _prefs.same_folder(line.text(), image), line.text()
        assert _prefs.shown(dialog, "icon_chooser") and _prefs.shown(
            dialog, "icon_chooser_browse")
        second = tmp_path / "second.jpg"
        second.write_bytes(b"\xff\xd8\xff")
        asked = []
        from variety.qt import _blocking

        real = _blocking.get_open_file
        monkeypatch.setattr(_blocking, "get_open_file", lambda parent, title, folder,
                            name_filter="": asked.append((parent, title)) or real(
                                parent, title, folder, name_filter))
        answers.append("")
        browse.click()
        assert asked == [(dialog, "Select an icon")], asked
        assert _prefs.same_folder(line.text(), image)
        clock.advance(5000)
        assert len(writes) == 0
        answers.append(str(second))
        browse.click()
        assert len(asked) == 2 and _prefs.same_folder(line.text(), second)
        applied(1)
        assert _prefs.same_folder(_prefs.file_options().icon, second)
        assert combo.currentIndex() == 7
        line.setText(str(tmp_path / "missing.png"))
        applied(2)
        # upstream `:1006-1011`; the file's text: `Options.read` shows `Light` for a path
        # it cannot read (`variety/Options.py:217-221`)
        assert _prefs.raw_option(rig.conf, "icon") == ["Light"]
        line.setText("")
        applied(3)
        assert _prefs.raw_option(rig.conf, "icon") == ["Light"]
        return
    if case in ("favops", "favops_edit"):
        combo = _dialogs.child(dialog, "favorites_operations", QComboBox)
        button = _dialogs.child(dialog, "edit_favorites_operations", QPushButton)
        custom = [["A", "Copy"], ["B", "Move"]]
        assert combo.count() == 4 and combo.currentIndex() == 3
        assert _prefs.plain(_prefs.file_options().favorites_operations) == custom
    if case == "favops":
        _dialogs.child(dialog, "copyto_enabled", QCheckBox).setChecked(True)
        applied(1)
        assert _prefs.plain(_prefs.file_options().favorites_operations) == custom
        assert combo.currentIndex() == 3
        for index, value in enumerate(_prefs.FAVOPS):
            combo.setCurrentIndex(index)
            applied(index + 2)
            assert _prefs.plain(_prefs.file_options().favorites_operations) == value
        for index, value in enumerate(_prefs.FAVOPS):
            _reload(rig, "favorites_operations = %s\n" % _lines(value))
            assert combo.currentIndex() == index, (value, combo.currentIndex())
        _reload(rig, "favorites_operations = %s\n" % _lines(_prefs.FAVOPS_DEFAULT))
        assert combo.currentIndex() == 3
        assert len(writes) == 4
        return
    if case == "favops_edit":
        seen = []

        def act(text, accept):
            def run(top):
                seen.append((top.text.toPlainText(), top.parent() is dialog))
                if text is not None:
                    top.text.setPlainText(text)
                (top.btn_ok if accept else top.btn_cancel).click()
            return run

        timer = _dialogs.drive("edit_favorite_operations_dialog", act("X:Both", False))
        button.click()
        timer.stop()
        assert seen == [("A:Copy\nB:Move", True)], seen
        clock.advance(5000)
        assert len(writes) == 0
        timer = _dialogs.drive("edit_favorite_operations_dialog",
                               act("Downloaded:Move\n\nOthers: Both", True))
        button.click()
        timer.stop()
        assert len(seen) == 2 and seen[1][0] == "A:Copy\nB:Move", seen
        assert combo.currentIndex() == 3
        applied(1)
        # upstream `:1232-1234`: `[x.strip().split(":") for x in text.split("\n") if x]`
        assert _prefs.plain(_prefs.file_options().favorites_operations) == [
            ["Downloaded", "Move"], ["Others", " Both"]]
        return
    chooser = dialog.find("folder_chooser_copyto")
    box = _dialogs.child(dialog, "copyto_enabled", QCheckBox)
    use_default = _dialogs.child(dialog, "copyto_use_default", QPushButton)
    if case == "copyto":
        assert box.isChecked() is False
        assert _prefs.same_folder(chooser.get_folder(), rig.copyto_default)
        assert _prefs.same_folder(rig.engine.get_actual_copyto_folder(), rig.copyto_default)
        box.setChecked(True)
        applied(1)
        assert _prefs.raw_option(rig.conf, "copyto_folder") == ["Default"]
        chooser.set_folder(str(other) + os.sep + ".")
        chooser.on_change()
        applied(2)
        got = _prefs.file_options().copyto_folder
        assert got == os.path.normpath(str(other)), got
        assert rig.copyto["asked"] and _prefs.same_folder(rig.copyto["asked"][-1], other)
        chooser.set_folder(rig.copyto_default)
        chooser.on_change()
        applied(3)
        assert _prefs.raw_option(rig.conf, "copyto_folder") == ["Default"]
        return
    assert box.isChecked() is True and _prefs.same_folder(chooser.get_folder(), other)
    if case == "copyto_default":
        assert use_default.isEnabled() is True
        use_default.click()
        assert _prefs.same_folder(chooser.get_folder(), rig.copyto_default)
        assert use_default.isEnabled() is False
        applied(1)
        assert _prefs.raw_option(rig.conf, "copyto_folder") == ["Default"]
        clock.advance(5000)
        assert len(writes) == 1
        return
    fix = _dialogs.child(dialog, "copyto_fix_permissions", QPushButton)
    ran, refusing = [], []

    def superuser_exec(*args):
        ran.append(args)
        if refusing:
            raise RuntimeError("no elevation")
        rig.copyto["state"] = _prefs.COPYTO_OK

    monkeypatch.setattr(Util, "superuser_exec", staticmethod(superuser_exec))
    # the chooser holds the triple it read at `set_folder`
    rig.copyto["state"] = (False, False, True)
    chooser.set_folder(chooser.get_folder())
    chooser.on_change()
    assert _prefs.shown(dialog, "copyto_permissions_box") is True
    assert _prefs.shown(dialog, "copyto_fix_permissions") is True
    asked = len(rig.copyto["asked"])
    fix.click()
    assert len(ran) == 1 and ran[0][:2] == ("chmod", "a+w"), ran
    assert _prefs.same_folder(ran[0][2], other)
    # one read after the command; known-bad `fix_no_reread`: the box stays
    assert len(rig.copyto["asked"]) == asked + 1
    assert _prefs.shown(dialog, "copyto_permissions_box") is False
    assert _prefs.calls(rig, "show_notification") == 0
    refusing.append(True)
    rig.copyto["state"] = (False, False, True)
    chooser.set_folder(chooser.get_folder())
    chooser.on_change()
    fix.click()
    assert len(ran) == 2
    notes = [call for call in rig.engine.calls if call[0] == "show_notification"]
    assert len(notes) == 1, notes
    assert notes[0][1][0] == "Could not adjust permissions"
    assert str(other) in notes[0][1][1], notes[0][1]  # the wording is open
    assert _prefs.shown(dialog, "copyto_permissions_box") is True


@pytest.mark.parametrize("case", ["copyto_reads", "fix_unsupported"])
def test_cz01_copyto_held(case, make, tmp_path, monkeypatch, caplog):
    """CZ-01: the copy-to folder state is read once per event and held.
    [copyto_reads] `customize.copyto_state` is the counter of `_prefs.copyto_fixture`. One
    call at the load. With the state behind the counter changed: 0 calls during three
    `Binder.evaluate()`, a toggle of `copyto_enabled` off and on and a selection in the
    sources table, and the five form rows show the triple read at the load. One call at a
    chosen folder (`set_folder`), one at `copyto_use_default`, one after the fix command;
    after each the rows show the triple of that read, and the fix mode is built from the
    held triple. Known-bad `read_in_predicate`. [fix_unsupported] `Util.superuser_exec`
    raising `PlatformUnsupported` (the `win32` branch, `variety/Util.py:739-740`): one
    record at WARNING with no `exc_info`, one notification titled `Could not adjust
    permissions` whose text holds no `sudo` and no `chmod`, the box still shown; a
    `RuntimeError` keeps the upstream text with `sudo chmod`. Known-bad
    `unsupported_as_error`."""
    import logging

    from PySide6.QtWidgets import QCheckBox, QPushButton

    from variety.Util import Util

    other = tmp_path / "copy here"
    other.mkdir()
    rig = make("copyto_enabled = True\ncopyto_folder = %s\n" % other)
    dialog, held = rig.prefs, rig.copyto
    chooser = dialog.find("folder_chooser_copyto")
    box = _dialogs.child(dialog, "copyto_enabled", QCheckBox)
    fix = _dialogs.child(dialog, "copyto_fix_permissions", QPushButton)
    use_default = _dialogs.child(dialog, "copyto_use_default", QPushButton)
    ran, raising = [], []

    def superuser_exec(*args):
        ran.append(args)
        if raising:
            raise raising[-1]
        held["state"] = _prefs.COPYTO_OK

    monkeypatch.setattr(Util, "superuser_exec", staticmethod(superuser_exec))

    def rows():
        return {name: _prefs.shown(dialog, name) for name in _prefs.COPYTO_DEPENDENTS}

    if case == "copyto_reads":
        assert box.isChecked() is True and len(held["asked"]) == 1, held["asked"]
        assert rows() == _prefs.copyto_visible(True, _prefs.COPYTO_OK)
        held["state"] = (True, False, False)
        for _pass in range(3):
            dialog.binder.evaluate()
        box.setChecked(False)
        box.setChecked(True)
        assert dialog.sources.model.rows, "the sources table is empty"
        dialog.sources.select(0)
        dialog.sources.cancel_preview()
        assert len(held["asked"]) == 1, held["asked"]
        assert rows() == _prefs.copyto_visible(True, _prefs.COPYTO_OK)
        second = tmp_path / "second"
        second.mkdir()
        chooser.set_folder(str(second))
        assert len(held["asked"]) == 2 and _prefs.same_folder(held["asked"][-1], second)
        chooser.on_change()
        assert len(held["asked"]) == 2
        assert rows() == _prefs.copyto_visible(True, (True, False, False))
        held["state"] = (False, False, True)
        use_default.click()
        assert len(held["asked"]) == 3
        assert _prefs.same_folder(held["asked"][-1], rig.copyto_default)
        assert rows() == _prefs.copyto_visible(True, (False, False, True))
        held["state"] = (True, True, True)  # not read before the command: the mode is `a+w`
        fix.click()
        assert len(ran) == 1 and ran[0][:2] == ("chmod", "a+w"), ran
        assert len(held["asked"]) == 4
        assert rows() == _prefs.copyto_visible(True, _prefs.COPYTO_OK)
        return
    from variety.platform import PlatformUnsupported

    held["state"] = (False, False, True)
    chooser.set_folder(chooser.get_folder())
    chooser.on_change()
    assert _prefs.shown(dialog, "copyto_permissions_box") is True
    raising.append(PlatformUnsupported("superuser_exec: no pkexec on Windows"))
    with caplog.at_level(logging.DEBUG, logger="variety"):
        caplog.clear()
        fix.click()
    records = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert [(r.levelno, bool(r.exc_info)) for r in records] == [(logging.WARNING, False)], [
        (r.levelname, r.getMessage(), r.exc_info) for r in records]
    notes = [call for call in rig.engine.calls if call[0] == "show_notification"]
    assert len(ran) == 1 and len(notes) == 1, (ran, notes)
    title, text = notes[0][1][0], notes[0][1][1]
    assert title == "Could not adjust permissions"
    assert "sudo" not in text and "chmod" not in text, text
    assert _prefs.shown(dialog, "copyto_permissions_box") is True
    raising.append(RuntimeError("no elevation"))
    fix.click()
    notes = [call for call in rig.engine.calls if call[0] == "show_notification"]
    assert len(notes) == 2 and "sudo chmod" in notes[1][1][1], notes


def test_cz01_copyto_state(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """CZ-01 [copyto_state] (upstream `:1258-1263`). The
    function itself, `customize.copyto_state(folder)` → `(under_encrypted, can_write,
    can_read)`, with `os.path.expanduser("~")` and `Util.is_home_encrypted` replaced. A
    writable folder → `(False, True, True)`. `os.access` refusing the folder →
    `(False, False, True)`. A folder that does not exist → `(False, False, True)` and no
    exception (known-bad `copyto_stat_raises`). `is_home_encrypted` True: a folder under
    the home folder written with the system's separator gives the value of the upstream
    expression `folder.startswith(home + "/")`, False (known-bad `encrypted_by_sep`:
    True); the same folder written `home + "/copy"` gives True; a folder outside the home
    folder False. A rig whose file holds `copyto_enabled = True` and a `copyto_folder`
    that does not exist builds the dialog with 0 alerts and 0 ERROR records."""
    import importlib
    import logging

    from variety.core.scheduler import ManualScheduler
    from variety.Util import Util

    customize = importlib.import_module("variety.qt.preferences.customize")
    home = tmp_path / "home"
    inside, outside, missing = home / "copy", tmp_path / "elsewhere", tmp_path / "gone"
    for folder in (inside, outside):
        folder.mkdir(parents=True)
    assert os.sep == "\\" and not missing.exists()
    real_expand, flag = os.path.expanduser, [False]
    monkeypatch.setattr(os.path, "expanduser",
                        lambda path: str(home) if path == "~" else real_expand(path))
    monkeypatch.setattr(Util, "is_home_encrypted", staticmethod(lambda: flag[0]))
    assert customize.copyto_state(str(outside)) == (False, True, True)
    assert customize.copyto_state(str(inside)) == (False, True, True)
    assert customize.copyto_state(str(missing)) == (False, False, True)
    flag[0] = True
    got = [customize.copyto_state(text)
           for text in (str(inside), str(home) + "/copy", str(outside), str(missing))]
    assert got == [(False, True, True), (True, True, True), (False, True, True),
                   (False, False, True)], got
    flag[0] = False
    _prefs.refuse_access(monkeypatch, outside)
    assert customize.copyto_state(str(outside)) == (False, False, True)

    records = []

    class _Errors(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    handler = _Errors(logging.ERROR)
    logging.getLogger("variety").addHandler(handler)
    os.makedirs(tmp_path / "profile" / "Copyto default", exist_ok=True)
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(),
                     conf="copyto_enabled = True\ncopyto_folder = %s\n" % missing)
    try:
        dialog = rig.prefs
        dialog.select_page(PAGE)
        rig.scheduler.advance(5000)
        assert (list(rig.shell.alerts), records) == ([], []), (rig.shell.alerts, records)
        assert _prefs.shown(dialog, "copyto_permissions_box") is True
        assert _prefs.shown(dialog, "copyto_write_permissions_warning") is True
    finally:
        logging.getLogger("variety").removeHandler(handler)
        rig.close()


def _lock_failures(rig):
    """[hidden]: the lines a rig whose platform cannot set the lock screen gives."""
    from PySide6.QtWidgets import QCheckBox

    from tests.qt import test_keys

    dialog, out = rig.prefs, []
    box = _dialogs.child(dialog, "change_lock_screen_box", QCheckBox)
    other = _dialogs.child(dialog, "copyto_enabled", QCheckBox)
    if _prefs.shown(dialog, "change_lock_screen_box") is not False:
        out.append("change_lock_screen_box: visible")
    members = test_keys.focus_chain(dialog)[0]
    assert other in members
    if box in members:
        out.append("change_lock_screen_box: in the Tab chain")
    return out


@pytest.mark.parametrize("case", ["hidden", "windows_caps"])
def test_ls01_lock_screen_box(case, make, monkeypatch):
    """LS-01. [hidden] on a platform with `lock_screen` False the check
    box `change_lock_screen_box` exists, is not visible and is outside the Tab chain, and
    its `check` row is in `Binder.rows()`; a file with `change_lock_screen = True` shows it
    checked and still holds True after an apply of `copyto_enabled`; with `lock_screen`
    True the box is visible, in the chain, and unchecking it writes False. Known-bad
    `lock_box_shown`: with the `VISIBILITY` row of the box removed from
    `bindings.VISIBILITY` a new rig gives both lines. [windows_caps] the capability set
    of `WindowsPlatform.capabilities()` (`variety/platform/windows/backend.py:126-128`,
    `lock_screen` False) passed to the builder's fake platform gives the hidden state."""
    from PySide6.QtWidgets import QCheckBox

    from variety.qt.preferences import bindings

    if case == "windows_caps":
        from variety.platform.windows.backend import WindowsPlatform

        caps = WindowsPlatform.capabilities(types.SimpleNamespace(_has_tool=lambda name: False))
        assert (caps.lock_screen, caps.slideshow, caps.fortune) == (False, False, False)
        rig = make(lock_screen=caps.lock_screen, slideshow=caps.slideshow,
                   fortune=caps.fortune)
        assert rig.platform.capabilities().lock_screen is False
        assert _lock_failures(rig) == []
        return
    rows = [row for row in bindings.VISIBILITY if row[0] == "change_lock_screen_box"]
    assert len(rows) == 1 and tuple(rows[0][1]) == (), rows
    rig = make("change_lock_screen = True\n")
    dialog = rig.prefs
    box = _dialogs.child(dialog, "change_lock_screen_box", QCheckBox)
    assert box.isChecked() is True
    assert _lock_failures(rig) == []
    assert "change_lock_screen" in {row.attr for row in dialog.binder.rows()}
    writes = _prefs.count_writes(monkeypatch)
    applied = _applier(rig, writes)
    _dialogs.child(dialog, "copyto_enabled", QCheckBox).setChecked(True)
    applied(1)
    now = _prefs.file_options()
    assert (now.copyto_enabled, now.change_lock_screen) == (True, True)
    rig.close()

    able = make("change_lock_screen = True\n", lock_screen=True)
    box = _dialogs.child(able.prefs, "change_lock_screen_box", QCheckBox)
    assert _lock_failures(able) == ["change_lock_screen_box: visible",
                                    "change_lock_screen_box: in the Tab chain"]
    box.setChecked(False)
    able.scheduler.advance(bindings.FAST_MS)
    assert _prefs.file_options().change_lock_screen is False
    able.close()

    monkeypatch.setattr(bindings, "VISIBILITY", [
        row for row in bindings.VISIBILITY if row[0] != "change_lock_screen_box"])
    bad = make("change_lock_screen = True\n")
    assert _lock_failures(bad) == ["change_lock_screen_box: visible",
                                   "change_lock_screen_box: in the Tab chain"]
