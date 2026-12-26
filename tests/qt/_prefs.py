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
  `repeated_names(options)` (7.2b): those and `add_menu_<name>`, the four names of
  `ADD_FIXED` then the names of `Options.CONFIGURABLE_IMAGE_SOURCES`, sorted.
- `sens_entries(done_tabs)`, `sens_failures(entries, find, drive=None)`: PFS-01.
- 7.2b, the sources table: `ConfigSource`, `SOURCE_ROWS`, `ROW`, `SELECTIONS`,
  `MENU_ITEMS`, `source_fixture(monkeypatch, folder, downloaders=())`, `finder(dialog)`,
  `sources_view(dialog)`, `select_rows`, `selected_rows`, `table_rows`, `set_row_enabled`
  and `sources_driver(dialog, driven=None)`, each described at its definition.
- 7.3 (TP-7.3; interface in `tests/qt/test_prefs_quotes.py` and
  `tests/qt/test_font_control.py`): `QuoteJumble`, `QUOTE_SOURCES`, `FORTUNE`,
  `quote_names(jumble)`, `quote_fixture(rig)`, `repeated_names(options, jumble=None)` with
  the key `quote_source_<name>`, `value_labels(rows)`, `raw_option(conf, key)`,
  `plain(value)`, and the PFR-01
  drivers `DRIVERS` with `PART_VALUES` (review S14 FIX-87; W2-SE2 N-9), each described at
  its definition.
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
# `slideshow_box` left at `[8.1b1]`, `fetch_box` at `[8.1b2]`, `filtering_box` at `[8.2a1]`,
# `customize_box` at `[8.2a2]`, the three static pages at `[8.2b]`
STEP_8 = ()
IN_PLACE = {"filters": "effects_box"}
# review S14 FIX-77: the page under construction. `[7.2b1]` and `[7.2b2]` bound controls of
# General with `("general_tab_box",)` here; the page joined `bindings.DONE_TABS` at `[7.2b3]`.
OPEN_TABS = ()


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


def value_labels(rows):
    """The names the A7 substitutions of the entries of `rows` allow with no entry of
    their own: `<id>_value` per `GtkScale` (QSlider + value label) and, from TP-8.2,
    `<id>_browse` per `GtkFileChooserButton` (line edit + "Browse…" button)."""
    return ({row["id"] + "_value" for row in rows if row["class"] == "GtkScale"}
            | {row["id"] + "_browse" for row in rows if row["class"] == "GtkFileChooserButton"})


# the fixed entries of the add menu (upstream `variety/PreferencesVarietyDialog.py:405-431`)
ADD_FIXED = ("Images", "Folders", "Sequential Albums (order by filename)",
             "Sequential Albums (order by date)")


def repeated_names(options, jumble=None):
    from variety.Options import Options

    names = filter_names(options)
    names["add_menu_<name>"] = list(ADD_FIXED) + sorted(
        s.get_source_name() for s in Options.CONFIGURABLE_IMAGE_SOURCES)
    # 7.3: one check box per quote source of `facade.jumble`; none with no jumble
    names["quote_source_<name>"] = [] if jumble is None else quote_names(jumble)
    return names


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


def sens_failures(sens, find, drive=None):
    """One line per case of `sens` whose dependent's `isEnabled()` differs from the case
    after the controllers were set. A controller state that is no bool goes to
    `drive(entry, controller, state)` (7.2b: `sources_driver`), which sets it and returns
    the id of the dependent to read, or None for the entry's id; with no `drive` such a
    state is one line itself."""
    out = []
    for entry in sens:
        for case in entry["cases"]:
            driven, dependent = True, entry["id"]
            for controller, state in case["when"].items():
                if isinstance(state, bool):
                    find(controller).setChecked(state)
                elif drive is None:
                    out.append("%s: no driver for %s=%r" % (entry["id"], controller, state))
                    driven = False
                else:
                    dependent = drive(entry, controller, state) or dependent
            if driven and find(dependent).isEnabled() is not case["enabled"]:
                out.append("%s: enabled %r with %r" % (entry["id"], not case["enabled"],
                                                       case["when"]))
    return out


# ---- 7.2b: the sources fixture and the drivers of PFS-01 General (TP-7.2b, `[7.2b2]`) ----------

