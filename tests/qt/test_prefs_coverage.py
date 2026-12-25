"""PFC-01: option coverage of the done Preferences tabs (TP-7.2a, `[7.2a1]`; AC-4; gameplan
Preferences check; `tests/qt/upstream_pref_options.txt`, TP-7.1c PO-01). The interface is in
`tests/qt/_prefs.py`: `bindings.TABLE`, `bindings.DONE_TABS`, `bindings.ADDED_OPTIONS`, and
`_prefs.IN_PLACE`, the third source of a bound attribute (ruled S12s FIX-51).
"""

import pytest

from tests.qt import _prefs


@pytest.mark.parametrize("case", ["done_tabs", "no_extra", "known_bad"])
def test_pfc01_coverage(case):
    """PFC-01 (RED-B). [done_tabs] every `DONE_TABS` entry is a notebook page id, every
    `_prefs.OPEN_TABS` entry is a page id outside `DONE_TABS` (review S14 FIX-77; a row of
    [no_extra] may sit on an open tab), and the
    rows of the option list and the `IN_PLACE` options on a done tab are bound: 0 missing
    (with `effects_box` done, an unbound `filters` is named). [no_extra] every bound
    attribute is a row of the option list on the row's tab, a name of `ADDED_OPTIONS`
    (the two text size options from 7.2b1) or a name of `IN_PLACE` on its tab; every
    row's tab is a done tab, its
    `kind` one of `KINDS`, its `apply` `fast` or `slow`, its `source` `options`, `platform`
    or `added`; a `custom` row carries `load` and `save`, and a `custom` row of no option
    `load` and `save` or `after` (review S16 FIX-89: `AUTOSTART_ROW`); the ids of a row
    that binds a listed
    option are not empty and are ids the option list gives that option (review S14 FIX-72;
    W2-SE2 N-9 b); no widget id sits in two rows (review S18 FIX-116).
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
        # a row of no option writes nothing: its `after` stands for `save` (review S16 FIX-89)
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
    # review S18 FIX-116: a widget id is bound by one row (a second row would load its
    # value into the first row's widget and both rows would write it)
    ids = [name for row in bindings.TABLE for name in row.ids]
    twice = sorted({name for name in ids if ids.count(name) > 1})
    assert twice == [], twice
    assert wrong == [], wrong
    attrs = [row.attr for row in bindings.TABLE if row.attr]
    assert len(attrs) == len(set(attrs)), sorted(attrs)


# ---- PFC-01 [added] (TP-7.2b, `[7.2b1]`; [Q-20]; GW-01) ----------------------------------------

TEXT_SIZE_IDS = ("text_size_system", "text_size_label", "text_size_percent", "text_size_value")


def waiver_gaps(ids, rows):
    """The ids of `ids` with no row in `rows` (dicts of `glade_waivers.csv`) whose approver
    names Quinn, sorted."""
    held = {row["Glade id"] for row in rows if "Quinn" in row["approver"]}
    return sorted(set(ids) - held)


def test_pfc01_added_options():
    """PFC-01 [added] (RED-B). Control first: four fixture rows → no gap; one row removed →
    its id is named; a row whose approver does not name Quinn → its id is named. Then
    `bindings.ADDED_OPTIONS` equals (`text_size_system`, `text_size_percent`); each name is
    bound on `general_tab_box` with the source `added` and is no row of the option list;
    each of the four control ids has a waiver row whose approver names Quinn, with the
    clause "no added features" and the sub-task 7.2b1."""
    import csv

    from tests.qt import _dialogs
    from variety.qt.preferences import bindings

    fixture = [{"Glade id": name, "approver": "Quinn 2026-12-23"} for name in TEXT_SIZE_IDS]
    assert waiver_gaps(TEXT_SIZE_IDS, fixture) == []
    assert waiver_gaps(TEXT_SIZE_IDS, fixture[1:]) == ["text_size_system"]
    other = fixture[:3] + [{"Glade id": "text_size_value", "approver": "SWE S14"}]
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
    assert {(row["NR-4 clause"], row["sub-task"]) for row in mine} == {
        ("no added features", "7.2b1")}, mine
