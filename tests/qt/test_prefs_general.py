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

"""AU-01, GEN-01, OC-01, TSP-01: the General page of Preferences, first half
(`variety/data/ui/PreferencesVarietyDialog.ui:176-725`, `:16-41` time units; upstream
`variety/PreferencesVarietyDialog.py:133-140` load, `:402-472` add menu, `:956-968` apply,
`:1155-1168` autostart and the interval's sensitivity, `:1189-1192` internet toggle;
`variety/platform/base.py:255`, `:262` autostart members; `variety/qt/shell.py:245-259` text
size). Every dialog is built by `_builder.build_prefs` on a profile under `tmp_path`
and shown offscreen alone.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- The dialog is the `Shell`'s (`Shell.preferences()`; `rig.prefs`). `dialog.find(id)` gives
  the part of an id (`dialog.parts`), else the widget; `dialog.caps` is the platform's
  capabilities.
- Page `general_tab_box` holds by `objectName`: `autostart`, `change_enabled`,
  `change_on_start`, `internet_enabled` (`QCheckBox`; the GtkSwitch is a check box),
  `change_interval_text` (`QLineEdit`), `change_interval_time_unit` (`QComboBox`; item texts
  seconds, minutes, hours, days with item data 1, 60, 3600, 86400) and
  `favorites_folder_chooser` (`QPushButton` under a `FolderChooser`, the part of that id).
  The sources table, its buttons and `add_button` are tested in
  `tests/qt/test_prefs_sources.py`.
- Text size (no Glade origin), below `autostart`: `text_size_system` (`QCheckBox` "Use
  the Windows text size"), `text_size_label` (`QLabel` "Text size:", buddy of the slider),
  `text_size_percent` (`QSlider`, 100 to 225, single step 5, page step 25), `text_size_value`
  (`QLabel`, "<percent> %"). Box checked: the slider is disabled and shows the system
  percent. Box unchecked: the slider is enabled and holds `options.text_size_percent`. The
  enabled state is the `bindings.SENSITIVITY` row `("text_size_percent",
  ("text_size_system",), <predicate>)`.
- `bindings.TABLE` rows on `general_tab_box`: `change_enabled`,
  `change_on_start`, `internet_enabled` (`check`), `change_interval` (`time`, `slow`, minimum
  5), `favorites_folder` (`part`), `text_size_system` and `text_size_percent` (source
  `added`), and one `custom` row with `attr` None, ids `("autostart",)`, source `platform`.
  `bindings.ADDED_OPTIONS` is `("text_size_system", "text_size_percent")`. A `custom` row's
  `load` and `save` take `(binder, options)`.
- Autostart: `Binder.load()` checks the box with `platform.get_autostart(get_profile_path())`;
  the row's `after` (after `reload_config`, only while `facade.running`)
  calls `platform.set_autostart(checked, get_profile_path())` only when the box differs from
  the value loaded or last set (kept in `binder.state`).
- `error_favorites` (`QLabel`, right of `favorites_folder_chooser`): the text rule of
  upstream `:1207-1212`.
- `Binder.save()` writes `text_size_percent` only while `text_size_system` is unchecked and,
  after `reload_config` (the row's `after`), calls `shell.apply_text_size()`.
- `Shell.options_changed()`: an open Preferences dialog shows `facade.options.change_enabled`
  in `change_enabled`; no apply is posted.
"""

import ast
from pathlib import Path

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