class ConfigSource:
    """A configurable image source of the fixture: the members the add menu, the sources
    table and the two add dialogs call. `validate` gives an error for the query `bad`."""

    def __init__(self, name, source_type, online):
        self.name, self.source_type, self.online = name, source_type, online
        self.validated = []

    def needs_internet(self):
        return self.online

    def get_source_name(self):
        return self.name

    def get_source_type(self):
        return self.source_type

    def get_description(self):
        return "The %s source" % self.name

    def get_ui_short_description(self):  # the add menu's text (upstream `:445`)
        return "Images from %s" % self.name

    def get_ui_instruction(self):
        return "Type a <b>%s</b> search." % self.name

    def get_ui_short_instruction(self):
        return "%s search:" % self.name

    def validate(self, query, **kwargs):
        self.validated.append((query, kwargs))
        return query.strip(), ("No images for that search" if query.strip() == "bad" else None)


# the rows the fixture file gives the table, in order: (key, enabled, type)
SOURCE_ROWS = (("favorites", True, "favorites"), ("folder_a", True, "folder"),
               ("folder_b", False, "folder"), ("image", True, "image"),
               ("online", False, "online"), ("wallhaven", False, "wallhaven"),
               ("fetched", True, "fetched"))
ROW = {key: i for i, (key, _enabled, _type) in enumerate(SOURCE_ROWS)}
# manifest selection state -> the rows selected (`glade_manifest.json` `sensitivity`)
SELECTIONS = {
    "no_selection": (),
    "selection_equals_enabled_rows": ("favorites", "folder_a", "image", "fetched"),
    "selection_differs_from_enabled_rows": ("folder_b",),
    "one_row_of_an_editable_type": ("online",),
    "other_selection": ("folder_a",),
    "one_row_selected": ("folder_a",),
    "none_or_several_selected": ("folder_a", "folder_b"),
    "every_selected_row_removable": ("folder_a", "image", "online"),
    "a_selected_row_not_removable": ("favorites", "folder_a"),
    "selection_holds_an_editable_type": ("folder_a", "online"),
    "selection_holds_no_editable_type": ("folder_a", "image"),
}
MENU_ITEMS = {"needs_internet": "add_menu_Online", "no_internet_needed": "add_menu_Local"}


def source_fixture(monkeypatch, folder, downloaders=()):
    """Three configurable sources on `Options` (Online and Wallhaven need the internet,
    Local does not; types `online`, `wallhaven`, `localsrc`) and `downloaders` as
    `Options.SIMPLE_DOWNLOADERS` (an engine built earlier in the process leaves its own
    lists on the class, `variety/core/engine.py:361-368`), two folders and one image
    file under `folder`, and the text of a `variety.conf` whose `[sources]` section holds
    the rows of `SOURCE_ROWS` and, between `wallhaven` and `fetched`, one row of a type
    no source supports (`gone_type`). Returns a namespace: `conf`, `sources` ({type:
    `ConfigSource`}), `locations` ({row key: the location in the file}), `shown` ({row
    key: the text of the Location column})."""
    import types

    from variety import Texts
    from variety.Options import Options

    folder.mkdir(parents=True, exist_ok=True)
    sources = [ConfigSource("Online", "online", True), ConfigSource("Local", "localsrc", False),
               ConfigSource("Wallhaven", "wallhaven", True)]
    monkeypatch.setattr(Options, "CONFIGURABLE_IMAGE_SOURCES", sources)
    monkeypatch.setattr(Options, "IMAGE_SOURCES", list(sources))
    monkeypatch.setattr(Options, "SIMPLE_DOWNLOADERS", list(downloaders))
    monkeypatch.setattr(Options, "CONFIGURABLE_IMAGE_SOURCES_MAP",
                        {s.get_source_type(): s for s in sources})
    for name in ("walls a", "walls b"):
        (folder / name).mkdir(exist_ok=True)
    image = folder / "one.jpg"
    image.write_bytes(b"\xff\xd8\xff\xd9")
    locations = {"favorites": "The Favorites folder", "folder_a": str(folder / "walls a"),
                 "folder_b": str(folder / "walls b"), "image": str(image),
                 "online": "sunsets", "wallhaven": "mountains",
                 "fetched": "The Fetched folder"}
    lines = ["[sources]"]
    for i, (key, enabled, kind) in enumerate(SOURCE_ROWS, 1):
        if key == "fetched":
            lines.append("src%d = True|gone_type|kept" % i)
        lines.append("src%d%s = %s|%s|%s" % (i, "b" if key == "fetched" else "", enabled, kind,
                                           locations[key]))
    shown = dict(locations, favorites=Texts.SOURCES["favorites"][1],
                 fetched=Texts.SOURCES["fetched"][1])
    return types.SimpleNamespace(conf="\n".join(lines) + "\n", locations=locations, shown=shown,
                                 sources={s.get_source_type(): s for s in sources})


