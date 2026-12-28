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

"""SRC-01, AM-01: the sources table and the add and remove menus of the General page
(`variety/data/ui/PreferencesVarietyDialog.ui:105-116` `sources_model` and its three
`delayed_apply` signals, `:430` `sources`, `:503-580` the five buttons; upstream
`variety/PreferencesVarietyDialog.py:289-295` load, `:402-472` add menu, `:474-508` remove
menu, `:510-541` toggle and the refresher rule, `:608-667` the image and folder pickers,
`:669-705` `add_sources`, `:707-715` `focus_source_and_image`, `:717-735` remove, `:737-785`
edit, open folder and use, `:792-839` selection and the row forms, `:890-896`, `:919-924`
the add dialogs, `:966-976` the write; `variety/platform/base.py:254` `open_path`;
`variety/VarietyWindow.py:2019-2027` at `07dab4c`). Every dialog is built by
`_builder.build_prefs` on a profile under `tmp_path` and shown offscreen alone. The file's
`[sources]` section and the three configurable sources come from `_prefs.source_fixture`.

Interface this suite fixes, on top of `tests/qt/_prefs.py` and
`tests/qt/test_prefs_general.py`:
- `sources`: a `QAbstractItemView` on `general_tab_box` over a model of three columns with
  the header texts Enabled, Type, Location. One row per `options.sources` entry whose type
  is in `Options.get_all_supported_source_types()`, in file order: column 0 carries the
  enabled flag as `CheckStateRole` and a non-empty `AccessibleTextRole`, column 1 the type,
  column 2 the location, or `Texts.SOURCES[type][1]` for a type of `Texts.SOURCES`. Whole
  rows are selected, several at a time. `tabKeyNavigation()` is False. A load clears the
  selection. An entry of any other type is kept and written back after the rows.
- `bindings.TABLE` holds one `part` row `sources` on `general_tab_box`, `fast`; the part's
  `save` writes the rows in table order (a `Texts.SOURCES` type with
  `Texts.SOURCES[type][0]`), then the kept entries. A user change of a check cell, a row
  added, a row removed and a location edited each post the apply (`FAST_MS`).
- A check cell set on for the type of a refresher of `Options.SIMPLE_DOWNLOADERS`: with
  `change_enabled` off or the interval above the refresher's, `change_enabled` is checked,
  the interval is lowered to it and `facade.show_notification(<the downloader's
  description>, <text>)` is called once (`:515-541`).
- `open_folder`, `edit_source`, `remove_sources`, `use_button`: `QPushButton`s, enabled by
  the manifest rules at `:797-832` through `bindings.SENSITIVITY` (PFS-01). `open_folder`
  reads "View Image" while the one selected row is an image, else "Open Folder".
- `open_folder` clicked with one row selected: one `platform.open_path(path)`: the real path
  of the location for a local type, `facade.options.favorites_folder` or `.fetched_folder`
  for those two, else `facade.get_folder_of_source(source)`. No `subprocess` call.
- `use_button` clicked: the selected rows are the enabled rows (`:762-771`).
- `sources` double-clicked on a row, or `edit_source` clicked with one row selected, the
  row of an editable type: an `AddWallhavenDialog` (type `wallhaven`) or an
  `AddConfigurableDialog` with the Preferences dialog as parent, the source of
  `Options.CONFIGURABLE_IMAGE_SOURCES_MAP` and the row's location in `query`, opened
  non-modal to the event loop (`open()`); a valid run writes the final query into the
  row's location. `AddWallhavenDialog` takes the stored key,
  `facade.options.wallhaven_api_key`, and writes nothing; after a valid run its opener
  calls `Binder.write("wallhaven_api_key", <the dialog's api_key>)`: one `Options.write`
  on the GUI thread, then one `facade.reload_config()`. A link
  of either add dialog goes out through the Preferences dialog's `link_activated`.
- `add_button.menu()`: a `QMenu` `add_menu`, a child of the button, with `toolTipsVisible()`;
  entries `add_menu_<name>` in the order Images, Folders, Sequential Albums (order by
  filename), Sequential Albums (order by date), the separator `add_menu_separator`, then
  the configurable sources by name; `text()` is the name and `toolTip()` the description
  (upstream's second label line; `get_ui_short_description()` for a source, `:445`). An
  entry of a source that needs the internet is disabled while `internet_enabled` is
  unchecked. Images: `_blocking.get_open_file_names(<dialog>,
  "Add Images", <folder>, <filter with the six upstream patterns>)`; the files that are
  images go to `add_sources("image", ...)`. Folders and the two album entries:
  `_blocking.get_existing_directory(<dialog>, <the upstream title>, <folder>)`, one folder a
  pick (upstream's chooser takes several). A configurable entry opens
  the add dialog of that source; a valid run calls `add_sources(type, [final query])`.
- `remove_sources.menu()`: a `QMenu` `remove_menu`, a child of the button, with
  `remove_menu_keep_files` and `remove_menu_delete_files`, texts in the singular with one
  row selected, else the plural (`:484-502`); current after every selection change. The
  first removes the selected rows of a removable type; the second first calls
  `facade.delete_files_of_source(source)` for each selected row of an editable type.
- `PreferencesDialog.add_sources(type, locations) -> int` (upstream `:669-705`): clears the
  selection; a location already in a row of that type enables and selects that row; a new
  one appends `[True, type, location]` (a local path normalized) and selects it; returns
  the count of new rows. `Shell.add_sources` forwards to the Preferences dialog.
- `PreferencesDialog.focus_source(source)`: the General page is current and the row whose
  type and location equal the source's is the selection. `Shell.show_preferences(
  focus_current=True)` calls it with `facade.get_source()`; for None it calls
  `facade.show_notification("Current wallpaper is not in the image sources")` and shows no
  dialog.
"""

