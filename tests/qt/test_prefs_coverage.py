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

"""PFC-01: option coverage of the done Preferences tabs against the upstream option list
(`tests/qt/upstream_pref_options.txt`, PO-01). The interface is in
`tests/qt/_prefs.py`: `bindings.TABLE`, `bindings.DONE_TABS`, `bindings.ADDED_OPTIONS`, and
`_prefs.IN_PLACE`, the third source of a bound attribute.
"""

import pytest

from tests.qt import _prefs


@pytest.mark.parametrize("case", ["done_tabs", "no_extra", "known_bad"])
def test_pfc01_coverage(case):
    """PFC-01. [done_tabs] every `DONE_TABS` entry is a notebook page id, every
    `_prefs.OPEN_TABS` entry is a page id outside `DONE_TABS` (a row of
    [no_extra] may sit on an open tab), and the
    rows of the option list and the `IN_PLACE` options on a done tab are bound: 0 missing
    (with `effects_box` done, an unbound `filters` is named). [no_extra] every bound
    attribute is a row of the option list on the row's tab, a name of `ADDED_OPTIONS`
    (the two text size options) or a name of `IN_PLACE` on its tab; every
    row's tab is a done tab, its
    `kind` one of `KINDS`, its `apply` `fast` or `slow`, its `source` `options`, `platform`
    or `added`; a `custom` row carries `load` and `save`, and a `custom` row of no option
    `load` and `save` or `after` (`AUTOSTART_ROW`); the ids of a row
    that binds a listed
    option are not empty and are ids the option list gives that option; no widget id
    sits in two rows.
    [known_bad] a fixture table over a
    three-row fixture list: complete → 0 missing; one binding removed → that attribute
    named; a row on a tab that is not done → not asked for; a fixture in-place attribute
    on the done tab → named until a row binds it."""
    from variety.qt.preferences import bindings

    listed = _prefs.listed_options()
    assert len(listed) == 57, len(listed)
    if case == "known_bad":
        fixture = [("alpha", "t", ["a"]), ("beta", "t", ["b"]), ("gamma", "later", ["c"])]
        table = [bindings.Row("alpha", ("a",), "t", "check"),
                 bindings.Row("beta", ("b",), "t", "check"),
                 bindings.Row(None, ("autostart",), "t", "custom", source="platform",
                              load=lambda binder, options: None,
                              save=lambda binder, options: None)]
        assert _prefs.missing(table, ("t",), fixture) == []
        assert _prefs.missing(table[1:], ("t",), fixture) == ["alpha"]
        assert _prefs.missing(table, ("t", "later"), fixture) == ["gamma"]
        in_place = {"delta": "t", "epsilon": "later"}
        assert _prefs.missing(table, ("t",), fixture, in_place) == ["delta"]
        held = table + [bindings.Row("delta", ("d",), "t", "custom",
                                     load=lambda binder, options: None,
                                     save=lambda binder, options: None)]
        assert _prefs.missing(held, ("t",), fixture, in_place) == []
        assert _prefs.IN_PLACE == {"filters": "effects_box"}
        assert _prefs.missing([], ("effects_box",), []) == ["filters"]
        return
    pages = [page for page, _title in _prefs.PAGES]
    assert set(bindings.DONE_TABS) <= set(pages), bindings.DONE_TABS
    assert set(_prefs.OPEN_TABS) <= set(pages) - set(bindings.DONE_TABS), _prefs.OPEN_TABS
    if case == "done_tabs":
        assert _prefs.missing(bindings.TABLE, bindings.DONE_TABS, listed) == []
        return
    assert tuple(bindings.ADDED_OPTIONS) == ("text_size_system", "text_size_percent")
    tab_of = {attr: tab for attr, tab, _ids in listed}
    tab_of.update(_prefs.IN_PLACE)
    ids_of = {attr: ids for attr, _tab, ids in listed}
    wrong = []
    for row in bindings.TABLE:
        if row.tab not in bindings.DONE_TABS + _prefs.OPEN_TABS:
            wrong.append((row.attr, "tab %r is not done" % row.tab))
        if row.kind not in bindings.KINDS or row.apply not in ("fast", "slow"):
            wrong.append((row.attr, row.kind, row.apply))
        if row.source not in ("options", "platform", "added"):
            wrong.append((row.attr, "source %r" % row.source))
        # a row of no option writes nothing: its `after` stands for `save`
        writes = callable(row.save) or (row.attr is None and callable(row.after))
        if row.kind == "custom" and not (callable(row.load) and writes):
            wrong.append((row.attr, "custom row without load and save"))
        if row.attr is None:
            continue
        if row.attr in bindings.ADDED_OPTIONS:
            continue
        if row.attr in ids_of and not (row.ids and set(row.ids) <= set(ids_of[row.attr])):
            wrong.append((row.attr, "ids %r, the option list has %r"
                          % (row.ids, ids_of[row.attr])))
        if tab_of.get(row.attr) != row.tab:
            wrong.append((row.attr, "tab %r, the option list has %r"
                          % (row.tab, tab_of.get(row.attr))))
    # a widget id is bound by one row (a second row would load its
    # value into the first row's widget and both rows would write it)
    ids = [name for row in bindings.TABLE for name in row.ids]
    twice = sorted({name for name in ids if ids.count(name) > 1})
    assert twice == [], twice
    assert wrong == [], wrong
    attrs = [row.attr for row in bindings.TABLE if row.attr]
    assert len(attrs) == len(set(attrs)), sorted(attrs)