def finder(dialog):
    """`find(name)`: the one widget of `dialog` with that `objectName`, else its one
    `QAction` (a menu entry)."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QWidget

    def find(name):
        found = dialog.findChildren(QWidget, name) or dialog.findChildren(QAction, name)
        assert len(found) == 1, (name, len(found))
        return found[0]

    return find


def sources_view(dialog):
    from PySide6.QtWidgets import QAbstractItemView

    found = dialog.findChildren(QAbstractItemView, "sources")
    assert len(found) == 1, "%d item views named 'sources'" % len(found)
    return found[0]


def select_rows(view, rows):
    """Select whole rows of `view` (row numbers or keys of `ROW`), no other."""
    from PySide6.QtCore import QItemSelectionModel

    flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
    view.selectionModel().clearSelection()
    for row in rows:
        view.selectionModel().select(view.model().index(ROW.get(row, row), 0), flags)


def selected_rows(view):
    return sorted({index.row() for index in view.selectionModel().selectedIndexes()})


def table_rows(view):
    """`[(enabled, type, location text)]` of the view's model, in order."""
    from PySide6.QtCore import Qt

    model = view.model()

    def checked(r):
        # `data` gives the state as an int (2) or as a `Qt.CheckState`; None with no state
        state = model.index(r, 0).data(Qt.ItemDataRole.CheckStateRole)
        return state is not None and Qt.CheckState(state) == Qt.CheckState.Checked

    return [(checked(r), model.index(r, 1).data(), model.index(r, 2).data())
            for r in range(model.rowCount())]


def set_row_enabled(view, row, enabled):
    """The user's click on the check cell of `row`: `setData` with `CheckStateRole`."""
    from PySide6.QtCore import Qt

    state = Qt.CheckState.Checked if enabled else Qt.CheckState.Unchecked
    assert view.model().setData(view.model().index(ROW.get(row, row), 0), state,
                                Qt.ItemDataRole.CheckStateRole)


def sources_driver(dialog, driven=None):
    """The `drive` of `sens_failures` on a dialog built from `source_fixture`: a state of
    `SELECTIONS` selects its rows in `sources`; a state of `MENU_ITEMS` names the add-menu
    entry to read. `driven` collects `(controller, state)`."""
    def drive(entry, controller, state):
        if driven is not None:
            driven.append((controller, state))
        if controller == "sources":
            select_rows(sources_view(dialog), SELECTIONS[state])
            return None
        assert controller == entry["id"] == "add_menu_<name>", (entry["id"], controller)
        return MENU_ITEMS[state]

    return drive


# ---- 7.3: the quote sources fixture, the file's text and the PFR-01 drivers (TP-7.3) -----------

# (name, description) of the two fixture quote sources; the jumble also holds the real
# `FortuneSource` class
QUOTE_SOURCES = (("Fixture A", "Quotes from A"), ("Fixture B", "Quotes from B"))
FORTUNE = "UNIX fortune program"  # `FortuneSource.get_info()["name"]`


