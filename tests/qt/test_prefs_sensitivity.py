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

"""PFS-01: sensitivity of the done Preferences tabs (GM-05: the
`sensitivity` entries of `tests/qt/glade_manifest.json`, each with its case list). The
interface is in `tests/qt/_prefs.py`: `bindings.SENSITIVITY` holds `(dependent id,
controller ids, predicate)`, and `Binder.evaluate()` is the one function that sets a
dependent's enabled state, after every load and every change of a controller.
"""

import ast

import pytest

from tests.qt import _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

ENTRY = {"id": "dep", "kind": "widget", "controllers": {"ctl": [True, False]},
         "cases": [{"when": {"ctl": True}, "enabled": True},
                   {"when": {"ctl": False}, "enabled": False}]}
PREFERENCES = _prefs.CLONE / "variety" / "qt" / "preferences"


def enable_calls(root):
    """`(file, line, name)` per call of `setEnabled` or `setDisabled` in a `*.py` file under
    `root` other than `bindings.py` (`Binder.evaluate()` is the one function that sets the
    enabled state of a Preferences control)."""
    found = []
    for path in sorted(root.rglob("*.py")):
        if path.name == "bindings.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found += [(path.relative_to(root).as_posix(), node.lineno, node.func.attr)
                  for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr in ("setEnabled", "setDisabled")]
    return sorted(found)