CLONE = Path(__file__).resolve().parents[2]
QT = CLONE / "variety" / "qt"
PAGE = "general_tab_box"
UNITS = [("seconds", 1), ("minutes", 60), ("hours", 3600), ("days", 86400)]
BANNED = ("get_autostart_file_path", "is_home_encrypted")


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(conf="", **kwargs)` → a `build_prefs` rig on a `ManualScheduler` with the General
    page current; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler

    rigs = []

    def _make(conf="", **kwargs):
        kwargs.setdefault("scheduler", ManualScheduler())
        r = _prefs.rig(tmp_path / "profile", conf=conf, **kwargs)
        rigs.append(r)
        r.prefs.select_page(PAGE)
        return r

    yield _make
    for r in rigs:
        r.close()


def _loaded(rig):
    """The dialog once the load guard is over."""
    from variety.qt.preferences import bindings

    rig.scheduler.advance(bindings.LOADING_MS)
    assert rig.prefs.binder.loading is False
    return rig.prefs


def _sets(rig):
    return [call for call in rig.platform.calls if call[0] == "set_autostart"]


def _same_folder(a, b):
    import os

    return os.path.normcase(os.path.normpath(os.path.expanduser(str(a)))) == os.path.normcase(
        os.path.normpath(str(b)))


def banned_names(root):
    """`(file, line, name)` per name of `BANNED` in the `*.py` files under `root`: a bare
    name, an attribute or an imported name."""
    found = []
    for path in sorted(Path(root).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
            names = [getattr(node, "id", None), getattr(node, "attr", None)]
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name.split(".")[-1] for a in node.names]
            found += [(path.relative_to(root).as_posix(), node.lineno, name)
                      for name in names if name in BANNED]
    return sorted(found)


@pytest.mark.parametrize("case", ["load", "on", "unchanged", "ast"])
def test_au01_autostart(case, make, tmp_path, monkeypatch):
    """AU-01. [load] `autostart` shows `FakePlatform.get_autostart` of the process
    profile at each `reload()`. [on] box checked → one `set_autostart(True, <profile>)` at
    the apply, after `Options.write` and `reload_config` (upstream `:1132-1139`); a second
    apply with the box as it is → no further call; with the engine not
    running an apply writes the file and makes no platform call, and the next apply of a
    running engine makes it. [unchanged] an apply
    with the box untouched → one `write`, no `set_autostart`, for the stored value False and
    True. [ast] control first: a planted import of `get_autostart_file_path` and a planted
    `Util.is_home_encrypted()` are named; `variety/qt/**` holds neither name but the one
    call of `is_home_encrypted` in `preferences/customize.py`; the table
    holds one row with ids `("autostart",)`, `attr` None and source `platform`."""
    from variety.qt.preferences import bindings

    if case == "ast":
        planted = tmp_path / "planted"
        planted.mkdir()
        (planted / "planted.py").write_text(
            "from variety.profile import get_autostart_file_path\n"
            "if Util.is_home_encrypted():\n    pass\n", encoding="utf-8")
        assert banned_names(planted) == [("planted.py", 1, "get_autostart_file_path"),
                                         ("planted.py", 2, "is_home_encrypted")]
        # CZ-01 [copyto_state]: `customize.copyto_state`
        # keeps the upstream call (`variety/PreferencesVarietyDialog.py:1258`), once
        found = [(path, name) for path, _line, name in banned_names(QT)]
        assert found == [("preferences/customize.py", "is_home_encrypted")], found
        rows =[row for row in bindings.TABLE if row.ids == ("autostart",)]
        assert [(row.attr, row.source, row.tab) for row in rows] == [
            (None, "platform", PAGE)], rows
        return
    import variety.profile as profile_module
    from PySide6.QtWidgets import QCheckBox

    rig = make()
    profile = profile_module.get_profile_path()
    dialog = _loaded(rig)
    box = _dialogs.child(dialog, "autostart", QCheckBox)
    writes = _prefs.count_writes(monkeypatch)
    clock = rig.scheduler
    assert box.isChecked() is False and _sets(rig) == []
    if case == "load":
        rig.platform.set_autostart(True, profile)
        dialog.reload()
        assert box.isChecked() is True
        rig.platform.set_autostart(False, profile)
        dialog.reload()
        assert box.isChecked() is False
        clock.advance(5000)
        assert len(writes) == 0 and len(_sets(rig)) == 2  # the two calls of this test
    elif case == "on":
        from variety.Options import Options

        order, counted, real_set = [], Options.write, rig.platform.set_autostart
        monkeypatch.setattr(Options, "write", lambda self: order.append("write") or counted(self))
        monkeypatch.setattr(rig.engine, "reload_config",
                            lambda *args, **kwargs: order.append("reload_config"), raising=False)
        monkeypatch.setattr(rig.platform, "set_autostart", lambda enabled, path: order.append(
            "set_autostart") or real_set(enabled, path))
        box.setChecked(True)
        clock.advance(bindings.FAST_MS - 1)
        assert _sets(rig) == []
        clock.advance(1)
        assert _sets(rig) == [("set_autostart", (True, profile))], rig.platform.calls
        assert rig.platform.get_autostart(profile) is True
        # upstream `:1132-1139`: the write, `reload_config`, then the autostart call
        assert order == ["write", "reload_config", "set_autostart"], order
        dialog.binder.post(bindings.FAST_MS)
        clock.advance(bindings.FAST_MS)
        assert (len(writes), len(_sets(rig))) == (2, 1), (writes, _sets(rig))
        # the engine not running: the file is written and the platform is not called
        rig.engine.running = False
        box.setChecked(False)
        clock.advance(bindings.FAST_MS)
        assert (len(writes), len(_sets(rig))) == (3, 1), (writes, _sets(rig))
        assert rig.platform.get_autostart(profile) is True
        assert order[3:] == ["write", "reload_config", "write"], order
        rig.engine.running = True
        dialog.binder.post(bindings.FAST_MS)
        clock.advance(bindings.FAST_MS)
        assert _sets(rig)[1:] == [("set_autostart", (False, profile))], rig.platform.calls
        assert order[6:] == ["write", "reload_config", "set_autostart"], order
    else:
        dialog.binder.post(bindings.FAST_MS)
        clock.advance(bindings.FAST_MS)
        assert (len(writes), _sets(rig)) == (1, [])
        rig.platform.set_autostart(True, profile)
        dialog.reload()
        clock.advance(bindings.LOADING_MS)
        dialog.binder.post(bindings.FAST_MS)
        clock.advance(bindings.FAST_MS)
        assert (len(writes), len(_sets(rig))) == (2, 1)  # the one call of this test
        assert box.isChecked() is True


@pytest.mark.parametrize("case", ["units", "favorites"])
def test_gen01_general_controls(case, make, tmp_path, monkeypatch):
    """GEN-01. [units] `change_interval_time_unit` holds seconds, minutes, hours,
    days with 1, 60, 3600, 86400; a file with 7200 s shows "2" and hours, the default 300 s
    shows "5" and minutes. [favorites] a click on `favorites_folder_chooser` with
    `_blocking.get_existing_directory` replaced → `favorites_folder` in the file is the
    picked folder after 100 ms; a canceled pick (`""`) posts nothing; the least widths of
    the button and of the page body are equal for a path of 10 and of 300 characters, the
    tooltip holds the whole path, and at 640 x 312 the button shows the long path elided
    in the middle, no wider than the button; a pick of a folder that
    `os.access(folder, os.W_OK)` refuses shows "No write permissions" in `error_favorites`,
    right of the button, and is applied; a writable pick, Close and `reject` clear the label
    (upstream `:1207-1212`, `:927`). The case [internet]
    is `test_gen01_internet_menu` in `tests/qt/test_prefs_sources.py`."""
    from PySide6.QtWidgets import QComboBox, QLineEdit, QPushButton

    from variety.qt.preferences import bindings

    if case == "units":
        rig = make("change_interval = 7200\n")
        text = _dialogs.child(rig.prefs, "change_interval_text", QLineEdit)
        unit = _dialogs.child(rig.prefs, "change_interval_time_unit", QComboBox)
        assert [(unit.itemText(i), unit.itemData(i)) for i in range(unit.count())] == UNITS
        assert (text.text(), unit.currentData()) == ("2", 3600)
        rig.conf.write_text("", encoding="utf-8")
        rig.prefs.reload()
        assert (text.text(), unit.currentData()) == ("5", 60)
        return
    import os

    from variety.qt import _blocking

    rig = make()
    dialog = _loaded(rig)
    button = _dialogs.child(dialog, "favorites_folder_chooser", QPushButton)
    picked = tmp_path / "picked favorites"
    picked.mkdir()
    answers, asked = ["", str(picked)], []

    def get_existing_directory(parent, title, folder):
        asked.append((parent, title))
        return answers.pop(0)

    monkeypatch.setattr(_blocking, "get_existing_directory", get_existing_directory)
    writes = _prefs.count_writes(monkeypatch)
    button.click()
    rig.scheduler.advance(5000)
    assert (len(asked), len(writes)) == (1, 0)
    button.click()
    rig.scheduler.advance(bindings.FAST_MS - 1)
    assert len(writes) == 0
    rig.scheduler.advance(1)
    assert (len(asked), len(writes)) == (2, 1) and asked[1][0] is dialog, asked
    saved = os.path.expanduser(_prefs.file_options().favorites_folder)
    assert os.path.normcase(os.path.normpath(saved)) == os.path.normcase(str(picked)), saved
    # the least width of the page does not follow the path; the button
    # shows the path elided in the middle and the tooltip holds the whole path
    chooser, page = dialog.find("favorites_folder_chooser"), dialog.pages[PAGE]
    short, long = "C:\\" + "a" * 7, "C:\\" + "b" * 290 + "\\end123"
    assert (len(short), len(long)) == (10, 300)
    least = {}
    for folder in (short, long):
        chooser.set_folder(folder)
        least[len(folder)] = (button.minimumSizeHint().width(),
                              page.body.minimumSizeHint().width())
        assert button.toolTip() == folder
    assert least[10] == least[300], least
    assert button.sizeHint().width() > least[300][0], (button.sizeHint(), least)
    dialog.resize(640, 312)
    dialog.show()
    spin(timeout=0.05)
    text = button.text().replace("&&", "&")
    assert text != long and text.startswith("C:\\bbb") and text.endswith("\\end123"), text
    assert button.fontMetrics().horizontalAdvance(text) <= button.width(), (text, button.width())
    assert button.width() < button.sizeHint().width()
    assert _prefs.file_options().favorites_folder and len(writes) == 1  # no apply posted
    chooser.set_folder(short)
    spin(timeout=0.05)
    assert button.text() == short and button.toolTip() == short, button.text()
    # upstream `:1207-1212`, `:927`: a picked folder that cannot be
    # written shows "No write permissions" in `error_favorites`; a writable pick and a
    # close clear it; the pick is applied either way
    from PySide6.QtWidgets import QLabel

    error = _dialogs.child(dialog, "error_favorites", QLabel)
    locked = tmp_path / "locked favorites"
    locked.mkdir()
    real_access = os.access
    monkeypatch.setattr(os, "access", lambda path, mode, **kwargs: False if (
        os.path.normcase(str(path)) == os.path.normcase(str(locked))) else real_access(
            path, mode, **kwargs))
    assert (error.text(), error.isVisibleTo(dialog), page.isAncestorOf(error)) == (
        "", True, True)
    for folder, text in ((locked, "No write permissions"), (picked, ""),
                         (locked, "No write permissions")):
        answers.append(str(folder))
        count = len(writes)
        button.click()
        assert error.text() == text, (folder, error.text())
        rig.scheduler.advance(bindings.FAST_MS)
        assert len(writes) == count + 1
        assert _same_folder(_prefs.file_options().favorites_folder, folder)
    assert error.isVisibleTo(dialog) and error.geometry().left() > button.geometry().right()
    dialog.save.click()
    assert (dialog.isVisible(), error.text()) == (False, "")
    dialog.show()
    answers.append(str(locked))
    button.click()
    assert error.text() == "No write permissions"
    dialog.reject()
    assert (dialog.isVisible(), error.text()) == (False, "")


# ---- FB-01: folder button width ------------------------------------------------------------------

FOLDERS = {10: "C:\\" + "a" * 7, 60: "C:\\" + "c" * 50 + "\\end123",
           300: "C:\\" + "b" * 290 + "\\end123"}


@pytest.mark.parametrize("case", ["hint", "dialog"])
def test_fb01_folder_button_width(case, tmp_path, watchdog):  # noqa: F811
    """FB-01 (fails when `FolderButton.sizeHint()` is the hint of the whole path,
    `variety/qt/dialogs/folder_chooser.py`). [hint] a `FolderButton` under a
    `FolderChooser`: `sizeHint().width()` is one value for folders of 10, 60 and 300
    characters and is over `minimumSizeHint().width()`; shown at its hint with the
    300-character folder the text is elided in the middle, its advance is at most the
    button's width and the tooltip is the folder; with the 10-character folder the text is
    whole. [dialog] on a rig with the slideshow capability the four choosers of
    `dialog.parts` have a `FolderButton` (the copy-to chooser under two ids);
    `PreferencesDialog.sizeHint().width()` with each set to the 300-character folder equals
    the width with each set to the 10-character folder."""
    from PySide6.QtCore import QCoreApplication, QEvent

    from variety.qt.dialogs.folder_chooser import FolderButton, FolderChooser

    assert {size: len(folder) for size, folder in FOLDERS.items()} == {10: 10, 60: 60, 300: 300}
    if case == "hint":
        button = FolderButton()
        try:
            chooser = FolderChooser(button)
            hints = {}
            for size, folder in FOLDERS.items():
                chooser.set_folder(folder)
                hints[size] = button.sizeHint().width()
            assert len(set(hints.values())) == 1, hints
            assert hints[300] > button.minimumSizeHint().width(), (
                hints, button.minimumSizeHint())
            button.resize(button.sizeHint())
            button.show()
            long = FOLDERS[300]
            assert spin(lambda: button.isVisible() and button.text() != long, 2.0), button.text()
            text = button.text().replace("&&", "&")
            assert text.startswith("C:\\bbb") and text.endswith("123") and "\u2026" in text, text
            assert button.width() == hints[300], (button.width(), hints)
            assert button.fontMetrics().horizontalAdvance(text) <= button.width(), text
            assert button.toolTip() == long
            chooser.set_folder(FOLDERS[10])
            assert spin(lambda: button.text() == FOLDERS[10], 2.0), button.text()
            assert button.toolTip() == FOLDERS[10]
        finally:
            button.close()
            button.deleteLater()
        return
    from variety.core.scheduler import ManualScheduler

    rig = _prefs.rig(tmp_path / "profile", conf="", scheduler=ManualScheduler(),
                     slideshow=True)
    try:
        dialog = rig.prefs
        choosers = {name: part for name, part in dialog.parts.items()
                    if isinstance(getattr(part, "button", None), FolderButton)}
        # the copy-to chooser is one part under two ids
        assert sorted(choosers) == ["copyto_folder_chooser", "favorites_folder_chooser",
                                    "fetched_folder_chooser", "folder_chooser_copyto",
                                    "slideshow_custom_chooser"], sorted(dialog.parts)
        widths = {}
        for size in (10, 300, 10):
            for part in choosers.values():
                part.set_folder(FOLDERS[size])
                # an unshown dialog never activated its layouts, so a nested layout and each
                # layout item keep the hint they first computed: the page's layout is
                # activated and every widget up to the dialog drops its cached hint
                widget = part.button.parentWidget()
                widget.layout().activate()
                while widget is not dialog:
                    widget.updateGeometry()
                    widget = widget.parentWidget()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            pages = tuple(dialog.pages[name].sizeHint().width()
                          for name in ("general_tab_box", "slideshow_box", "fetch_box",
                                       "customize_box"))
            widths.setdefault(size, []).append((dialog.sizeHint().width(),) + pages)
        # the dialog's width and the widths of the four pages that hold a chooser
        assert widths[300] == widths[10][:1] and len(set(widths[10])) == 1, widths
    finally:
        rig.close()


def test_oc01_engine_side_toggle(make, monkeypatch):
    """OC-01 [change_enabled] (`variety/core/commands.py:344`).
    Preferences open, the engine's `options.change_enabled` flipped,
    `ui_port.options_changed()` → the box shows the engine's value and no apply is posted (0
    `write` after 1,000 ms); a later apply of another control writes the engine's value."""
    from PySide6.QtWidgets import QCheckBox

    from variety.qt.preferences import bindings

    rig = make("change_enabled = True\n")
    dialog = _loaded(rig)
    dialog.show()
    box = _dialogs.child(dialog, "change_enabled", QCheckBox)
    other = _dialogs.child(dialog, "change_on_start", QCheckBox)
    writes = _prefs.count_writes(monkeypatch)
    assert box.isChecked() is True and rig.engine.options.change_enabled is True
    rig.engine.options.change_enabled = False
    rig.port.options_changed()
    assert box.isChecked() is False
    rig.scheduler.advance(1000)
    assert len(writes) == 0
    assert _prefs.file_options().change_enabled is True
    other.setChecked(not other.isChecked())
    rig.scheduler.advance(bindings.FAST_MS)
    assert len(writes) == 1
    now = _prefs.file_options()
    assert (now.change_enabled, now.change_on_start) == (False, other.isChecked())


def _text_controls(dialog):
    from PySide6.QtWidgets import QCheckBox, QLabel, QSlider

    return (_dialogs.child(dialog, "text_size_system", QCheckBox),
            _dialogs.child(dialog, "text_size_label", QLabel),
            _dialogs.child(dialog, "text_size_percent", QSlider),
            _dialogs.child(dialog, "text_size_value", QLabel))


@pytest.mark.parametrize("case", ["controls", "sensitivity", "live", "follow_again",
                                  "system_shown"])
def test_tsp01_text_size(case, make, monkeypatch):
    """TSP-01. [controls] the four ids with their classes; the
    slider runs 100 to 225 with single step 5 and page step 25 and is the label's buddy;
    the box reads "Use the Windows text size" and is checked with default options; the
    value label reads "100 %". [sensitivity] `bindings.SENSITIVITY` holds one row for
    `text_size_percent`, controller `text_size_system`, enabled while the box is unchecked;
    box unchecked → the slider is enabled; checked → disabled.
    [live] box unchecked, slider to 150 → 100 ms later the application font is
    base × 1.5 with the dialog open, the file holds False and 150, and no General control
    in view is clipped. [follow_again] from that state, box checked → the font is base ×
    the fake system factor (1.25). [system_shown] fake system factor 1.5, box checked → the
    slider and the value label show 150, and an apply leaves `text_size_percent` in the file
    at 100."""
    from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QSlider, QWidget

    from variety.qt.preferences import bindings

    rig = make()
    if case == "system_shown":
        rig.platform.set_text_scale(1.5)
        rig.prefs.reload()
    dialog = _loaded(rig)
    box, label, slider, value = _text_controls(dialog)
    clock = rig.scheduler
    if case == "controls":
        assert (type(box), type(label), type(slider), type(value)) == (
            QCheckBox, QLabel, QSlider, QLabel)
        assert (slider.minimum(), slider.maximum(), slider.singleStep(),
                slider.pageStep()) == (100, 225, 5, 25)
        assert label.buddy() is slider and label.text().replace("&", "") == "Text size:"
        assert box.text().replace("&", "") == "Use the Windows text size"
        assert (box.isChecked(), slider.value(), value.text()) == (True, 100, "100 %")
        assert slider.isEnabled() is False
        page = dialog.pages[PAGE]
        assert all(page.isAncestorOf(w) for w in (box, label, slider, value))
        return
    if case == "sensitivity":
        rows = [row for row in bindings.SENSITIVITY if row[0] == "text_size_percent"]
        assert [tuple(row[1]) for row in rows] == [("text_size_system",)], rows
        assert (rows[0][2]({"text_size_system": True}),
                rows[0][2]({"text_size_system": False})) == (False, True)
        box.setChecked(False)
        assert slider.isEnabled() is True
        box.setChecked(True)
        assert slider.isEnabled() is False
        return
    if case == "system_shown":
        assert (box.isChecked(), slider.value(), value.text()) == (True, 150, "150 %")
        dialog.binder.post(bindings.FAST_MS)
        clock.advance(bindings.FAST_MS)
        now = _prefs.file_options()
        assert (now.text_size_system, now.text_size_percent) == (True, 100)
        return
    # the engine of a running host holds the options the apply wrote (`reload_config`)
    monkeypatch.setattr(rig.engine, "reload_config", lambda *args, **kwargs: setattr(
        rig.engine, "options", _prefs.file_options()), raising=False)
    base = QApplication.font().pointSizeF()
    assert base > 0
    dialog.show()
    spin(timeout=0.05)
    box.setChecked(False)
    slider.setValue(150)
    clock.advance(bindings.FAST_MS)
    now = _prefs.file_options()
    assert (now.text_size_system, now.text_size_percent) == (False, 150)
    assert abs(QApplication.font().pointSizeF() - base * 1.5) < 0.01, QApplication.font()
    assert dialog.isVisible() and value.text() == "150 %"
    if case == "live":
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "capture_screens_for_tsp01", CLONE / "scripts" / "qt" / "capture_screens.py")
        capture_screens = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(capture_screens)
        page = dialog.pages[PAGE]

        def clipped():
            return [w.objectName() or type(w).__name__ for w in page.findChildren(QWidget)
                    if w.isVisibleTo(dialog) and capture_screens._in_viewport(w, dialog)
                    and capture_screens._text_clipped(w)]

        # the layout follows the font change over several event passes: wait for it, 2 s at
        # most (a fixed 50 ms left 9 widgets clipped in 1 of 4 full QT runs with four
        # built pages)
        spin(lambda: clipped() == [], timeout=2.0)
        assert clipped() == [], clipped()
        return
    rig.platform.set_text_scale(1.25)
    box.setChecked(True)
    clock.advance(bindings.FAST_MS)
    assert _prefs.file_options().text_size_system is True
    assert abs(QApplication.font().pointSizeF() - base * 1.25) < 0.01, QApplication.font()
    assert (slider.isEnabled(), slider.value(), value.text()) == (False, 125, "125 %")