class QuoteJumble:
    """`facade.jumble` of the fixture. `get_plugins(clazz)` gives the dicts `{"plugin",
    "class", "info"}` of the plugins whose class is a subclass of `clazz`, sorted by
    `info["name"]` (`jumble/Jumble.py:96-117`), and appends `clazz` to `asked`. It holds one
    plugin per pair of `sources`, each an `IQuoteSource` subclass, and with `fortune` the
    real `FortuneSource`."""

    def __init__(self, sources=QUOTE_SOURCES, fortune=True):
        from variety.plugins.builtin.quotes.FortuneSource import FortuneSource
        from variety.plugins.IQuoteSource import IQuoteSource

        self.asked, self.plugins = [], []
        for name, description in sources:
            info = {"name": name, "description": description, "author": "fixture",
                    "version": "1"}
            cls = type("Fixture%d" % len(self.plugins), (IQuoteSource,), {
                "get_info": classmethod(lambda cls, info=info: dict(info)),
                "get_random": lambda self: [], "activate": lambda self: None,
                "deactivate": lambda self: None})
            self.plugins.append({"plugin": cls(), "class": cls, "info": info})
        if fortune:
            info = FortuneSource.get_info()
            assert info["name"] == FORTUNE, info
            self.plugins.append({"plugin": FortuneSource(), "class": FortuneSource,
                                 "info": info})

    def get_plugins(self, clazz=None, typename=None, name=None, active=None):
        self.asked.append(clazz)
        return sorted([p for p in self.plugins
                       if (not clazz or issubclass(p["class"], clazz))
                       and (not name or p["info"]["name"] == name)],
                      key=lambda p: p["info"]["name"])


def quote_names(jumble):
    from variety.plugins.IQuoteSource import IQuoteSource

    return [p["info"]["name"] for p in jumble.get_plugins(IQuoteSource)]


def quote_fixture(rig_, sources=QUOTE_SOURCES, fortune=True):
    """A `QuoteJumble` as `rig_.engine.jumble`, then `reload()` of the built dialog (the
    quote source check boxes are built at each load). Returns the jumble."""
    rig_.engine.jumble = QuoteJumble(sources, fortune)
    if rig_.prefs is not None:
        rig_.prefs.reload()
    return rig_.engine.jumble


def raw_option(conf, key):
    """The texts after `=` of the lines of `key` in the file `conf`, stripped."""
    return [line.split("=", 1)[1].strip()
            for line in Path(conf).read_text(encoding="utf-8").splitlines()
            if "=" in line and line.split("=", 1)[0].strip() == key]


def plain(value):
    """A list for a tuple, so that a color read from the file equals the color written."""
    return list(value) if isinstance(value, (list, tuple)) else value


# the value the `part` driver loads into the part of an option (each is no default)
PART_VALUES = {"clock_font": "Arial Bold 24", "clock_date_font": "Arial 12",
               "quotes_font": "Arial Italic 18", "quotes_text_color": (10, 200, 30),
               "quotes_bg_color": (1, 2, 3), "quotes_disabled_sources": ["Fixture B"]}


def _drive_check(dialog, row, start):
    box = dialog.find(row.ids[0])
    assert box.isChecked() is bool(start), (row.attr, box.isChecked(), start)
    box.setChecked(not start)
    return not start


def _drive_combo(dialog, row, start):
    combo = dialog.find(row.ids[0])
    assert combo.currentData() == start, (row.attr, combo.currentData(), start)
    index = [i for i in range(combo.count()) if combo.itemData(i) != start][0]
    combo.setCurrentIndex(index)
    return combo.itemData(index)


def _drive_time(dialog, row, start):
    text, unit = dialog.find(row.ids[0]), dialog.find(row.ids[1])
    assert int(text.text()) * unit.currentData() == start, (row.attr, text.text(), start)
    unit.setCurrentIndex(unit.findData(3600))
    text.setText("2")
    return 7200


def _drive_text(dialog, row, start):
    line = dialog.find(row.ids[0])
    assert line.text() == start, (row.attr, line.text(), start)
    line.setText("fixture text, more")
    return "fixture text, more"


def _drive_value(dialog, row, start):
    from PySide6.QtWidgets import QDoubleSpinBox

    widget, scale = dialog.find(row.ids[0]), getattr(row, "scale", 1)
    if isinstance(widget, QDoubleSpinBox):  # TP-8.1 PB-01 [value_float]: a `float` option
        assert widget.value() == float(start), (row.attr, widget.value(), start)
        widget.setValue(float(start) + 1.5)
        return float(start) + 1.5
    assert widget.value() == round(start * scale), (row.attr, widget.value(), start)
    # the first of these inside the widget's range that is not its value (`slideshow_pan`
    # ends at 20)
    new = [n for n in (25, 30, 15) if n <= widget.maximum() and n != widget.value()][0]
    widget.setValue(new)
    return new if scale == 1 else new / scale


