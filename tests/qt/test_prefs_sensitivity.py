"""PFS-01: sensitivity of the done Preferences tabs (TP-7.2a, `[7.2a1]`; TP-7.1c GM-05: the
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
    `root` other than `bindings.py` (review S14 FIX-81: `Binder.evaluate()` is the one
    function that sets the enabled state of a Preferences control)."""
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
    """PFS-01 (RED-B). [done_tabs] the manifest holds 23 `sensitivity` entries and each
    dependent id has a tab. The dependents of `SENSITIVITY` on the done tabs equal the
    dependents of the manifest entries on the done tabs (Wallpaper: 0 entries, so 0 rows),
    and no row names a dependent of another tab; a row whose dependent sits on a tab of
    `_prefs.OPEN_TABS`, or is an id of a table row with the source `added`
    (`text_size_percent`), is left out of the comparison (review S14 FIX-77, FIX-81); so
    is a row with no controller, whose predicate gives False for `{}` (review S16 FIX-106;
    [known_bad]: such a row disables the objects of its part's `dependents()` at each
    `evaluate()` and no other).
    With entries on a done tab, each case of
    each entry, driven on the built dialog, gives the dependent's `isEnabled()`; from 7.2b
    the dialog holds the rows of `_prefs.source_fixture` and a state of the sources table
    is set by `_prefs.sources_driver`.
    [known_bad] a fixture dialog with a check box `ctl` and a line edit `dep`, a fixture
    entry and a fixture row: both cases hold through `Binder.connect()` and `evaluate()`;
    with the row dropped the case `ctl` False names `dep`; a case whose controller state is
    no bool is named as having no driver. AST read (review S14 FIX-81; 12 f): a planted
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

            # review S16 FIX-106: a row with no controller and a part with `dependents()`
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
    # review S14 FIX-77, FIX-81: a row whose dependent sits on an open tab, or is an id of a
    # table row with the source `added`, is no row of a done tab
    added = {name for row in bindings.TABLE if row.source == "added" for name in row.ids}
    open_ids = {s["id"] for s in _prefs.sens_entries(_prefs.OPEN_TABS)}
    # review S16 FIX-106: a row with no controller is no manifest entry (the Fortune box of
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
    # 7.2b: the entries of the sources table need the fixture rows and a driver
    fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture")
    rig = _prefs.rig(tmp_path / "profile", conf=fx.conf, scheduler=ManualScheduler(),
                     slideshow=True)
    try:
        rig.scheduler.advance(bindings.LOADING_MS)
        find = _prefs.finder(rig.prefs)
        assert _prefs.sens_failures(wanted, find, _prefs.sources_driver(rig.prefs)) == []
    finally:
        rig.close()


# ---- PFS-01, General (TP-7.2b; GM-05) ----------------------------------------------------------
# `[7.2b1]`: the two entries a check box drives. The eight entries the `sources` selection and
# the add menu drive join at `[7.2b2]`.


@pytest.mark.parametrize("line", [1167, 1168])
def test_pfs01_general(line, tmp_path, watchdog):  # noqa: F811
    """PFS-01 General (RED-B; upstream `variety/PreferencesVarietyDialog.py:1166-1168`). The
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


# ---- PFS-01, General, the entries of the sources table and its menus (TP-7.2b, `[7.2b2]`) ------

SOURCE_LINES = {466: "add_menu_<name>", 504: "remove_menu_delete_files", 797: "use_button",
                805: "edit_source", 807: "open_folder", 816: "edit_source",
                829: "remove_sources", 832: "remove_sources"}


@pytest.mark.parametrize("line", sorted(SOURCE_LINES))
def test_pfs01_general_sources(line, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFS-01 General (RED-B; upstream `variety/PreferencesVarietyDialog.py:464-466`,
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


# ---- PFS-01, Quotes (TP-7.3, `[7.3b]`; GM-05) --------------------------------------------------

QUOTES_LINES = {1171: "quotes_change_interval_text", 1174: "quotes_change_interval_time_unit"}


@pytest.mark.parametrize("line", sorted(QUOTES_LINES))
def test_pfs01_quotes(line, tmp_path, watchdog):  # noqa: F811
    """PFS-01 Quotes (RED-B; upstream `variety/PreferencesVarietyDialog.py:1170-1176`). The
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


# ---- PFS-01, Downloading and Slideshow (TP-8.1, `[8.1b]`; GM-05) --------------------------------


def test_pfs01_downloading(tmp_path, watchdog):  # noqa: F811
    """PFS-01 Downloading (RED-B; upstream `variety/PreferencesVarietyDialog.py:1221-1224`).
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


# ---- PFS-01, Filtering (TP-8.2, `[8.2a1]`; GM-05) ------------------------------------------------

# upstream line -> (dependent, controller); `variety/PreferencesVarietyDialog.py:1178-1192`
FILTERING_LINES = {1179: ("desired_color", "desired_color_enabled"),
                   1182: ("min_size", "min_size_enabled"),
                   1183: ("min_size_label", "min_size_enabled"),
                   1186: ("min_rating", "min_rating_enabled"),
                   1189: ("name_regex", "name_regex_enabled"),
                   1192: ("lightness", "lightness_enabled")}


@pytest.mark.parametrize("line", sorted(FILTERING_LINES))
def test_pfs01_filtering(line, tmp_path, watchdog):  # noqa: F811
    """PFS-01 Filtering (RED-B; upstream `variety/PreferencesVarietyDialog.py:1178-1192`).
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
