"""Shared helpers of the 7.2a rows (TP-7.2a; `tests/qt/test_prefs_bindings.py`,
`test_prefs_coverage.py`, `test_prefs_sensitivity.py`, `test_prefs_tabs.py`,
`test_prefs_roundtrip.py`, and the Preferences rows of `test_builder.py`,
`test_glade_trace.py`, `test_accessible.py`, `test_keys.py`). No test here.

Interface the 7.2a suite fixes (DECLARED, red stage S13r).

`variety/qt/preferences/bindings.py` (`[7.2a1]`):
- `FAST_MS` 100, `SLOW_MS` 1000, `LOADING_MS` 1000 (upstream `delayed_apply`,
  `delayed_apply_slow`, the load guard; `PreferencesVarietyDialog.py:938-944`, `:364-373`).
- `Row(attr, ids, tab, kind, apply="fast", source="options", load=None, save=None,
  minimum=5, after=None)`: one binding. `kind` is one of `KINDS` (`check`, `combo`, `time`,
  `part`, `custom`); `apply` `fast` or `slow`; `source` `options`, `platform` or `added`.
  `check`: `ids[0]` is a `QCheckBox`. `combo`: `ids[0]` is a `QComboBox` whose item data is
  the option value. `part`: `find(ids[0])` is a part (`FolderChooser`, `FilterGrid`).
  `time`: `ids` is (the
  `QLineEdit`, the unit `QComboBox` whose item data is the unit in seconds: 1, 60, 3600,
  86400); `minimum` is the least number of seconds. `custom`: `load(binder, options)` sets
  the widgets and `save(binder, options)` writes the option (review S14 FIX-86).
- `TABLE` (the rows of the done tabs), `SENSITIVITY` (rows `(dependent id, controller ids,
  predicate)`; `predicate(values)` takes {controller id: its checked state} and returns the
  dependent's enabled state), `DONE_TABS` (the notebook page ids whose controls are bound:
  empty at `[7.2a1]`, `("effects_box",)` at `[7.2a2]`), `ADDED_OPTIONS` (empty).
- `Binder(shell, find, table=TABLE, sensitivity=SENSITIVITY)`: `find(id)` gives the widget
  (or `FolderChooser`) of an id. `load()`: a fresh `Options()` read, every row's widgets
  set, `evaluate()`; `loading` is True from the call until `LOADING_MS` later on
  `shell.scheduler`. `save()`: a fresh `Options()` read, every row written, `write()`, then
  `facade.reload_config()` when `facade.running`; an exception is logged and gives one
  `shell.alert`. `connect()`: every non-custom row's widgets and every controller of
  `sensitivity` call `changed(row)` or `evaluate()` on a user change. `changed(row)` posts
  `save` after `FAST_MS` or `SLOW_MS` by `row.apply`; `post(delay_ms)` does it for a delay;
  a newer post replaces the pending one; nothing is posted while `loading`. `cancel()`
  drops the pending apply; `close()` drops the pending apply and the load guard (`Shell.close`
  calls it); `flush()` runs a pending apply now, and `load()` starts with it. `options` is
  the last `Options` read; `state` is a dict for the callables of `custom` rows. Kinds
  from `[7.2a2] fix` (review S14 FIX-66, FIX-67): `part` (`find(ids[0])` has `load(value)`,
  `save(current)` → the value to write, and `on_change`) in place of `folder`; a `custom`
  row's `load` and `save` take `(binder, options)`, its optional `after(binder, options)`
  runs after `reload_config`.

`variety/qt/preferences/dialog.py`:
- `PreferencesDialog(shell, parent=None)`: a `BaseDialog` named
  `preferences_variety_dialog`. `notebook`: a `QTabWidget` named `notebook`, outside every
  scroll area, one page per notebook page of `PreferencesVarietyDialog.ui` in upstream
  order; a page is a `QScrollArea` with `widgetResizable`, named by the page id
  (`general_tab_box`, `effects_box`, ...); the Slideshow page is absent when
  `platform.capabilities().slideshow` is False. In `footer`: `status_message` (a `QLabel`,
  hidden while its text is empty) and the box `dialog-action_area1` with the one button
  `save`, text "Close". `binder`: the dialog's `Binder`. `reload()`: `binder.load()` and
  the status text; the constructor ends with it. `update_status()` reads
  `facade.server_options`. `select_page(page_id)`. `save` clicked: `binder.post(FAST_MS)`,
  hide, `facade.trigger_download()`. Window close: hide and `trigger_download()` alone.
  Tab stops (KB-01): the tab bar is one; `notebook` and the pages are none
  (`QTabWidget.setFocusPolicy` also sets the policy of its focus proxy, the tab bar).
- Wallpaper page (`[7.2a2]`): `wallpaper_auto_rotate` (`QCheckBox`),
  `wallpaper_display_mode` (`QComboBox`, item data the mode id, text the title),
  `wallpaper_mode_description` (`QLabel`), one `QCheckBox` `filter_<name>` per
  `options.filters` entry, and the labels the manifest lists for the tab.

`variety.qt.shell.Shell`: `show_preferences(page=None, focus_current=False)` through
`_open_once("preferences", ...)`: built once, reloaded when it was hidden, `page` selected;
`server_status_changed()` → the open dialog's `update_status()`; `close()` calls the dialog's
`Binder.close()`; `preferences(create=True)` → the dialog, built unshown at the first call,
the one call of `PreferencesDialog(`.

`tests/qt/_builder.py` (BL-02): `MODES` (three display modes with `id`, `title`,
`description`; the first is `os`); `PrefsEngine(FakeEngine)` with `running` True, `options`
(an `Options` read from the profile), `server_options` {} and `get_display_modes()` → the
modes; `build_prefs(profile, *, conf="", modes=MODES, scheduler=None, slideshow=False,
dialog=True, default_profile=False)` → the rig of `build` plus `conf` (the `variety.conf`
path under `profile`, written with `conf` before the first read) and `prefs` (a
`PreferencesDialog(shell)`, unshown; None with `dialog=False`). It sets the process profile
path to `profile` (as the default profile with `default_profile=True`); `close()` destroys
`prefs`, closes the shell and puts the three profile globals back; a second `close()` does
nothing.

This module:
- `PAGES`: the 11 `(page id, title)` pairs in upstream order, read from the manifest.
- `rig(profile, **kwargs)`: imports `variety.qt.preferences.bindings`, then
  `_builder.build_prefs(profile, **kwargs)`.
- `count_writes(monkeypatch)`: wraps `Options.write`; returns the list it appends to.
- `calls(rig, name)`: the number of facade calls of `name` the engine recorded.
- `file_options()`: a fresh `Options()` read of the profile's file.
- `bound(table)`: `{attr: row}` of the rows that carry an option attribute.
- `IN_PLACE`: the option attributes upstream's `apply` changes without an assignment to
  `self.options.<attr>`, the form the option list is built from, each with its tab:
  `filters` (`for f in self.options.filters: f[0] = ...`,
  `variety/PreferencesVarietyDialog.py:1088-1089`). The option list stays the 57
  assignment targets (PO-01); a row of the table binds an `IN_PLACE` option with no row
  in the file (ruled S12s FIX-51).
- `OPEN_TABS` (review S14 FIX-77): the page ids whose controls are bound in part, outside
  `DONE_TABS`. PFT-01 [empty_pages], PFC-01 [no_extra] and PFS-01 [done_tabs] accept
  widgets, rows and sensitivity rows on an open tab; PFC-01 [done_tabs] holds it apart
  from `DONE_TABS`.
- `missing(table, done_tabs, listed, in_place=None)`: the option attrs of `listed` (rows
  of `upstream_pref_options.txt`) and of `in_place` (default `IN_PLACE`) on a done tab
  that no row of `table` binds.
- `entries(done_tabs)`: the manifest entries and hand rows the trace expects of the dialog:
  those outside every tab, those of a done tab, and the page root of each other tab.
- `filter_names(options)`: `{"filter_<name>": [the filter names]}` for the trace.
- `sens_entries(done_tabs)`, `sens_failures(entries, find, tab_of=None)`: PFS-01.
"""