def _drive_part(dialog, row, start):
    part = dialog.find(row.ids[0])
    assert plain(part.save(start)) == plain(start), (row.attr, part.save(start), start)
    part.load(PART_VALUES[row.attr])
    part.on_change()
    return PART_VALUES[row.attr]


# PFR-01 from 7.3 (review S14 FIX-87; W2-SE2 N-9): one driver per kind. `DRIVERS[row.kind](
# dialog, row, start)` reads that the widgets of the row show `start`, the option's value
# in the file, sets another value as a user change does, and returns the value the file is
# to hold after the row's delay. The `part` driver loads `PART_VALUES[row.attr]` into the
# part and calls its `on_change`.
DRIVERS = {"check": _drive_check, "combo": _drive_combo, "time": _drive_time,
           "text": _drive_text, "value": _drive_value, "part": _drive_part}


# ---- 8.1: the Slideshow and Downloading pages (TP-8.1, `[8.1b]`) --------------------------------
# Interface (DECLARED, red stage S3; `tests/qt/test_prefs_slideshow.py`,
# `tests/qt/test_prefs_downloading.py`):
# - `variety/qt/preferences/slideshow.py`: `screens()` → `[(name, width, height)]` over
#   `QGuiApplication.screens()` in device pixels, read by the page at each load;
#   `build(dialog, page)`. The 12 rows of the page carry `needs="slideshow"`.
# - `variety/qt/preferences/downloading.py`: `build(dialog, page)`.
# - Each of `slideshow_custom_chooser` and `fetched_folder_chooser` is a `FolderButton`
#   under a `FolderChooser`, the part of that id in `dialog.parts`.

# the screens a test gives the Slideshow page
SCREENS = (("A", 1920, 1080), ("B", 1280, 1024))
MONITOR_ITEMS = ["All", "1 - A, 1920x1080", "2 - B, 1280x1024"]
SLIDESHOW_SLIDERS = {"slideshow_fade": (100, 5, 40, "1.00"), "slideshow_zoom": (100, 5, 20, "1.00"),
                     "slideshow_pan": (20, 1, 5, "0.20")}  # maximum, single step, default, widest


def screens_fixture(monkeypatch):
    """`slideshow.screens` gives `SCREENS`. Call it before the rig is built."""
    slideshow = importlib.import_module("variety.qt.preferences.slideshow")
    monkeypatch.setattr(slideshow, "screens", lambda: list(SCREENS))
    return slideshow


def focus_out(widget):
    """The widget receives `QEvent.Type.FocusOut`, as when the user leaves it."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QFocusEvent
    from PySide6.QtWidgets import QApplication

    QApplication.sendEvent(widget, QFocusEvent(QEvent.Type.FocusOut,
                                               Qt.FocusReason.TabFocusReason))


def same_folder(a, b):
    import os

    return (os.path.normcase(os.path.normpath(os.path.expanduser(str(a))))
            == os.path.normcase(os.path.normpath(os.path.expanduser(str(b)))))


def folder_answers(monkeypatch):
    """`_blocking.get_existing_directory` gives the next text of the returned list;
    `asked` of the list's owner is not kept: a test reads the option."""
    from variety.qt import _blocking

    answers = []
    monkeypatch.setattr(_blocking, "get_existing_directory",
                        lambda parent, title, folder: answers.pop(0))
    return answers


def refuse_access(monkeypatch, folder):
    """`os.access` gives False for `folder` in every mode and the real answer elsewhere."""
    import os

    real = os.access
    monkeypatch.setattr(os, "access", lambda path, mode, **kwargs: False if (
        os.path.normcase(str(path)) == os.path.normcase(str(folder))) else real(
            path, mode, **kwargs))