@pytest.mark.parametrize("case", ["done_tabs", "known_bad"])
def test_pfs01_sensitivity(case, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFS-01. [done_tabs] the manifest holds 23 `sensitivity` entries and each
    dependent id has a tab. The dependents of `SENSITIVITY` on the done tabs equal the
    dependents of the manifest entries on the done tabs (Wallpaper: 0 entries, so 0 rows),
    and no row names a dependent of another tab; a row whose dependent sits on a tab of
    `_prefs.OPEN_TABS`, or is an id of a table row with the source `added`
    (`text_size_percent`), is left out of the comparison; so is a row with no controller,
    whose predicate gives False for `{}` ([known_bad]: such a row disables the objects of
    its part's `dependents()` at each `evaluate()` and no other).
    With entries on a done tab, each case of
    each entry, driven on the built dialog, gives the dependent's `isEnabled()`; the
    dialog holds the rows of `_prefs.source_fixture` and a state of the sources table
    is set by `_prefs.sources_driver`.
    [known_bad] a fixture dialog with a check box `ctl` and a line edit `dep`, a fixture
    entry and a fixture row: both cases hold through `Binder.connect()` and `evaluate()`;
    with the row dropped the case `ctl` False names `dep`; a case whose controller state is
    no bool is named as having no driver. AST read: a planted
    `setEnabled` and a planted `setDisabled` in a fixture page module are named; under
    `variety/qt/preferences/` the two are called in `bindings.py` alone."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    if case == "known_bad":
        from PySide6.QtWidgets import QCheckBox, QDialog, QLineEdit

        planted = tmp_path / "planted"
        planted.mkdir()
        (planted / "bindings.py").write_text("w.setEnabled(True)\n", encoding="utf-8")
        (planted / "general.py").write_text(
            "def build(dialog, page):\n    dialog.slider.setEnabled(False)\n"
            "    dialog.box.setDisabled(True)\n", encoding="utf-8")
        assert enable_calls(planted) == [("general.py", 2, "setEnabled"),
                                         ("general.py", 3, "setDisabled")]
        assert enable_calls(PREFERENCES) == []

        rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), dialog=False)
        try:
            top = QDialog()
            widgets = {"ctl": QCheckBox("Enable", top), "dep": QLineEdit(top)}
            rows = [("dep", ("ctl",), lambda values: values["ctl"])]
            binder = bindings.Binder(rig.shell, widgets.__getitem__, table=[], sensitivity=rows)
            binder.connect()
            binder.load()
            assert widgets["dep"].isEnabled() is False  # `evaluate()` after the load
            assert _prefs.sens_failures([ENTRY], widgets.__getitem__) == []
            for name in ("ctl", "dep"):
                widgets[name].deleteLater()
            widgets = {"ctl": QCheckBox("Enable", top), "dep": QLineEdit(top)}
            loose = bindings.Binder(rig.shell, widgets.__getitem__, table=[], sensitivity=[])
            loose.connect()
            loose.load()
            assert _prefs.sens_failures([ENTRY], widgets.__getitem__) == [
                "dep: enabled True with {'ctl': False}"]
            other = dict(ENTRY, cases=[{"when": {"ctl": "no_selection"}, "enabled": False}])
            assert _prefs.sens_failures([other], widgets.__getitem__) == [
                "dep: no driver for ctl='no_selection'"]

            # a row with no controller and a part with `dependents()`
            class Part:
                def __init__(self):
                    self.boxes = [QCheckBox("a", top), QCheckBox("b", top)]

                def dependents(self):
                    return self.boxes[1:]

            part = Part()
            fixed = bindings.Binder(rig.shell, {"grid": part}.__getitem__, table=[],
                                    sensitivity=[("grid", (), lambda values: False)])
            fixed.connect()
            assert [box.isEnabled() for box in part.boxes] == [True, True]
            fixed.load()
            assert [box.isEnabled() for box in part.boxes] == [True, False]
            part.boxes[1].setEnabled(True)
            fixed.evaluate()
            assert [box.isEnabled() for box in part.boxes] == [True, False]
            for binder_ in (binder, loose, fixed):
                binder_.close()
            top.deleteLater()
        finally:
            rig.close()
        return
    import json

    manifest = json.loads(_prefs.MANIFEST.read_text(encoding="utf-8"))
    assert len(manifest["sensitivity"]) == 23, len(manifest["sensitivity"])
    wanted = _prefs.sens_entries(bindings.DONE_TABS)
    everywhere = {s["id"] for s in manifest["sensitivity"]}
    # a row whose dependent sits on an open tab, or is an id of a table row with the source
    # `added`, is no row of a done tab
    added = {name for row in bindings.TABLE if row.source == "added" for name in row.ids}
    open_ids = {s["id"] for s in _prefs.sens_entries(_prefs.OPEN_TABS)}
    # a row with no controller is no manifest entry (the Fortune box of
    # the quote source grid, off while its tool is missing); its predicate gives False
    constant = [row for row in bindings.SENSITIVITY if not row[1]]
    assert [row[2]({}) for row in constant] == [False] * len(constant), constant
    held = {row[0] for row in bindings.SENSITIVITY if row[1]} - added - open_ids
    assert held =={s["id"] for s in wanted}, (sorted(held), sorted(s["id"] for s in wanted))
    assert held <= everywhere
    if "effects_box" in bindings.DONE_TABS:
        assert [s["id"] for s in _prefs.sens_entries(("effects_box",))] == []
    if not wanted:
        return
    # the entries of the sources table need the fixture rows and a driver
    fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture")
    rig = _prefs.rig(tmp_path / "profile", conf=fx.conf, scheduler=ManualScheduler(),
                     slideshow=True)
    try:
        rig.scheduler.advance(bindings.LOADING_MS)
        find = _prefs.finder(rig.prefs)
        # the four Customize entries hang on the chooser part
        # `folder_chooser_copyto`; `test_pfs01_customize` drives each of their cases
        apart = _prefs.sens_entries(("customize_box",))
        driven = [s for s in wanted if s not in apart]
        assert _prefs.sens_failures(driven, find, _prefs.sources_driver(rig.prefs)) == []
    finally:
        rig.close()


# ---- PFS-01, General (GM-05) -------------------------------------------------------------------
# The two entries a check box drives. The eight entries the `sources` selection and the add
# menu drive follow below.


@pytest.mark.parametrize("line", [1167, 1168])
def test_pfs01_general(line, tmp_path, watchdog):  # noqa: F811
    """PFS-01 General (upstream `variety/PreferencesVarietyDialog.py:1166-1168`). The
    manifest entry of that upstream line (`change_interval_text` at `:1167`,
    `change_interval_time_unit` at `:1168`, controller `change_enabled`) has a row in
    `SENSITIVITY`, and each of its cases, driven on the built dialog, gives the
    dependent's `isEnabled()`. A file with `change_enabled` False shows the dependent
    disabled at the load."""
    import json

    from PySide6.QtWidgets import QWidget

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    manifest = json.loads(_prefs.MANIFEST.read_text(encoding="utf-8"))
    entries = [s for s in manifest["sensitivity"] if s["line"] == line]
    assert len(entries) == 1 and list(entries[0]["controllers"]) == ["change_enabled"]
    entry = entries[0]
    assert entry["id"] == {1167: "change_interval_text", 1168: "change_interval_time_unit"}[line]
    rows = [row for row in bindings.SENSITIVITY if row[0] == entry["id"]]
    assert [tuple(row[1]) for row in rows] == [("change_enabled",)], rows
    rig = _prefs.rig(tmp_path / "profile", conf="change_enabled = False\n",
                     scheduler=ManualScheduler())
    try:
        def find(name):
            found = rig.prefs.findChildren(QWidget, name)
            assert len(found) == 1, (name, len(found))
            return found[0]

        assert find("change_enabled").isChecked() is False
        assert find(entry["id"]).isEnabled() is False
        rig.scheduler.advance(bindings.LOADING_MS)
        assert _prefs.sens_failures([entry], find) == []
    finally:
        rig.close()