import os

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

PAGE = "general_tab_box"
BUTTONS = ("use_button", "edit_source", "open_folder", "remove_sources")
FIXED = (("Images", "Add individual wallpaper images"),
         ("Folders", "Searched recursively for up to 10000 images, shown in random order"),
         ("Sequential Albums (order by filename)",
          "Searched recursively for images, shown in sequence (by filename)"),
         ("Sequential Albums (order by date)",
          "Searched recursively for images, shown in sequence (by file date)"))
FOLDER_ENTRIES = (
    ("Folders", "folder",
     "Add Folders - Only add the root folders, subfolders are searched recursively"),
    ("Sequential Albums (order by filename)", "album (by filename)",
     "Add Sequential Albums (ordered by filename). Subfolders are searched recursively."),
    ("Sequential Albums (order by date)", "album (by date)",
     "Add Sequential Albums (ordered by date). Subfolders are searched recursively."))
NOT_A_SOURCE = "Current wallpaper is not in the image sources"


@pytest.fixture
def make(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """`make(extra="", downloaders=(), **kwargs)` → a `build_prefs` rig on a
    `ManualScheduler` whose file is `extra` (top-level options) plus the `[sources]`
    section of `_prefs.source_fixture` (`downloaders` as its simple downloaders),
    with the fixture as `rig.fx` and the General page current; closed at teardown."""
    from variety.core.scheduler import ManualScheduler

    rigs = []

    def _make(extra="", downloaders=(), **kwargs):
        fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture", downloaders)
        kwargs.setdefault("scheduler", ManualScheduler())
        r = _prefs.rig(tmp_path / "profile", conf=extra + fx.conf, **kwargs)
        rigs.append(r)
        r.fx = fx
        if r.prefs is not None:
            r.prefs.select_page(PAGE)
        return r

    yield _make
    for r in rigs:
        r.close()


def _loaded(rig, dialog=None):
    """The dialog once the load guard is over."""
    from variety.qt.preferences import bindings

    dialog = rig.prefs if dialog is None else dialog
    rig.scheduler.advance(bindings.LOADING_MS)
    assert dialog.binder.loading is False
    return dialog


def _button(dialog, name):
    from PySide6.QtWidgets import QPushButton

    return _dialogs.child(dialog, name, QPushButton)


def _enabled(dialog, names=BUTTONS):
    return {name: _button(dialog, name).isEnabled() for name in names}


def _want_rows(fx, **changed):
    """The table rows of the fixture file; `changed` maps a row key to its enabled flag."""
    return [(changed.get(key, enabled), kind, fx.shown[key])
            for key, enabled, kind in _prefs.SOURCE_ROWS]


def _file_sources():
    return [list(source) for source in _prefs.file_options().sources]


def _applied(rig, writes, count):
    """The pending apply runs at `FAST_MS` and not before: `count` writes after it."""
    from variety.qt.preferences import bindings

    rig.scheduler.advance(bindings.FAST_MS - 1)
    assert len(writes) == count - 1, len(writes)
    rig.scheduler.advance(1)
    assert len(writes) == count, len(writes)


def _tops(name):
    from PySide6.QtWidgets import QApplication

    return [w for w in QApplication.topLevelWidgets()
            if w.objectName() == name and w.isVisible()]


def _closed(child):
    """An add dialog is closed when it is hidden; its opener may have deleted it by then
    (`variety/qt/dialogs/add_by_query.py`, "its opener calls `deleteLater()`")."""
    from shiboken6 import isValid

    return not isValid(child) or not child.isVisible()


def _pump(rig, done, timeout=5.0):
    """Run the scheduler's due calls (the post of the add dialog's worker) until `done()`."""
    def step():
        rig.scheduler.run_pending()
        return done()

    return spin(step, timeout=timeout)


def _same_path(a, b):
    def norm(p):
        return os.path.normcase(os.path.normpath(os.path.expanduser(p)))

    return norm(a) == norm(b)


class _Refresher:
    """A simple downloader that refreshes: the four members `:515-541` call."""

    def get_source_type(self):
        return "online"

    def is_refresher(self):
        return True

    def get_refresh_interval_seconds(self):
        return 120

    def get_description(self):
        return "Online picture of the day"


@pytest.mark.parametrize("case", ["load", "toggle", "edit_configurable", "edit_wallhaven",
                                  "open_folder", "use", "remove", "add_dedupe", "focus",
                                  "refresh"])
def test_src01_sources_table(case, make, tmp_path, monkeypatch):
    """SRC-01. [load] the seven supported rows of the fixture file in order with
    their flags, types and Location texts, the three header texts, no selection and the
    four buttons disabled; the header does not highlight its sections
    and each cell's size hint is the base delegate's, wider by
    2 x (`PM_FocusFrameHMargin` + 1); shown at 640 x 312 the
    table keeps its header and three rows and no cell is painted cut
    (`_cells_clipped` of the capture script, with its two controls under the application
    style and `windows11`); an apply with nothing changed writes the
    seven rows and then the entry of the unsupported type; Zero: a file with an empty
    `[sources]` section and
    `Options.parse_autosources` replaced (it appends `favorites` and `fetched` to any
    file) → 0 rows, the four buttons disabled. [toggle] the check cell of `folder_b` set on
    → one write at 100 ms, the flag in the file, no notification; then with a refresher
    downloader of the type `online`, `change_enabled` False and 600 s in the file: the
    cell of `online` set on → `change_enabled` checked, the interval shows 2 minutes, one
    `show_notification`, and one write inside 1,000 ms holds True, 120 and the flag; off
    and on again → no second notification. [edit_configurable] a double-click on the
    `online` row → one visible `add_configurable_dialog`, child of the Preferences dialog,
    with the fixture source and `sunsets` in `query`; `dawn` typed and `btn_ok` → the
    dialog closes, the row reads `dawn`, the file holds it after one write; a double-click
    on a folder row opens nothing; `edit_source` with the row selected opens the dialog
    again and Cancel changes nothing. [edit_wallhaven] `edit_source` on the `wallhaven` row
    → one `add_wallhaven_dialog` with `mountains` in `query` and the engine options' key in
    `apikey`; Cancel → no write. Opened again: a link of the dialog →
    one `open_url` on the platform; a new key and `peaks` typed, `btn_ok` → `validate` got
    the typed key, the dialog closes, one `Options.write` on the main thread holds the key,
    one `reload_config`, the row reads `peaks`; the row's apply is a second write 100 ms
    later and the file holds the row and the key. [open_folder] one `open_path` per click:
    the real path of a folder row; of an image row, the button reading "View Image"; the favorites and
    fetched folders of the engine's options; `get_folder_of_source` of the `online` row;
    no `subprocess.Popen` and no `os.startfile` call. [use] `folder_b` selected, Use → it is
    the one enabled row, `use_button` is disabled, one write, no notification; then, with a
    refresher downloader of the type `online`, `change_enabled` False and 600 s in the
    file, the disabled `online` row selected, Use → `change_enabled` checked, the interval
    shows 2 minutes, one `show_notification`, and a second write holds True, 120 and
    `online` as the one enabled supported row.
    [remove] two removable rows
    selected, `remove_menu_keep_files` → both gone, no `delete_files_of_source`, one write;
    the `online` row selected, `remove_menu_delete_files` → one `delete_files_of_source`
    with that source, the row gone, a second write. [add_dedupe] on the `Shell`'s dialog:
    `add_sources("folder", [<folder_b>, <new>])` → 1, one new row, `folder_b` enabled, both
    rows selected, one write; the same call again → 0 and the same rows;
    `ui_port.add_sources` with a second new folder → 1. [focus]
    `Shell.show_preferences(focus_current=True)` with another page current: the General
    page is current and the row of `facade.get_source()` is the selection, for a folder
    source, a source whose enabled flag differs and the favorites source; `get_source()`
    None with the dialog hidden → one `show_notification` with the upstream text and the
    dialog stays hidden (upstream `VarietyWindow.py:2019-2023` at `07dab4c`).
    [refresh] a load clears the
    selection and disables the four buttons; 20 loads → the same row count and the same
    number of widgets in `QApplication.allWidgets()`."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit

    from variety.Options import Options
    from variety.qt.preferences import bindings

    if case in ("add_dedupe", "focus"):
        rig = make(dialog=False)
        fx = rig.fx
        asked = []
        answers = [[True, "folder", fx.locations["folder_a"]], [True, "online", "sunsets"],
                   [False, "favorites", "The Favorites folder"], None]
        rig.engine.get_source = lambda file=None: asked.append(file) or answers[len(asked) - 1]
        rig.shell.show_preferences()
        dialog = rig.shell._windows["preferences"]
        _loaded(rig, dialog)
        view = _prefs.sources_view(dialog)
        if case == "focus":
            for want in ("folder_a", "online", "favorites"):
                dialog.hide()
                dialog.select_page("effects_box")
                rig.shell.show_preferences(focus_current=True)
                assert dialog.isVisible()
                assert dialog.notebook.currentWidget().objectName() == PAGE, want
                assert _prefs.selected_rows(view) == [_prefs.ROW[want]], want
            assert _prefs.calls(rig, "show_notification") == 0
            dialog.hide()
            rig.shell.show_preferences(focus_current=True)
            shown = [c for c in rig.engine.calls if c[0] == "show_notification"]
            assert len(asked) == 4 and [c[1][0] for c in shown] == [NOT_A_SOURCE], shown
            assert dialog.isVisible() is False  # no dialog for no source
            return
        writes = _prefs.count_writes(monkeypatch)
        new = tmp_path / "fixture" / "walls c"
        new.mkdir()
        both = [fx.locations["folder_b"], str(new)]
        assert dialog.add_sources("folder", both) == 1
        want = _want_rows(fx, folder_b=True) + [(True, "folder", os.path.normpath(str(new)))]
        assert _prefs.table_rows(view) == want
        assert _prefs.selected_rows(view) == [_prefs.ROW["folder_b"], 7]
        _applied(rig, writes, 1)
        assert [True, "folder", os.path.normpath(str(new))] in _file_sources()
        assert dialog.add_sources("folder", both) == 0
        assert _prefs.table_rows(view) == want
        other = tmp_path / "fixture" / "walls d"
        other.mkdir()
        assert rig.port.add_sources("folder", [str(other)]) == 1
        assert rig.port.add_sources("folder", [str(other)]) == 0
        assert len(_prefs.table_rows(view)) == 9
        _applied(rig, writes, 2)
        assert [True, "folder", os.path.normpath(str(other))] in _file_sources()
        return
    if case in ("toggle", "use"):
        rig = make("change_enabled = False\nchange_interval = 600\n",
                   downloaders=[_Refresher()])
    else:
        rig = make()
    fx = rig.fx
    dialog = rig.prefs
    view = _prefs.sources_view(dialog)
    model = view.model()
    if case == "load":
        assert _prefs.table_rows(view) == _want_rows(fx)
        assert model.columnCount() == 3
        assert [model.headerData(c, Qt.Orientation.Horizontal) for c in range(3)] == [
            "Enabled", "Type", "Location"]
        assert dialog.pages[PAGE].isAncestorOf(view)
        assert _prefs.selected_rows(view) == []
        assert _enabled(dialog) == {name: False for name in BUTTONS}
        assert _button(dialog, "add_button").isEnabled() is True
        # no header label turns bold with a selection
        assert view.horizontalHeader().highlightSections() is False
        # `windows11` paints a cell's text in 6 px less
        # than the base hint at PM_FocusFrameHMargin 2; the view's delegate adds two margins
        from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

        base, option = QStyledItemDelegate(view), QStyleOptionViewItem()
        view.initViewItemOption(option)
        margin = view.style().pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, option,
                                          view) + 1
        assert margin > 0
        for row in range(model.rowCount()):
            for column in range(3):
                index = model.index(row, column)
                got = view.itemDelegateForIndex(index).sizeHint(option, index)
                want = base.sizeHint(option, index)
                assert (got.width(), got.height()) == (want.width() + 2 * margin,
                                                       want.height()), (row, column)
        base.deleteLater()
        # the table is never lower than its header and three rows
        floor = (view.horizontalHeader().sizeHint().height()
                 + 3 * view.verticalHeader().defaultSectionSize() + 2 * view.frameWidth())
        assert view.verticalHeader().defaultSectionSize() > 0
        assert view.minimumSizeHint().height() == floor, (view.minimumSizeHint(), floor)
        dialog.resize(640, 312)
        dialog.show()
        spin(timeout=0.05)
        assert view.height() >= floor, (view.height(), floor)
        # no cell is painted cut, read by the capture script's
        # key. Controls under each style: the Type column at half its hint lists its seven
        # cells; sized from a hint under its text it lists each cell wider than the column
        from tests.qt import test_capture_screens as capture_tests

        clipped = capture_tests._module()._cells_clipped
        assert model.rowCount() == 7
        for style in capture_tests._styles():
            if style is not None:
                view.setStyle(style)
                view.horizontalHeader().setStyle(style)
            whole, half, short, wanted, after = capture_tests._cells_controls(clipped, view)
            name = view.style().name()
            assert (whole, after) == ([], []), (name, whole, after)
            assert half == [[row, 1] for row in range(7)], (name, half)
            assert wanted and all(cell in short for cell in wanted), (name, short, wanted)
            view.setStyle(None)
            view.horizontalHeader().setStyle(None)
        dialog.hide()
        _loaded(rig)
        writes = _prefs.count_writes(monkeypatch)
        dialog.binder.post(bindings.FAST_MS)
        _applied(rig, writes, 1)
        want = [[enabled, kind, fx.locations[key]] for key, enabled, kind in _prefs.SOURCE_ROWS]
        assert _file_sources() == want + [[True, "gone_type", "kept"]]
        monkeypatch.setattr(Options, "parse_autosources", lambda self: None)
        rig.conf.write_text("[sources]\n", encoding="utf-8")
        assert _prefs.file_options().sources == []
        _prefs.select_rows(view, ["folder_a"])
        dialog.reload()
        assert _prefs.table_rows(_prefs.sources_view(dialog)) == []
        assert _enabled(dialog) == {name: False for name in BUTTONS}
        return
    _loaded(rig)
    writes = _prefs.count_writes(monkeypatch)
    if case == "toggle":
        _prefs.set_row_enabled(view, "folder_b", True)
        _applied(rig, writes, 1)
        now = _prefs.file_options()
        assert [s[0] for s in now.sources if s[2] == fx.locations["folder_b"]] == [True]
        assert (now.change_enabled, now.change_interval) == (False, 600)
        assert _prefs.calls(rig, "show_notification") == 0
        _prefs.set_row_enabled(view, "online", True)
        box = _dialogs.child(dialog, "change_enabled", QCheckBox)
        text = _dialogs.child(dialog, "change_interval_text", QLineEdit)
        unit = _dialogs.child(dialog, "change_interval_time_unit", QComboBox)
        assert (box.isChecked(), text.text(), unit.currentData()) == (True, "2", 60)
        shown = [c for c in rig.engine.calls if c[0] == "show_notification"]
        assert len(shown) == 1 and shown[0][1][0] == "Online picture of the day", shown
        assert "2 minutes or less" in shown[0][1][1], shown
        rig.scheduler.advance(bindings.SLOW_MS)
        assert len(writes) == 2, len(writes)
        now = _prefs.file_options()
        assert (now.change_enabled, now.change_interval) == (True, 120)
        assert [s[0] for s in now.sources if s[1] == "online"] == [True]
        _prefs.set_row_enabled(view, "online", False)
        _prefs.set_row_enabled(view, "online", True)
        assert _prefs.calls(rig, "show_notification") == 1
        return
    if case in ("edit_configurable", "edit_wallhaven"):
        dialog.show()
        spin(timeout=0.05)
        rig.engine.options.wallhaven_api_key = "key-123"
        if case == "edit_wallhaven":
            _prefs.select_rows(view, ["wallhaven"])
            _button(dialog, "edit_source").click()
            tops = _tops("add_wallhaven_dialog")
            assert len(tops) == 1 and _tops("add_configurable_dialog") == [], tops
            child = tops[0]
            assert child.parentWidget() is dialog
            assert child.source is fx.sources["wallhaven"]
            assert (child.query.text(), child.apikey.text()) == ("mountains", "key-123")
            child.btn_cancel.click()
            assert spin(lambda: _closed(child))
            rig.scheduler.advance(bindings.SLOW_MS)
            assert len(writes) == 0 and _prefs.table_rows(view) == _want_rows(fx)
            # the opener writes the key, on the main thread
            import threading

            threads, counted = [], Options.write
            monkeypatch.setattr(Options, "write", lambda self: threads.append(
                threading.current_thread()) or counted(self))
            _button(dialog, "edit_source").click()
            tops = _tops("add_wallhaven_dialog")
            assert len(tops) == 1, tops
            child = tops[0]
            child.link_activated.emit("https://wallhaven.cc/settings/account")
            opened = [c[1] for c in rig.platform.calls if c[0] == "open_url"]
            assert opened == [("https://wallhaven.cc/settings/account",)], opened
            child.apikey.setText(" key-456 ")
            child.query.setText("peaks")
            child.btn_ok.click()
            assert _pump(rig, lambda: _closed(child))
            assert fx.sources["wallhaven"].validated == [("peaks", {"api_key": "key-456"})]
            assert len(writes) == 1 and threads == [threading.main_thread()], threads
            assert _prefs.file_options().wallhaven_api_key == "key-456"
            assert _prefs.calls(rig, "reload_config") == 1
            rows = _want_rows(fx)
            rows[_prefs.ROW["wallhaven"]] = (False, "wallhaven", "peaks")
            assert _prefs.table_rows(view) == rows
            _applied(rig, writes, 2)
            assert [False, "wallhaven", "peaks"] in _file_sources()
            assert _prefs.file_options().wallhaven_api_key == "key-456"
            return
        view.doubleClicked.emit(model.index(_prefs.ROW["folder_a"], 2))
        view.doubleClicked.emit(model.index(_prefs.ROW["favorites"], 0))
        assert _tops("add_configurable_dialog") + _tops("add_wallhaven_dialog") == []
        view.doubleClicked.emit(model.index(_prefs.ROW["online"], 2))
        tops = _tops("add_configurable_dialog")
        assert len(tops) == 1, tops
        child = tops[0]
        assert child.parentWidget() is dialog and child.source is fx.sources["online"]
        assert child.windowTitle() == "Variety - add Online source"
        assert child.query.text() == "sunsets"
        child.query.setText("  dawn  ")
        child.btn_ok.click()
        assert _pump(rig, lambda: _closed(child))
        assert fx.sources["online"].validated == [("dawn", {})]
        rows = _want_rows(fx)
        rows[_prefs.ROW["online"]] = (False, "online", "dawn")
        assert _prefs.table_rows(view) == rows
        _applied(rig, writes, 1)
        assert [False, "online", "dawn"] in _file_sources()
        assert [s for s in _file_sources() if s[2] == "sunsets"] == []
        _prefs.select_rows(view, ["online"])
        _button(dialog, "edit_source").click()
        tops = _tops("add_configurable_dialog")
        assert len(tops) == 1 and tops[0].query.text() == "dawn", tops
        tops[0].btn_cancel.click()
        assert spin(lambda: _tops("add_configurable_dialog") == [])
        rig.scheduler.advance(bindings.SLOW_MS)
        assert len(writes) == 1 and _prefs.table_rows(view) == rows
        return
    if case == "open_folder":
        import subprocess

        spawned, folders = [], []
        monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: spawned.append(a))
        monkeypatch.setattr(os, "startfile", lambda *a, **k: spawned.append(a), raising=False)
        downloads = str(tmp_path / "fixture" / "downloaded online")
        rig.engine.get_folder_of_source = lambda source: folders.append(source) or downloads
        button = _button(dialog, "open_folder")
        options = rig.engine.options
        wants = (("folder_a", os.path.realpath(fx.locations["folder_a"]), "Open Folder"),
                 ("image", os.path.realpath(fx.locations["image"]), "View Image"),
                 ("favorites", options.favorites_folder, "Open Folder"),
                 ("fetched", options.fetched_folder, "Open Folder"),
                 ("online", downloads, "Open Folder"))
        for key, want, label in wants:
            _prefs.select_rows(view, [key])
            assert button.isEnabled() and button.text().replace("&", "") == label, key
            before = [c for c in rig.platform.calls if c[0] == "open_path"]
            button.click()
            opened = [c for c in rig.platform.calls if c[0] == "open_path"][len(before):]
            assert len(opened) == 1 and _same_path(opened[0][1][0], want), (key, opened)
        assert folders == [[False, "online", "sunsets"]], folders
        assert spawned == [], spawned
        rig.scheduler.advance(bindings.SLOW_MS)
        assert len(writes) == 0
        return
    if case == "use":
        use = _button(dialog, "use_button")
        assert use.isEnabled() is False
        _prefs.select_rows(view, ["folder_b"])
        assert use.isEnabled() is True
        use.click()
        only = {key: key == "folder_b" for key, _enabled_, _kind in _prefs.SOURCE_ROWS}
        assert _prefs.table_rows(view) == _want_rows(fx, **only)
        assert _prefs.selected_rows(view) == [_prefs.ROW["folder_b"]]
        assert use.isEnabled() is False
        _applied(rig, writes, 1)
        assert [s[2] for s in _file_sources() if s[0]] == [fx.locations["folder_b"], "kept"]
        now = _prefs.file_options()
        assert (now.change_enabled, now.change_interval) == (False, 600)
        assert _prefs.calls(rig, "show_notification") == 0
        # upstream `:766-770`: Use on a disabled row of a refresher type
        _prefs.select_rows(view, ["online"])
        use.click()
        box = _dialogs.child(dialog, "change_enabled", QCheckBox)
        text = _dialogs.child(dialog, "change_interval_text", QLineEdit)
        unit = _dialogs.child(dialog, "change_interval_time_unit", QComboBox)
        assert (box.isChecked(), text.text(), unit.currentData()) == (True, "2", 60)
        shown = [c for c in rig.engine.calls if c[0] == "show_notification"]
        assert len(shown) == 1 and shown[0][1][0] == "Online picture of the day", shown
        rig.scheduler.advance(bindings.SLOW_MS)
        assert len(writes) == 2, len(writes)
        now = _prefs.file_options()
        assert (now.change_enabled, now.change_interval) == (True, 120)
        assert [s[1] for s in now.sources if s[0]] == ["online", "gone_type"]
        return
    if case == "remove":
        find = _prefs.finder(dialog)
        _prefs.select_rows(view, ["folder_a", "image"])
        assert _button(dialog, "remove_sources").isEnabled() is True
        find("remove_menu_keep_files").trigger()
        left = [row for row, key in zip(_want_rows(fx), _prefs.ROW)
                if key not in ("folder_a", "image")]
        assert _prefs.table_rows(view) == left
        assert _prefs.calls(rig, "delete_files_of_source") == 0
        _applied(rig, writes, 1)
        gone = {fx.locations["folder_a"], fx.locations["image"]}
        assert [s for s in _file_sources() if s[2] in gone] == []
        assert len(_file_sources()) == 6
        _prefs.select_rows(view, [2])  # `online` after the two rows left
        assert _prefs.table_rows(view)[2][1] == "online"
        find("remove_menu_delete_files").trigger()
        deleted = [c[1] for c in rig.engine.calls if c[0] == "delete_files_of_source"]
        assert deleted == [([False, "online", "sunsets"],)], deleted
        assert _prefs.table_rows(view) == [row for row in left if row[1] != "online"]
        _applied(rig, writes, 2)
        assert [s for s in _file_sources() if s[1] == "online"] == []
        return
    assert case == "refresh"
    from PySide6.QtWidgets import QApplication

    _prefs.select_rows(view, ["folder_a"])
    assert _enabled(dialog)["open_folder"] is True
    dialog.reload()
    view = _prefs.sources_view(dialog)
    assert _prefs.selected_rows(view) == []
    assert _enabled(dialog) == {name: False for name in BUTTONS}
    before = (_dialogs.census()[0], len(_prefs.table_rows(view)))
    for _ in range(20):
        dialog.reload()
    after = (_dialogs.census()[0], len(_prefs.table_rows(_prefs.sources_view(dialog))))
    assert before == after and after[1] == 7, (before, after)
    assert len(QApplication.allWidgets()) == after[0]
    rig.scheduler.advance(5000)
    assert len(writes) == 0


@pytest.mark.parametrize("case", ["items", "internet_off", "images", "folders", "configurable",
                                  "remove_menu"])
def test_am01_add_and_remove_menus(case, make, tmp_path, monkeypatch):
    """AM-01. [items] the entries of `add_button.menu()` by name, in order: the four
    fixed entries, `add_menu_separator` (a separator), then Local, Online, Wallhaven; each
    `text()` is the name and each `toolTip()` the upstream description; the menu is named
    `add_menu`, is a `QObject` descendant of the dialog and shows tooltips; every entry is
    enabled. Control: a new `QAction` gives its text as `toolTip()`. [internet_off] a file with
    `internet_enabled = False`: the entries of Online and Wallhaven are disabled at the
    load and no other; `edit_source` is disabled with the `online` row selected; the box
    checked → every entry enabled. [images] `_blocking.get_open_file_names` replaced: a
    canceled pick adds nothing; a pick of a new image, a text file and a missing file
    adds the one image as an enabled `image` row, selected, with the dialog as parent, the
    title "Add Images" and the six upstream patterns in the filter; one write; a pick of an
    image already listed adds no row. [folders] `_blocking.get_existing_directory`
    replaced, for Folders and the two album entries: the upstream title of the entry, the
    dialog as parent; a canceled pick and a path that is no folder add nothing; a folder
    adds one enabled row of the entry's type; one write holds the three rows.
    [configurable] the entry of Local → one visible `add_configurable_dialog` for that
    source with an empty `query`; `bad` → the source's error shows, the dialog stays, no
    row; `cats` → the dialog closes, one enabled `localsrc` row `cats`, selected, one
    write; the same query through a second dialog adds no row; the entry of Wallhaven opens
    `add_wallhaven_dialog`, and a link of that dialog → one `open_url` on the platform.
    [remove_menu] `remove_sources.menu()` is named `remove_menu`
    and holds `remove_menu_keep_files` and `remove_menu_delete_files`: one folder row
    selected → the singular texts, the second entry disabled; a folder row and the `online`
    row → the plural texts, the second enabled."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QCheckBox, QMenu

    from variety.qt import _blocking
    from variety.qt.preferences import bindings

    rig = make("internet_enabled = False\n" if case == "internet_off" else "")
    fx = rig.fx
    dialog = _loaded(rig)
    view = _prefs.sources_view(dialog)
    find = _prefs.finder(dialog)
    if case != "remove_menu":  # the remove-menu case reads no `add_button` menu
        menu = _button(dialog, "add_button").menu()
        assert isinstance(menu, QMenu) and menu.objectName() == "add_menu", menu
    sources = [("Local", "Images from Local"), ("Online", "Images from Online"),
               ("Wallhaven", "Images from Wallhaven")]

    def entries():
        return [a for a in _button(dialog, "add_button").menu().actions()
                if not a.isSeparator()]

    if case == "items":
        plain = QAction("Plain")
        assert plain.toolTip() == "Plain"
        actions = menu.actions()
        names = [a.objectName() for a in actions]
        assert names == (["add_menu_" + name for name, _tip in FIXED] + ["add_menu_separator"]
                         + ["add_menu_" + name for name, _tip in sources]), names
        assert [a.isSeparator() for a in actions] == [False] * 4 + [True] + [False] * 3
        assert [(a.text().replace("&", ""), a.toolTip()) for a in entries()] == (
            list(FIXED) + sources)
        assert menu in dialog.findChildren(QMenu) and menu.toolTipsVisible() is True
        assert all(a.isEnabled() for a in entries())
        return
    if case == "internet_off":
        box = _dialogs.child(dialog, "internet_enabled", QCheckBox)
        assert box.isChecked() is False
        assert sorted(a.objectName() for a in entries() if not a.isEnabled()) == [
            "add_menu_Online", "add_menu_Wallhaven"]
        _prefs.select_rows(view, ["online"])
        assert _button(dialog, "edit_source").isEnabled() is False
        box.setChecked(True)
        assert all(a.isEnabled() for a in entries()), [a.objectName() for a in entries()]
        assert _button(dialog, "edit_source").isEnabled() is True
        return
    writes = _prefs.count_writes(monkeypatch)
    extra = tmp_path / "fixture"
    if case == "images":
        new = extra / "two.PNG"
        new.write_bytes(b"\x89PNG\r\n\x1a\n")
        (extra / "notes.txt").write_text("no image", encoding="utf-8")
        asked = []
        answers = [[], [str(new), str(extra / "notes.txt"), str(extra / "missing.jpg")],
                   [fx.locations["image"]]]

        def get_open_file_names(parent, title, folder, name_filter=""):
            asked.append((parent, title, name_filter))
            return answers[len(asked) - 1]

        monkeypatch.setattr(_blocking, "get_open_file_names", get_open_file_names)
        find("add_menu_Images").trigger()
        rig.scheduler.advance(bindings.SLOW_MS)
        assert (len(asked), len(writes)) == (1, 0)
        assert _prefs.table_rows(view) == _want_rows(fx)
        find("add_menu_Images").trigger()
        added = (True, "image", os.path.normpath(str(new)))
        assert _prefs.table_rows(view) == _want_rows(fx) + [added]
        assert _prefs.selected_rows(view) == [7]
        parent, title, name_filter = asked[1]
        assert parent is dialog and title == "Add Images", (parent, title)
        missing = [e for e in ("jpg", "jpeg", "png", "bmp", "tiff", "svg")
                   if "*." + e not in name_filter.lower()]
        assert missing == [], name_filter
        _applied(rig, writes, 1)
        assert list(added) in _file_sources()
        find("add_menu_Images").trigger()
        assert len(asked) == 3 and _prefs.table_rows(view) == _want_rows(fx) + [added]
        assert _prefs.selected_rows(view) == [_prefs.ROW["image"]]
        return
    if case == "folders":
        asked, added = [], []
        for i, (name, kind, title) in enumerate(FOLDER_ENTRIES):
            folder = extra / ("picked %d" % i)
            folder.mkdir()
            answers = ["", str(extra / "notes missing"), str(folder)]

            def get_existing_directory(parent, title, start, answers=answers):
                asked.append((parent, title))
                return answers.pop(0)

            monkeypatch.setattr(_blocking, "get_existing_directory", get_existing_directory)
            for _ in range(2):
                find("add_menu_" + name).trigger()
                assert _prefs.table_rows(view) == _want_rows(fx) + added, name
            find("add_menu_" + name).trigger()
            added.append((True, kind, os.path.normpath(str(folder))))
            assert _prefs.table_rows(view) == _want_rows(fx) + added, name
            assert _prefs.selected_rows(view) == [6 + len(added)]
            assert asked[-3:] == [(dialog, title)] * 3, asked[-3:]
        _applied(rig, writes, 1)
        assert [tuple(s) for s in _file_sources()][7:10] == added
        return
    if case == "configurable":
        dialog.show()
        spin(timeout=0.05)
        local = fx.sources["localsrc"]
        find("add_menu_Local").trigger()
        tops = _tops("add_configurable_dialog")
        assert len(tops) == 1, tops
        child = tops[0]
        assert child.parentWidget() is dialog and child.source is local
        assert (child.windowTitle(), child.query.text()) == ("Variety - add Local source", "")
        child.query.setText("bad")
        child.btn_ok.click()
        assert _pump(rig, lambda: "No images" in child.error.text())
        assert child.isVisible() and _prefs.table_rows(view) == _want_rows(fx)
        child.query.setText("cats")
        child.btn_ok.click()
        assert _pump(rig, lambda: _closed(child))
        added = (True, "localsrc", "cats")
        assert _prefs.table_rows(view) == _want_rows(fx) + [added]
        assert _prefs.selected_rows(view) == [7]
        _applied(rig, writes, 1)
        assert list(added) in _file_sources()
        find("add_menu_Local").trigger()
        tops = _tops("add_configurable_dialog")
        assert len(tops) == 1 and tops[0].query.text() == "", tops
        tops[0].query.setText("cats")
        tops[0].btn_ok.click()
        assert _pump(rig, lambda: _tops("add_configurable_dialog") == [])
        assert _prefs.table_rows(view) == _want_rows(fx) + [added]
        find("add_menu_Wallhaven").trigger()
        tops = _tops("add_wallhaven_dialog")
        assert len(tops) == 1 and tops[0].source is fx.sources["wallhaven"], tops
        assert tops[0].parentWidget() is dialog
        # a link of the child dialog goes out through the opener
        tops[0].link_activated.emit("https://wallhaven.cc/settings/account")
        opened = [c[1] for c in rig.platform.calls if c[0] == "open_url"]
        assert opened == [("https://wallhaven.cc/settings/account",)], opened
        tops[0].btn_cancel.click()
        assert spin(lambda: _tops("add_wallhaven_dialog") == [])
        return
    assert case == "remove_menu"

    def removes():
        menu = _button(dialog, "remove_sources").menu()
        assert isinstance(menu, QMenu) and menu.objectName() == "remove_menu", menu
        assert menu in dialog.findChildren(QMenu)
        return [(a.objectName(), a.text().replace("&", ""), a.isEnabled())
                for a in menu.actions()]

    _prefs.select_rows(view, ["folder_a"])
    assert removes() == [
        ("remove_menu_keep_files", "Remove the source, keep the files", True),
        ("remove_menu_delete_files", "Remove the source and delete the downloaded files",
         False)], removes()
    _prefs.select_rows(view, ["folder_a", "online"])
    assert removes() == [
        ("remove_menu_keep_files", "Remove the sources, keep the files", True),
        ("remove_menu_delete_files", "Remove the sources and delete the downloaded files",
         True)], removes()
    rig.scheduler.advance(bindings.SLOW_MS)
    assert len(writes) == 0


def test_gen01_internet_menu(make):
    """GEN-01 [internet] (upstream
    `variety/PreferencesVarietyDialog.py:1189-1192`). On the sources of
    `_prefs.source_fixture` (Online and Wallhaven need the internet, Local does not):
    `internet_enabled` unchecked → the entries of Online and Wallhaven in the add menu are
    disabled, every other entry stays enabled, and the apply writes False 100 ms later;
    checked again → every entry enabled."""
    from PySide6.QtWidgets import QCheckBox

    from variety.qt.preferences import bindings

    rig = make()
    dialog = _loaded(rig)
    box = _dialogs.child(dialog, "internet_enabled", QCheckBox)

    def entries():
        return {a.objectName(): a.isEnabled()
                for a in _button(dialog, "add_button").menu().actions() if not a.isSeparator()}

    assert box.isChecked() is True
    assert {"add_menu_Online", "add_menu_Local", "add_menu_Wallhaven",
            "add_menu_Images"} <= set(entries())
    assert all(entries().values()), entries()
    box.setChecked(False)
    assert sorted(name for name, enabled in entries().items() if not enabled) == [
        "add_menu_Online", "add_menu_Wallhaven"]
    rig.scheduler.advance(bindings.FAST_MS)
    assert _prefs.file_options().internet_enabled is False
    box.setChecked(True)
    assert all(entries().values()), entries()