# ---- 8.2a: the form with `visible`, the Filtering and Customize pages (TP-8.2, `[8.2a]`) --------
# Interface (DECLARED, red stage S7; `tests/qt/test_prefs_bindings.py` SN-01,
# `tests/qt/test_prefs_filtering.py`, `tests/qt/test_prefs_customize.py`):
# - `bindings.VISIBILITY`: rows `(dependent id, controller ids, predicate)`, the shape of
#   `SENSITIVITY`. `Binder(shell, find, table=None, sensitivity=None, caps=None,
#   visibility=None)`; `evaluate()` runs both lists; `Binder._show(dependent, visible)` is
#   the one writer of a visible state. `Binder._state` gives `currentIndex()` for a
#   `QComboBox`; `connect()` connects `currentIndexChanged` of a combo controller.
# - `variety/qt/preferences/filtering.py` and `customize.py`: `build(dialog, page)`.
# - `customize.copyto_state(folder)` → `(under_encrypted, can_write, can_read)`, read by
#   the page through the module at each call (upstream `:1258-1263`).
# - `dialog.parts["folder_chooser_copyto"]` (also under `copyto_folder_chooser`, the id of
#   its `FolderButton`): the chooser part, with `get_folder()`, `set_folder(folder)`,
#   `folder` and `on_change` (the page's handler: the form is evaluated again and the apply
#   posted, upstream `on_copyto_changed`, `:1250-1272`).
# - `icon_chooser` is a `QLineEdit`; its "Browse…" button is `icon_chooser_browse` and asks
#   `_blocking.get_open_file(parent, title, folder, name_filter)` → a path or `""`.
# - `variety/qt/_blocking.py` gains `get_open_file`.

FILTERING, CUSTOMIZE = "filtering_box", "customize_box"
ICONS = ["Light", "Dark", "1", "2", "3", "4", "Current", None, "None"]  # index 7: a file
FAVOPS = [[["/", "Copy"]], [["/", "Move"]], [["/", "Both"]]]  # index 0, 1, 2
FAVOPS_DEFAULT = [["Downloaded", "Copy"], ["Fetched", "Move"], ["Others", "Copy"]]
# `copyto_state` results: (under_encrypted, can_write, can_read)
COPYTO_OK = (False, True, True)
COPYTO_STATES = (COPYTO_OK, (True, True, True), (False, False, True), (False, True, False),
                 (True, False, False))
COPYTO_DEPENDENTS = ("copyto_encrypted_note", "copyto_faq_link", "copyto_permissions_box",
                     "copyto_write_permissions_warning", "copyto_read_permissions_warning")
# PFV-01: dependent -> the upstream lines of its manifest `visibility` entries
VISIBILITY_LINES = {
    "icon_chooser": (1239,), "edit_favorites_operations": (1242,),
    "copyto_encrypted_note": (1261, 1270), "copyto_faq_link": (1264, 1269),
    "copyto_permissions_box": (1265, 1271), "copyto_write_permissions_warning": (1266,),
    "copyto_read_permissions_warning": (1267,)}
# the manifest `visibility` lines a node covers with no `VISIBILITY` row: line -> (file,
# function, case)
VISIBILITY_NODES = {121: ("test_prefs_tabs.py", "test_psp01_show_preferences", "status"),
                    313: ("test_prefs_tabs.py", "test_pfw01_wallpaper_tab", "filters"),
                    328: ("test_prefs_quotes.py", "test_qt01_quotes_tab", "sources")}


def copyto_visible(enabled, state):
    """{dependent: visible} of the five copy-to dependents (upstream `:1250-1271`):
    `enabled` is `copyto_enabled` with a folder chosen; `state` a `copyto_state` result. A
    warning inside the hidden box is not visible."""
    encrypted, can_write, can_read = state
    if not enabled:
        return dict(dict.fromkeys(COPYTO_DEPENDENTS, False), copyto_faq_link=True)
    return {"copyto_encrypted_note": encrypted,
            "copyto_faq_link": bool(can_write and can_read and not encrypted),
            "copyto_permissions_box": not can_write or not can_read,
            "copyto_write_permissions_warning": not can_write,
            "copyto_read_permissions_warning": not can_read}


def copyto_fixture(monkeypatch, state=COPYTO_OK):
    """`customize.copyto_state` gives `held["state"]` and appends its folder to
    `held["asked"]`. Call it before the rig is built. Returns `held`."""
    customize = importlib.import_module("variety.qt.preferences.customize")
    held = {"state": state, "asked": []}

    def copyto_state(folder):
        held["asked"].append(folder)
        return held["state"]

    monkeypatch.setattr(customize, "copyto_state", copyto_state)
    return held