import importlib
import json
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
MANIFEST = CLONE / "tests" / "qt" / "glade_manifest.json"
HAND = CLONE / "tests" / "qt" / "glade_manifest_hand.json"
OPTION_LIST = CLONE / "tests" / "qt" / "upstream_pref_options.txt"
UI = "PreferencesVarietyDialog.ui"
TOP = "preferences_variety_dialog"
# TP-7.2a Behavior, Dialog: the titles in upstream order (`PreferencesVarietyDialog.ui:169`)
TITLES = ("General", "Wallpaper", "Quotes", "Clock", "Slideshow", "Downloading", "Filtering",
          "Customize", "Tips", "Changelog", "Donate")
STEP_8 = ("slideshow_box", "fetch_box", "filtering_box", "customize_box",
          "tips_and_tricks_box", "changelog_box", "donate_box")
IN_PLACE = {"filters": "effects_box"}
# review S14 FIX-77: the page under construction. `[7.2b1]` and `[7.2b2]` bind controls of
# General; the page joins `bindings.DONE_TABS` at `[7.2b3]`, where this becomes `()`.
OPEN_TABS = ("general_tab_box",)


def _manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _hand():
    return json.loads(HAND.read_text(encoding="utf-8"))


def _pages():
    by_index = {}
    for e in _manifest()["entries"]:
        if e["file"] == UI and e["tab_label"]:
            by_index[e["tab"]["index"]] = (e["tab"]["id"], e["label"])
    return tuple(by_index[i] for i in sorted(by_index))