# ---- PFC-01 [added]: the two text size options and their waivers (GW-01) ----------------------

TEXT_SIZE_IDS = ("text_size_system", "text_size_label", "text_size_percent", "text_size_value")


def waiver_gaps(ids, rows):
    """The ids of `ids` with no row in `rows` (dicts of `glade_waivers.csv`) whose approver
    names the project owner, sorted."""
    held = {row["Glade id"] for row in rows if "project owner" in row["approver"]}
    return sorted(set(ids) - held)


def test_pfc01_added_options():
    """PFC-01 [added]. Control first: four fixture rows → no gap; one row removed → its id is
    named; a row whose approver does not name the project owner → its id is named. Then
    `bindings.ADDED_OPTIONS` equals (`text_size_system`, `text_size_percent`); each name is
    bound on `general_tab_box` with the source `added` and is no row of the option list;
    each of the four control ids has a waiver row whose approver names the project owner,
    with the clause "no added features" and the sub-task 7.2b1."""
    import csv

    from tests.qt import _dialogs
    from variety.qt.preferences import bindings

    fixture = [{"Glade id": name, "approver": "project owner 2026-12-23"}
               for name in TEXT_SIZE_IDS]
    assert waiver_gaps(TEXT_SIZE_IDS, fixture) == []
    assert waiver_gaps(TEXT_SIZE_IDS, fixture[1:]) == ["text_size_system"]
    other = fixture[:3] + [{"Glade id": "text_size_value", "approver": "code review"}]
    assert waiver_gaps(TEXT_SIZE_IDS, other) == ["text_size_value"]
    assert tuple(bindings.ADDED_OPTIONS) == ("text_size_system", "text_size_percent")
    table = _prefs.bound(bindings.TABLE)
    listed = {attr for attr, _tab, _ids in _prefs.listed_options()}
    for name in bindings.ADDED_OPTIONS:
        assert name in table and name not in listed, name
        assert (table[name].tab, table[name].source) == ("general_tab_box", "added")
    with open(_dialogs.WAIVERS, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert waiver_gaps(TEXT_SIZE_IDS, rows) == []
    mine = [row for row in rows if row["Glade id"] in TEXT_SIZE_IDS]
    assert {(row["clause"], row["sub-task"]) for row in mine} == {
        ("no added features", "7.2b1")}, mine


# ---- PFC-01 the all-options sweep; PFS-01 [complete] (GM-05) ------------------------------------

# one check box per page that holds options: a click on each posts the one apply
SWEEP_BOXES = {"general_tab_box": "change_enabled", "effects_box": "wallpaper_auto_rotate",
               "quotes_box": "quotes_enabled", "clock_box": "clock_enabled",
               "fetch_box": "clipboard_enabled", "filtering_box": "landscape_enabled",
               "customize_box": "copyto_enabled"}
# the `SENSITIVITY` dependents with no manifest line (`text_size_percent` is an added
# option; `label9`: the note of Filtering that is disabled in every state, `.ui:3179`)
SENSITIVITY_EXCEPTIONS = ("text_size_percent", "quotes_sources_grid", "label9")


@pytest.mark.parametrize("case", ["all_57", "windows_caps"])
def test_pfc01_all_options(case, tmp_path, monkeypatch):
    """PFC-01, the all-options sweep (zero check). [all_57] the option list holds 57 rows;
    `DONE_TABS` equals the 11 page ids of `dialog.PAGES` in order; `_prefs.OPEN_TABS` and
    `_prefs.UNBOUND_TABS` are empty; `missing(TABLE, DONE_TABS, listed_options())` is empty; the
    bound attributes are the 57, `filters` (`IN_PLACE`) and `ADDED_OPTIONS`. [windows_caps]
    a dialog on the capability set of Windows (`lock_screen` False, `slideshow` False)
    and a file that holds a value other than the default for each of the 12 Slideshow
    options: the rows in force bind the 45 options of the ten built pages and none of the
    12; after one click on one check box of each of the seven pages that hold options, one
    apply writes the file once, each clicked option is written, a fresh `Options` read
    holds the 11 Slideshow values that are no path, and the text of each of the 12 in the
    file is unchanged, the folder after `expanduser`."""
    import os

    from PySide6.QtWidgets import QCheckBox

    from tests.qt import _dialogs
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings, dialog as dialog_module

    listed = _prefs.listed_options()
    pages = [row[0] for row in dialog_module.PAGES]
    assert (len(listed), len(pages)) == (57, 11)
    assert list(bindings.DONE_TABS) == pages, bindings.DONE_TABS
    assert (_prefs.OPEN_TABS, _prefs.UNBOUND_TABS) == ((), ())
    if case == "all_57":
        gaps = _prefs.missing(bindings.TABLE, bindings.DONE_TABS, listed)
        print("PFC-01 all_57: %d listed, %d missing" % (len(listed), len(gaps)))
        assert gaps == []
        attrs = {row.attr for row in bindings.TABLE if row.attr}
        assert attrs == ({attr for attr, _tab, _ids in listed} | set(_prefs.IN_PLACE)
                         | set(bindings.ADDED_OPTIONS)), sorted(attrs)
        return
    slideshow = sorted(attr for attr, tab, _ids in listed if tab == "slideshow_box")
    others = {attr for attr, tab, _ids in listed if tab != "slideshow_box"}
    assert (len(slideshow), len(others)) == (12, 45)
    stored = {"slideshow_custom_enabled": True, "slideshow_custom_folder": str(tmp_path),
              "slideshow_downloads_enabled": True, "slideshow_fade": 0.7,
              "slideshow_favorites_enabled": False, "slideshow_mode": "Window",
              "slideshow_monitor": "2", "slideshow_pan": 0.1, "slideshow_seconds": 9.5,
              "slideshow_sort_order": "Name, asc", "slideshow_sources_enabled": False,
              "slideshow_zoom": 0.6}
    assert sorted(stored) == slideshow
    # a text with a comma is quoted: ConfigObj reads `Name, asc` unquoted as a list, and
    # `Options.read` then keeps the default (`variety/Options.py:497-505`)
    conf = "".join(('%s = "%s"\n' if "," in str(value) else "%s = %s\n") % (attr, value)
                   for attr, value in sorted(stored.items()))
    held = _prefs.copyto_fixture(monkeypatch)
    rig = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler(),
                     lock_screen=False, slideshow=False)
    try:
        dialog = rig.prefs
        # the folder is compared by its text in the file, as PFR-01
        # [absent] does (`tests/qt/test_prefs_needs.py:240-262`): `Options.write` collapses
        # the home prefix (`variety/Options.py:888`) and a fresh `Options` read turns a
        # `slideshow_custom_folder` under the home folder into the Pictures folder (`:489`)
        values = [attr for attr in slideshow if attr != "slideshow_custom_folder"]
        before = _prefs.file_options()
        was = {attr: _prefs.plain(getattr(before, attr)) for attr in values}
        defaults = type(before)()
        defaults.set_defaults()
        assert [attr for attr in values
                if was[attr] == _prefs.plain(getattr(defaults, attr))] == [], was
        raw = {attr: _prefs.raw_option(rig.conf, attr) for attr in slideshow}
        in_force = {row.attr for row in dialog.binder.rows() if row.attr}
        assert in_force & set(slideshow) == set() and others <= in_force, (
            sorted(others - in_force), sorted(in_force & set(slideshow)))
        rig.scheduler.advance(bindings.LOADING_MS)
        writes = _prefs.count_writes(monkeypatch)
        clicked = {}
        for page, name in SWEEP_BOXES.items():
            box = _dialogs.child(dialog, name, QCheckBox)
            assert dialog.pages[page].isAncestorOf(box), name
            row = [row for row in dialog.binder.rows() if name in row.ids][0]
            box.setChecked(not box.isChecked())
            clicked[row.attr] = box.isChecked()
        assert len(clicked) == len(SWEEP_BOXES) and set(clicked) <= others
        rig.scheduler.advance(bindings.SLOW_MS)
        assert len(writes) == 1, len(writes)
        after = _prefs.file_options()
        assert {attr: getattr(after, attr) for attr in clicked} == clicked
        assert {attr: _prefs.plain(getattr(after, attr)) for attr in values} == was
        raw_now = {attr: _prefs.raw_option(rig.conf, attr) for attr in slideshow}
        paths = [os.path.normcase(os.path.expanduser(both.pop("slideshow_custom_folder")[0]))
                 for both in (raw, raw_now)]
        assert paths == [os.path.normcase(str(tmp_path))] * 2, paths
        assert raw_now == raw, (raw_now, raw)
        assert held["asked"], "copyto_enabled was checked: the folder state was read"
    finally:
        rig.close()