def file_answers(monkeypatch):
    """`_blocking.get_open_file` gives the next text of the returned list (`""`: the user
    canceled). The function exists from `[8.2a2]` (review S8 F8-27): the replacement fails
    where `_blocking` has none."""
    from variety.qt import _blocking

    answers = []
    monkeypatch.setattr(_blocking, "get_open_file",
                        lambda parent, title, folder, name_filter="": answers.pop(0))
    return answers


def shown(dialog, name):
    """The explicit hide state of the one widget named `name` and of each parent up to its
    notebook page, on a dialog that is not shown: `isVisibleTo(<its page>)`. While the page
    is the current one this equals `isVisibleTo(dialog)`; the notebook hides every other
    page, so there `isVisibleTo(dialog)` is False for every child (MEASURED S7,
    `cr_scratch/step8_logs/S7/p_visible.out.txt`; TP-8.2 UNVERIFIED 1)."""
    from PySide6.QtWidgets import QWidget

    found = dialog.findChildren(QWidget, name)
    assert len(found) == 1, (name, len(found))
    pages = [page for page in dialog.pages.values() if page.isAncestorOf(found[0])]
    assert len(pages) == 1, (name, len(pages))
    visible = found[0].isVisibleTo(pages[0])
    if dialog.notebook.currentWidget() is pages[0]:
        assert found[0].isVisibleTo(dialog) is visible, name
    return visible


def vis_gaps(lines, rows, nodes):
    """The manifest `visibility` entries `(line, id)` of `lines` that no row of `rows` (a
    `VISIBILITY` list) names as its dependent and no key of `nodes` covers, sorted."""
    held = {row[0] for row in rows}
    return sorted((line, name) for line, name in lines if name not in held and line not in nodes)


def manifest_visibility():
    return [(v["line"], v["id"]) for v in _manifest()["visibility"]]


# ---- 8.2b: the Tips, Changelog and Donate pages (TP-8.2, `[8.2b]`) ------------------------------
# Interface (DECLARED, red stage S7; `tests/qt/test_prefs_static.py`):
# `variety/qt/preferences/static.py` with `build_tips`, `build_changelog`, `build_donate`
# (`(dialog, page)` each) and `CHANGES`, the path of `data/ui/changes.txt`, read through
# the module at each build. Each `GtkLinkButton` is a `LinkLabel` named by its Glade id
# whose `linkActivated` goes out through the dialog's `link_activated`.

STATIC_PAGES = ("tips_and_tricks_box", "changelog_box", "donate_box")
SITE = "https://github.com/varietywalls/variety"
PAYPAL = ("https://www.paypal.com/donate/?business=DHQUELMQRQW46&no_recurring=0"
          "&item_name=Variety+Wallpaper+Changer&currency_code=EUR")
# link label -> (page, the `.ui` URI, the `.ui` label or None: GTK shows the URI)
# (`.ui:3731-3742`, `:3971-3980`, `:4004-4013`, `:4037-4046`, `:4167-4176`, `:4200-4209`,
# `:4233-4242`, `:4337-4350`)
LINKS = {
    "copyto_faq_link": (CUSTOMIZE, "https://answers.launchpad.net/variety/+faq/2271",
                        "Still doesn't work?"),
    "linkbutton3": ("tips_and_tricks_box", SITE, None),
    "linkbutton1": ("tips_and_tricks_box", SITE + "/issues", None),
    "linkbutton5": ("tips_and_tricks_box", PAYPAL, "Donate via PayPal"),
    "linkbutton6": ("changelog_box", SITE, None),
    "linkbutton7": ("changelog_box", SITE + "/issues", None),
    "linkbutton9": ("changelog_box", PAYPAL, "Donate via PayPal"),
    "linkbutton4": ("donate_box", PAYPAL, "Donate via PayPal")}
BITCOIN = "bc1qgxlvmwe2pj5lvku6vm53edes3q7c3ykta7xyu4"  # `.ui:4383`
TEXT_VIEWS = {"textview1": "tips_and_tricks_box", "textview2": "changelog_box"}
SCROLLED_82 = ("tips_scrolled_window", "changes_scrolled_window")  # waiver rows, `[8.2b]`