# ---- PFS-01, General, the entries of the sources table and its menus --------------------------

SOURCE_LINES = {466: "add_menu_<name>", 504: "remove_menu_delete_files", 797: "use_button",
                805: "edit_source", 807: "open_folder", 816: "edit_source",
                829: "remove_sources", 832: "remove_sources"}


@pytest.mark.parametrize("line", sorted(SOURCE_LINES))
def test_pfs01_general_sources(line, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFS-01 General (upstream `variety/PreferencesVarietyDialog.py:464-466`,
    `:504`, `:792-832`). The manifest entry of that upstream line has one row in
    `SENSITIVITY` whose controllers are the entry's, the dependent itself left out
    (`sources` for a selection state, `internet_enabled`). On the dialog built from
    `_prefs.source_fixture`, each case of the entry gives the dependent's `isEnabled()`: a
    selection state selects the rows `_prefs.SELECTIONS` names, an add-menu state reads the
    entry of `_prefs.MENU_ITEMS`, and every state of the entry that is no bool was driven.
    At the load, with no selection, the four buttons of the table are disabled."""
    import json

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    manifest = json.loads(_prefs.MANIFEST.read_text(encoding="utf-8"))
    entries = [s for s in manifest["sensitivity"] if s["line"] == line]
    assert len(entries) == 1 and entries[0]["id"] == SOURCE_LINES[line], entries
    entry = entries[0]
    states = {(controller, state) for case in entry["cases"]
              for controller, state in case["when"].items() if not isinstance(state, bool)}
    assert states and all(state in _prefs.SELECTIONS or state in _prefs.MENU_ITEMS
                          for _controller, state in states), states
    rows = [row for row in bindings.SENSITIVITY if row[0] == entry["id"]]
    assert [sorted(row[1]) for row in rows] == [
        sorted(set(entry["controllers"]) - {entry["id"]})], rows
    fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture")
    rig = _prefs.rig(tmp_path / "profile", conf=fx.conf, scheduler=ManualScheduler())
    try:
        find = _prefs.finder(rig.prefs)
        assert {name: find(name).isEnabled() for name in (
            "use_button", "edit_source", "open_folder", "remove_sources")} == {
                "use_button": False, "edit_source": False, "open_folder": False,
                "remove_sources": False}
        rig.scheduler.advance(bindings.LOADING_MS)
        driven = []
        drive = _prefs.sources_driver(rig.prefs, driven)
        assert _prefs.sens_failures([entry], find, drive) == []
        assert set(driven) == states, (sorted(driven), sorted(states))
    finally:
        rig.close()


# ---- PFS-01, Quotes (GM-05) --------------------------------------------------------------------

QUOTES_LINES = {1171: "quotes_change_interval_text", 1174: "quotes_change_interval_time_unit"}


@pytest.mark.parametrize("line", sorted(QUOTES_LINES))
def test_pfs01_quotes(line, tmp_path, watchdog):  # noqa: F811
    """PFS-01 Quotes (upstream `variety/PreferencesVarietyDialog.py:1170-1176`). The
    manifest entry of that upstream line (`quotes_change_interval_text` at `:1171`,
    `quotes_change_interval_time_unit` at `:1174`, controller `quotes_change_enabled`) has
    one row in `SENSITIVITY`, and each of its cases, driven on the built dialog, gives the
    dependent's `isEnabled()`. A new profile (`quotes_change_enabled` False) shows the
    dependent disabled at the load; a file with True shows it enabled."""
    import json

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    manifest = json.loads(_prefs.MANIFEST.read_text(encoding="utf-8"))
    entries = [s for s in manifest["sensitivity"] if s["line"] == line]
    assert len(entries) == 1 and list(entries[0]["controllers"]) == ["quotes_change_enabled"]
    entry = entries[0]
    assert entry["id"] == QUOTES_LINES[line]
    assert entry in _prefs.sens_entries(("quotes_box",))
    rows = [row for row in bindings.SENSITIVITY if row[0] == entry["id"]]
    assert [tuple(row[1]) for row in rows] == [("quotes_change_enabled",)], rows
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    try:
        find = _prefs.finder(rig.prefs)
        assert find("quotes_change_enabled").isChecked() is False
        assert find(entry["id"]).isEnabled() is False
        rig.conf.write_text("quotes_change_enabled = True\n", encoding="utf-8")
        rig.prefs.reload()
        assert find("quotes_change_enabled").isChecked() is True
        assert find(entry["id"]).isEnabled() is True
        rig.scheduler.advance(bindings.LOADING_MS)
        assert _prefs.sens_failures([entry], find) == []
    finally:
        rig.close()


# ---- PFS-01, Downloading and Slideshow (GM-05) -------------------------------------------------


def test_pfs01_downloading(tmp_path, watchdog):  # noqa: F811
    """PFS-01 Downloading (upstream `variety/PreferencesVarietyDialog.py:1221-1224`).
    `fetch_box` and `slideshow_box` are in `DONE_TABS`. The one manifest entry of
    `fetch_box` is the entry of upstream line 1222 (`clipboard_use_whitelist`, controller
    `clipboard_enabled`); it has one row in `SENSITIVITY`, and each of its cases, driven on
    the built dialog, gives the dependent's `isEnabled()`. A new profile
    (`clipboard_enabled` False) shows the dependent disabled at the load and
    `clipboard_hosts` enabled; a file with True shows both enabled. Slideshow: the manifest
    holds 0 entries on `slideshow_box`, and no `SENSITIVITY` row names a dependent or a
    controller that is an id of a `TABLE` row of that tab."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    assert {"fetch_box", "slideshow_box"} <= set(bindings.DONE_TABS), bindings.DONE_TABS
    entries = _prefs.sens_entries(("fetch_box",))
    assert [(s["line"], s["id"], list(s["controllers"])) for s in entries] == [
        (1222, "clipboard_use_whitelist", ["clipboard_enabled"])], entries
    entry = entries[0]
    rows = [row for row in bindings.SENSITIVITY if row[0] == entry["id"]]
    assert [tuple(row[1]) for row in rows] == [("clipboard_enabled",)], rows
    assert _prefs.sens_entries(("slideshow_box",)) == []
    slideshow_ids = {name for row in bindings.TABLE if row.tab == "slideshow_box"
                     for name in row.ids}
    assert len(slideshow_ids) == 12, sorted(slideshow_ids)
    assert [row[0] for row in bindings.SENSITIVITY
            if ({row[0]} | set(row[1])) & slideshow_ids] == []
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        find = _prefs.finder(rig.prefs)
        assert find("clipboard_enabled").isChecked() is False
        assert (find(entry["id"]).isEnabled(), find("clipboard_hosts").isEnabled()) == (
            False, True)
        rig.conf.write_text("clipboard_enabled = True\n", encoding="utf-8")
        rig.prefs.reload()
        assert (find(entry["id"]).isEnabled(), find("clipboard_hosts").isEnabled()) == (
            True, True)
        rig.scheduler.advance(bindings.LOADING_MS)
        assert _prefs.sens_failures([entry], find) == []
        assert find("clipboard_hosts").isEnabled() is True
    finally:
        rig.close()


# ---- PFS-01, Filtering (GM-05) -------------------------------------------------------------------

# upstream line -> (dependent, controller); `variety/PreferencesVarietyDialog.py:1178-1192`
FILTERING_LINES = {1179: ("desired_color", "desired_color_enabled"),
                   1182: ("min_size", "min_size_enabled"),
                   1183: ("min_size_label", "min_size_enabled"),
                   1186: ("min_rating", "min_rating_enabled"),
                   1189: ("name_regex", "name_regex_enabled"),
                   1192: ("lightness", "lightness_enabled")}


@pytest.mark.parametrize("line", sorted(FILTERING_LINES))
def test_pfs01_filtering(line, tmp_path, watchdog):  # noqa: F811
    """PFS-01 Filtering (upstream `variety/PreferencesVarietyDialog.py:1178-1192`).
    `filtering_box` is in `DONE_TABS` and its manifest entries are the six lines of
    `FILTERING_LINES`. The entry of that upstream line has one row in `SENSITIVITY` with
    its one controller, and each of its cases, driven on the built dialog, gives the
    dependent's `isEnabled()`. A new profile (the controller False) shows the dependent
    disabled at the load; a file with True shows it enabled."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    assert "filtering_box" in bindings.DONE_TABS, bindings.DONE_TABS
    on_page = _prefs.sens_entries(("filtering_box",))
    assert {s["line"]: (s["id"], tuple(s["controllers"])) for s in on_page} == {
        n: (dependent, (controller,)) for n, (dependent, controller) in FILTERING_LINES.items()}
    entry = [s for s in on_page if s["line"] == line][0]
    dependent, controller = FILTERING_LINES[line]
    rows = [row for row in bindings.SENSITIVITY if row[0] == dependent]
    assert [tuple(row[1]) for row in rows] == [(controller,)], rows
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    try:
        find = _prefs.finder(rig.prefs)
        assert (find(controller).isChecked(), find(dependent).isEnabled()) == (False, False)
        rig.conf.write_text("%s = True\n" % controller, encoding="utf-8")
        rig.prefs.reload()
        assert (find(controller).isChecked(), find(dependent).isEnabled()) == (True, True)
        rig.scheduler.advance(bindings.LOADING_MS)
        assert _prefs.sens_failures([entry], find) == []
    finally:
        rig.close()


# ---- PFS-01, Customize (GM-05) -------------------------------------------------------------------

# upstream line -> dependent; `variety/PreferencesVarietyDialog.py:1246-1255`
CUSTOMIZE_LINES = {1247: "folder_chooser_copyto", 1248: "copyto_use_default",
                   1252: "copyto_faq_link", 1255: "copyto_use_default"}
# manifest id -> the widget that carries its enabled state
CUSTOMIZE_WIDGETS = {"folder_chooser_copyto": "copyto_folder_chooser"}
COPYTO_FOLDERS = ("no_folder", "the_default_folder", "another_folder")


@pytest.mark.parametrize("line", sorted(CUSTOMIZE_LINES))
def test_pfs01_customize(line, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFS-01 Customize (upstream `variety/PreferencesVarietyDialog.py:1246-1255`),
    with `customize.copyto_state` replaced. `customize_box` is in `DONE_TABS` and its
    manifest entries are the four lines of `CUSTOMIZE_LINES` on three dependents. The entry
    of that upstream line has one row in `SENSITIVITY` whose controllers are the entry's
    (`copyto_enabled`; for `copyto_use_default` also the chooser part
    `folder_chooser_copyto`, read through `state()`). Each case of the entry, driven on
    the built dialog, gives the dependent's `isEnabled()`: a folder state of
    `COPYTO_FOLDERS` sets the chooser's folder (None, the engine's default folder, another
    folder) and calls its `on_change`; every such state of the entry was driven. The
    enabled state of the entry `folder_chooser_copyto` is read on the button
    `copyto_folder_chooser`. A new profile (`copyto_enabled` False) shows the three
    dependents disabled at the load."""
    import os

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    assert "customize_box" in bindings.DONE_TABS, bindings.DONE_TABS
    on_page = _prefs.sens_entries(("customize_box",))
    assert {s["line"]: s["id"] for s in on_page} == CUSTOMIZE_LINES, on_page
    entry = [s for s in on_page if s["line"] == line][0]
    rows = [row for row in bindings.SENSITIVITY if row[0] == entry["id"]]
    assert [sorted(row[1]) for row in rows] == [sorted(entry["controllers"])], rows
    states = {(controller, state) for case in entry["cases"]
              for controller, state in case["when"].items() if not isinstance(state, bool)}
    assert all(c == "folder_chooser_copyto" and s in COPYTO_FOLDERS for c, s in states), states
    _prefs.copyto_fixture(monkeypatch)
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    try:
        other = tmp_path / "copy here"
        for folder in (rig.copyto_default, other):
            os.makedirs(folder, exist_ok=True)
        named = _prefs.finder(rig.prefs)
        chooser = rig.prefs.find("folder_chooser_copyto")

        def find(name):
            return named(CUSTOMIZE_WIDGETS.get(name, name))

        assert {name: find(name).isEnabled() for name in set(CUSTOMIZE_LINES.values())} == (
            dict.fromkeys(CUSTOMIZE_LINES.values(), False))
        rig.scheduler.advance(bindings.LOADING_MS)
        driven = []

        def drive(entry_, controller, state):
            driven.append((controller, state))
            if state == "no_folder":
                chooser.folder = None
            else:
                chooser.set_folder(rig.copyto_default if state == "the_default_folder"
                                   else str(other))
            chooser.on_change()

        assert _prefs.sens_failures([entry], find, drive) == []
        assert set(driven) == states, (sorted(driven), sorted(states))
    finally:
        rig.close()


# ---- PFV-01: visibility (`tests/qt/glade_manifest.json:403`) -------------------------------------


def _pfv01_rig(tmp_path, monkeypatch):
    import os

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    held = _prefs.copyto_fixture(monkeypatch)
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    os.makedirs(rig.copyto_default, exist_ok=True)
    rig.prefs.select_page("customize_box")
    rig.scheduler.advance(bindings.LOADING_MS)
    return rig, held


@pytest.mark.parametrize("dependent", sorted(_prefs.VISIBILITY_LINES))
def test_pfv01_visibility(dependent, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFV-01 (upstream `variety/PreferencesVarietyDialog.py:1238-1271`), one case
    per dependent of the ten Customize `visibility` entries, on the built, unshown dialog
    with the Customize page current and `customize.copyto_state` replaced. The manifest
    lines of the dependent are those of `_prefs.VISIBILITY_LINES`, and `VISIBILITY` holds
    a row for it. `_prefs.shown` reads `isVisibleTo` of the page, equal to
    `isVisibleTo(dialog)` on the current page. [icon_chooser] visible at index 7 of `icon`
    alone, over the nine indexes. [edit_favorites_operations] visible at the load (the
    default list is index 3) and at index 3 alone. The five copy-to dependents: with
    `copyto_enabled` off the state of `_prefs.copyto_visible(False, ...)` (the link
    visible, the note and the box hidden); with it on, for each of the five results of
    `_prefs.COPYTO_STATES`, the state of `copyto_visible(True, result)`; a new result
    followed by the chooser's `on_change` changes it with the box still checked;
    `copyto_state` was asked with the chooser's folder."""
    from PySide6.QtWidgets import QCheckBox, QComboBox

    from tests.qt import _dialogs
    from variety.qt.preferences import bindings

    assert "customize_box" in bindings.DONE_TABS, bindings.DONE_TABS
    lines = tuple(n for n, name in _prefs.manifest_visibility() if name == dependent)
    assert lines == _prefs.VISIBILITY_LINES[dependent], lines
    assert [row[0] for row in bindings.VISIBILITY if row[0] == dependent], bindings.VISIBILITY
    rig, held = _pfv01_rig(tmp_path, monkeypatch)
    try:
        dialog = rig.prefs
        if dependent in ("icon_chooser", "edit_favorites_operations"):
            combo_name, at, count, first = {
                "icon_chooser": ("icon", 7, 9, False),
                "edit_favorites_operations": ("favorites_operations", 3, 4, True)}[dependent]
            combo = _dialogs.child(dialog, combo_name, QComboBox)
            assert combo.count() == count
            assert _prefs.shown(dialog, dependent) is first
            got = {}
            for index in list(range(count)) + [0, at]:
                combo.setCurrentIndex(index)
                got[index] = _prefs.shown(dialog, dependent)
            assert got == {index: index == at for index in range(count)}, got
            return
        box = _dialogs.child(dialog, "copyto_enabled", QCheckBox)
        chooser = dialog.find("folder_chooser_copyto")
        assert box.isChecked() is False
        assert _prefs.shown(dialog, dependent) is _prefs.copyto_visible(
            False, _prefs.COPYTO_OK)[dependent]
        got, want = {}, {}
        for state in _prefs.COPYTO_STATES:
            box.setChecked(False)
            held["state"] = state
            # the chooser reads the state at `set_folder`
            chooser.set_folder(chooser.get_folder())
            box.setChecked(True)
            got[state] = _prefs.shown(dialog, dependent)
            want[state] = _prefs.copyto_visible(True, state)[dependent]
        assert got == want, got
        assert held["asked"] and all(
            _prefs.same_folder(folder, chooser.get_folder()) for folder in held["asked"])
        for state in (_prefs.COPYTO_OK, (False, False, True)):
            held["state"] = state
            chooser.set_folder(chooser.get_folder())
            chooser.on_change()
            assert _prefs.shown(dialog, dependent) is _prefs.copyto_visible(
                True, state)[dependent], state
        box.setChecked(False)
        assert _prefs.shown(dialog, dependent) is _prefs.copyto_visible(
            False, state)[dependent]
    finally:
        rig.close()


@pytest.mark.parametrize("case", ["complete", "known_bad"])
def test_pfv01_visibility_complete(case, tmp_path, watchdog):  # noqa: F811
    """PFV-01. [complete] the manifest holds 13 `visibility` lines; ten are the
    lines of `_prefs.VISIBILITY_LINES`, each with a `VISIBILITY` row on its dependent; the
    three others are covered by the nodes of `_prefs.VISIBILITY_NODES` (`:121` PSP-01
    [status], `:313` PFW-01 [filters], `:328` QT-01 [sources]), each found in its file with
    its case; `_prefs.vis_gaps` gives no line; every `VISIBILITY` dependent is a manifest
    `visibility` id or `change_lock_screen_box` (the port's own row, LS-01). [known_bad]
    `vis_gaps` on a fixture: three lines, two rows and one node → no gap; one row dropped →
    its line; the node dropped → its line. Then a fixture dialog with a check box `ctl`
    and a label `dep` under a `Binder` with one `visibility` row: the label follows the
    box; with the row dropped the label stays visible with the box unchecked, which the
    case list names."""
    from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QVBoxLayout

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    if case == "complete":
        lines = _prefs.manifest_visibility()
        assert len(lines) == 13, lines
        mine = sorted((n, name) for name, numbers in _prefs.VISIBILITY_LINES.items()
                      for n in numbers)
        assert len(mine) == 10 and set(mine) <= set(lines), sorted(set(mine) - set(lines))
        assert sorted(n for n, _name in set(lines) - set(mine)) == sorted(
            _prefs.VISIBILITY_NODES)
        for file_name, function, name in _prefs.VISIBILITY_NODES.values():
            text = (_prefs.CLONE / "tests" / "qt" / file_name).read_text(encoding="utf-8")
            assert "def %s(" % function in text and '"%s"' % name in text, (function, name)
        assert _prefs.vis_gaps(lines, bindings.VISIBILITY, _prefs.VISIBILITY_NODES) == []
        ids = {name for _n, name in lines} | {"change_lock_screen_box"}
        assert sorted({row[0] for row in bindings.VISIBILITY} - ids) == []
        assert "customize_box" in bindings.DONE_TABS, bindings.DONE_TABS
        return
    fixture = [(1, "a"), (2, "b"), (3, "c")]
    rows = [("a", (), None), ("b", (), None)]
    assert _prefs.vis_gaps(fixture, rows, {3: ("f.py", "test_c", "c")}) == []
    assert _prefs.vis_gaps(fixture, rows[:1], {3: ("f.py", "test_c", "c")}) == [(2, "b")]
    assert _prefs.vis_gaps(fixture, rows, {}) == [(3, "c")]
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), dialog=False)
    tops = []
    try:
        def failures(visibility):
            top = QDialog()
            tops.append(top)
            layout = QVBoxLayout(top)
            widgets = {"ctl": QCheckBox("Controller", top), "dep": QLabel("dep", top)}
            for widget in widgets.values():
                layout.addWidget(widget)
            binder = bindings.Binder(rig.shell, widgets.__getitem__, table=[], sensitivity=[],
                                     visibility=visibility)
            binder.connect()
            binder.load()
            out = []
            for checked in (True, False):
                widgets["ctl"].setChecked(checked)
                if widgets["dep"].isVisibleTo(top) is not checked:
                    out.append("dep: visible %r with ctl %r" % (not checked, checked))
            binder.close()
            return out

        row = ("dep", ("ctl",), lambda v: v["ctl"])
        assert failures([row]) == []
        assert failures([]) == ["dep: visible True with ctl False"]
    finally:
        for top in tops:
            top.close()
            top.deleteLater()
        rig.close()