def test_pfs01_complete():
    """PFS-01 [complete]. `DONE_TABS` holds the 11 pages. The manifest
    holds 23 `sensitivity` lines; the dependent of each has a row in `SENSITIVITY`, and
    each controller of the line (the dependent itself aside) is a controller of a row of
    that dependent; every `SENSITIVITY` dependent is a manifest dependent or one
    of `SENSITIVITY_EXCEPTIONS` (`text_size_percent`, `quotes_sources_grid`, `label9`),
    each of which has a row."""
    import json

    from variety.qt.preferences import bindings

    assert len(bindings.DONE_TABS) == 11, bindings.DONE_TABS
    lines = json.loads(_prefs.MANIFEST.read_text(encoding="utf-8"))["sensitivity"]
    assert len(lines) == 23, len(lines)
    assert len(_prefs.sens_entries(bindings.DONE_TABS)) == 23
    held = {}
    for row in bindings.SENSITIVITY:
        held.setdefault(row[0], set()).update(row[1])
    # `:466`: the entry `add_menu_<name>` lists itself, the state of one menu entry
    gaps = sorted((s["line"], s["id"]) for s in lines
                  if s["id"] not in held
                  or not set(s["controllers"]) - {s["id"]} <= held[s["id"]])
    print("PFS-01 complete: %d lines, %d rows, %d gaps" % (
        len(lines), len(bindings.SENSITIVITY), len(gaps)))
    assert gaps == [], gaps
    loose = sorted(set(held) - {s["id"] for s in lines} - set(SENSITIVITY_EXCEPTIONS))
    assert loose == [], loose
    assert set(SENSITIVITY_EXCEPTIONS) <= set(held), sorted(held)