PAGES = _pages()


def rig(profile, **kwargs):
    importlib.import_module("variety.qt.preferences.bindings")
    from tests.qt import _builder

    return _builder.build_prefs(profile, **kwargs)


def count_writes(monkeypatch):
    from variety.Options import Options

    writes, real = [], Options.write
    monkeypatch.setattr(Options, "write", lambda self: writes.append(1) or real(self))
    return writes


def calls(rig_, name):
    return sum(1 for call in rig_.engine.calls if call[0] == name)


def file_options():
    from variety.Options import Options

    options = Options()
    options.read()
    return options


def bound(table):
    return {row.attr: row for row in table if row.attr}


def listed_options(path=OPTION_LIST):
    """`(attr, tab, [ids])` per row of the upstream option list."""
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            attr, tab, ids = [f.strip() for f in line.split("|")]
            out.append((attr, tab, [i.strip() for i in ids.split(",") if i.strip()]))
    return out


def missing(table, done_tabs, listed, in_place=None):
    have = bound(table)
    asked = [(attr, tab) for attr, tab, _ids in listed]
    asked += sorted((IN_PLACE if in_place is None else in_place).items())
    return sorted(attr for attr, tab in asked if tab in done_tabs and attr not in have)


def entries(done_tabs):
    rows = []
    for e in _manifest()["entries"]:
        if e["file"] != UI:
            continue
        tab = e["tab"]
        if tab is None or tab["id"] in done_tabs or e["id"] == tab["id"]:
            rows.append(e)
    rows += [r for r in _hand()["rows"]
             if r.get("tab") and r["tab"]["id"] in done_tabs
             and ("PreferencesVarietyDialog" in r["source"])]
    assert rows and any(r["id"] == TOP for r in rows), rows[:1]
    return rows


def filter_names(options):
    return {"filter_<name>": [f[1] for f in options.filters]}


def _tabs_by_id():
    tabs = {e["id"]: e["tab"]["id"] for e in _manifest()["entries"]
            if e["file"] == UI and e["tab"]}
    tabs.update({r["id"]: r["tab"]["id"] for r in _hand()["rows"] if r.get("tab")})
    return tabs


def sens_entries(done_tabs):
    """The manifest `sensitivity` entries whose dependent sits on a done tab."""
    tabs = _tabs_by_id()
    unknown = sorted({s["id"] for s in _manifest()["sensitivity"]} - set(tabs))
    assert unknown == [], "sensitivity ids with no tab: %r" % unknown
    return [s for s in _manifest()["sensitivity"] if tabs[s["id"]] in done_tabs]


def sens_failures(sens, find):
    """One line per case of `sens` whose dependent's `isEnabled()` differs from the case
    after the controllers were set. A controller state that is no bool has no driver before
    7.2b and is one line itself."""
    out = []
    for entry in sens:
        for case in entry["cases"]:
            driven = True
            for controller, state in case["when"].items():
                if not isinstance(state, bool):
                    out.append("%s: no driver for %s=%r" % (entry["id"], controller, state))
                    driven = False
                    continue
                find(controller).setChecked(state)
            if driven and find(entry["id"]).isEnabled() is not case["enabled"]:
                out.append("%s: enabled %r with %r" % (entry["id"], not case["enabled"],
                                                       case["when"]))
    return out
