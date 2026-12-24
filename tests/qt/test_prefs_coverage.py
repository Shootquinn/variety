"""PFC-01: option coverage of the done Preferences tabs (TP-7.2a, `[7.2a1]`; AC-4; gameplan
Preferences check; `tests/qt/upstream_pref_options.txt`, TP-7.1c PO-01). The interface is in
`tests/qt/_prefs.py`: `bindings.TABLE`, `bindings.DONE_TABS`, `bindings.ADDED_OPTIONS`, and
`_prefs.IN_PLACE`, the third source of a bound attribute (ruled S12s FIX-51).
"""

import pytest

from tests.qt import _prefs


@pytest.mark.parametrize("case", ["done_tabs", "no_extra", "known_bad"])
def test_pfc01_coverage(case):
    """PFC-01 (RED-B). [done_tabs] every `DONE_TABS` entry is a notebook page id, and the
    rows of the option list and the `IN_PLACE` options on a done tab are bound: 0 missing
    (with `effects_box` done, an unbound `filters` is named). [no_extra] every bound
    attribute is a row of the option list on the row's tab, a name of `ADDED_OPTIONS`
    (empty at 7.2a) or a name of `IN_PLACE` on its tab; every row's tab is a done tab, its
    `kind` one of `KINDS`, its `apply` `fast` or `slow`, its `source` `options`, `platform`
    or `added`; a `custom` row carries both callables; the ids of a row that binds a listed
    option are not empty and are ids the option list gives that option (review S14 FIX-72;
    W2-SE2 N-9 b). [known_bad] a fixture table over a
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
                              load=lambda find, options: None,
                              save=lambda find, options: None)]
        assert _prefs.missing(table, ("t",), fixture) == []
        assert _prefs.missing(table[1:], ("t",), fixture) == ["alpha"]
        assert _prefs.missing(table, ("t", "later"), fixture) == ["gamma"]
        in_place = {"delta": "t", "epsilon": "later"}
        assert _prefs.missing(table, ("t",), fixture, in_place) == ["delta"]
        held = table + [bindings.Row("delta", ("d",), "t", "custom",
                                     load=lambda find, options: None,
                                     save=lambda find, options: None)]
        assert _prefs.missing(held, ("t",), fixture, in_place) == []
        assert _prefs.IN_PLACE == {"filters": "effects_box"}
        assert _prefs.missing([], ("effects_box",), []) == ["filters"]
        return
    pages = [page for page, _title in _prefs.PAGES]
    assert set(bindings.DONE_TABS) <= set(pages), bindings.DONE_TABS
    if case == "done_tabs":
        assert _prefs.missing(bindings.TABLE, bindings.DONE_TABS, listed) == []
        return
    assert tuple(bindings.ADDED_OPTIONS) == (), bindings.ADDED_OPTIONS
    tab_of = {attr: tab for attr, tab, _ids in listed}
    tab_of.update(_prefs.IN_PLACE)
    ids_of = {attr: ids for attr, _tab, ids in listed}
    wrong = []
    for row in bindings.TABLE:
        if row.tab not in bindings.DONE_TABS:
            wrong.append((row.attr, "tab %r is not done" % row.tab))
        if row.kind not in bindings.KINDS or row.apply not in ("fast", "slow"):
            wrong.append((row.attr, row.kind, row.apply))
        if row.source not in ("options", "platform", "added"):
            wrong.append((row.attr, "source %r" % row.source))
        if row.kind == "custom" and not (callable(row.load) and callable(row.save)):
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
    assert wrong == [], wrong
    attrs = [row.attr for row in bindings.TABLE if row.attr]
    assert len(attrs) == len(set(attrs)), sorted(attrs)
