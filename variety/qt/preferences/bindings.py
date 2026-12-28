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

"""Preferences bindings (upstream `variety/PreferencesVarietyDialog.py`:
`reload` `:124-373`, `apply` `:956-1153`, the apply timers `:938-954`, the time fields
`:543-574`).

`TABLE` is the one description of the bound controls. `Binder.load`, `Binder.save`, the round
trip, coverage and sensitivity rows of the tests and the apply class all read it. A `Row`
holds:
- `attr`: the `Options` attribute, or None for a row that binds no option;
- `ids`: the Glade ids of its widgets (or the ids of added widgets);
- `tab`: the notebook page id;
- `kind`, one of `KINDS`. `check`: `ids[0]` is a `QCheckBox`. `combo`: `ids[0]` is a
  `QComboBox` whose item data is the option value; with no current item the option keeps
  its value. `time`: `ids` is (a `QLineEdit`, a unit `QComboBox` whose item data is the
  unit in seconds); `minimum` is the least number of seconds written (upstream `read_time`).
  `part`: `ids[0]` gives a part, an object that shows one option:
  `load(value)` shows the option value, `save(current)` takes the value of the fresh read
  and returns the value to write, and the part calls its `on_change` (set by `connect()`)
  at a user change (`FolderChooser`, `FilterGrid`).
  `custom`: `load(binder, options)` sets the widgets and `save(binder, options)`
  writes the option (a row with `save` None writes none); `binder` gives `find`, `shell` and
  `state`, a dict the row's callables
  keep values in from one call to the next. An optional `after(binder, options)` runs once
  per apply after `facade.reload_config()`, and only while `facade.running`;
- `apply`: `fast` (the apply runs `FAST_MS` after a change) or `slow` (`SLOW_MS`, a text
  entry);
- `source`: `options`, `platform` (a value the Platform holds) or `added` (an option the port
  adds, named in `ADDED_OPTIONS`).

`SENSITIVITY` holds `(dependent id, controller ids, predicate)`: `predicate(values)` takes
{controller id: its state} and returns the dependent's enabled state. The state of a check
box is its checked state; a controller that is a part gives `state()` and calls its
`on_state` (set by `connect()`) when that may have changed (the `sources` part,
`sources.Sources`). `Binder.evaluate()` is the one function that sets the enabled state
of a dependent, after every load and every change of a controller; a dependent with
`dependents()` stands for the objects that call returns. No other module under
`variety/qt/preferences/` calls `setEnabled`. `DONE_TABS` names the notebook pages whose
controls are bound. The `filters` row of Wallpaper is a `part` row on
`filters_grid`: upstream sets the flag of each `options.filters` entry in place
(`:1088-1089`).

General page:
- `AUTOSTART_ROW` (source `platform`, no option): the load checks `autostart` with
  `platform.get_autostart(get_profile_path())` and keeps the value in `state`; the row has
  no `save`, and its `after` calls `platform.set_autostart(checked, get_profile_path())`
  only when the box differs from the value loaded or last set. Upstream calls
  `update_autostart()` after `options.write()` and `reload_config()`, and not at all
  while the parent is not running (`:1132-1139`); it writes a
  `.desktop` file (`:1155-1164`).
- `text_size_system` (`check`) and `TEXT_SIZE_ROW` (`custom`), the two `ADDED_OPTIONS`
  (the text size of the dialogs): the save writes `text_size_percent` only while the box
  is unchecked; the row's `after` calls `shell.apply_text_size()`. `show_text_size(binder)`
  sets what the slider and `text_size_value` show.
- `change_enabled`, `change_interval` (`time`, `slow`), `change_on_start`,
  `internet_enabled`, `favorites_folder` (`part`, the `FolderChooser`).
- `sources` (`part`, `sources.Sources`) and the five `SENSITIVITY` rows of the
  sources table (upstream `:792-832`, `:504`).
- the `SENSITIVITY` row `add_menu_<name>` (upstream `:464-466`).

Clock page (`clock_box` joins `DONE_TABS`): `clock_enabled` (`check`),
`clock_font` and `clock_date_font` (`part`, a `font_control.FontControl`; upstream
`:212-214`, `:1063-1065`).

Quotes page (`quotes_box` joins `DONE_TABS`; upstream `:216-234`,
`:1067-1086`). Two kinds: `value`, where `ids[0]` is a `QSlider` or a
`QSpinBox`: the load sets `round(option * scale)` and the save writes `value()` as an `int`
with `scale` 1 and `value() / scale` otherwise; `text`, where `ids[0]` is a `QLineEdit`,
`slow` unless the row passes `apply`. Rows: three `check`; `quotes_change_interval` (`time`,
`slow`, minimum 10 s); the four sliders (`value`); `quotes_tags` and `quotes_authors`
(`text`); four `part` rows: the two colors (`quotes.ColorControl`), `quotes_font` (a
`FontControl`) and `quotes_disabled_sources` (`quotes.QuoteSources`, found by the id
`quote_source_<name>` of the option list). `SENSITIVITY` holds the two interval rows on
`quotes_change_enabled` (upstream `:1170-1176`) and the row of `quotes_sources_grid`, which
has no controller and the predicate False: `evaluate()` disables the objects of the part's
`dependents()`.

Slideshow page (`slideshow_box` joins `DONE_TABS`; upstream `:236-287`,
`:1091-1130`): 12 rows, each with `needs="slideshow"`. Four `check`;
`slideshow_custom_folder` (`part`, a `FolderChooser` that writes a folder only while it can
be read, `:1099-1100`); `slideshow_sort_order` and `slideshow_mode` (`combo` with `first`:
a value that is no item shows the first item, `:244-255`, `:273-282`); `MONITOR_ROW`
(`custom`: the load fills the combo from `slideshow.monitor_items()` and selects the stored
index, the first entry for anything else; the save writes `"All"` or the index as an
`int`); four `value` rows: `slideshow_seconds` on a `QDoubleSpinBox` (a `value` row on a
widget whose `value()` is a `float` loads and writes a `float`, `:1127`) and the three
sliders with `scale` 100.

Filtering page (`filtering_box` joins `DONE_TABS`; upstream `:187-211`,
`:1031-1060`): 11 rows, each `fast`. Six `check` (`use_landscape_enabled` on
`landscape_enabled`); `lightness_mode` on `lightness` and `min_rating` (`combo`: the item data
is the option value); `MIN_SIZE_ROW` (`custom`: the load selects the first entry of
`MIN_SIZES` not below the stored value, the last when all are below, `:198-202`; the save
writes the `int` of the entry's text, `:1036-1039`); `desired_color` (`part`, a
`quotes.ColorControl` that shows `filtering.GRAY` for a stored None, `:188-195`);
`name_regex` (`text` with `apply="fast"`, `.ui:3344`). `SENSITIVITY` holds the six rows of
upstream `:1178-1192` and the row of `label9`, which has no controller and the predicate
False (`.ui:3179`).

Dependency form. `VISIBILITY` holds rows of the `SENSITIVITY`
shape; the predicate gives the dependent's visible state. `Binder.evaluate()` runs both
lists: `_set` is the one writer of an enabled state and `_show(dependent, visible)` the one
writer of a visible state (`setVisible` on the widget, or on each object of
`dependents()`). The state of a `QComboBox` controller is its `currentIndex()`, and
`connect()` connects its `currentIndexChanged`. `evaluate()` adds the key `"caps"` (the
binder's `caps`) to the values of every predicate: a predicate reads
`caps` None as every capability present, as `rows()` does.

Customize page (`customize_box` joins `DONE_TABS`; upstream `:152-185`,
`:990-1029`): five rows, each `fast`. `ICON_ROW` (`custom`): the index of `ICONS`; a stored
text that is no entry shows `ICON_FILE` with the text in the part `icon_chooser`; at
`ICON_FILE` the save writes that text when it names a readable file, else `Light`
(`:1006-1011`). `FAVOPS_ROW` (`custom`): the index of `FAVOPS`, else `FAVOPS_CUSTOM` with
the list held in `state["favorites_operations"]`; the save writes the entry of the index, or
the held list at `FAVOPS_CUSTOM`. `change_lock_screen` on `change_lock_screen_box` and
`copyto_enabled` (`check`). `COPYTO_ROW` (`custom`, on `copyto_folder_chooser`): the load
shows `facade.get_actual_copyto_folder(<the stored text>)`; the save writes `Default` for
the engine's default folder and the normalized path for another (`:1025-1029`); with no
folder the option keeps its value. `SENSITIVITY` holds the three rows of upstream
`:1246-1255`; `VISIBILITY` the seven dependents of `:1238-1271` and the row of
`change_lock_screen_box`, which has no controller and reads `caps.lock_screen`.
A copy-to row reads the chooser part through `state()`: `is_default()` and, only while
`copyto_enabled` is checked and a folder is held, `read()`, the triple the chooser holds.
Rule: a predicate of `SENSITIVITY` or `VISIBILITY` reads held
values and calls nothing that touches a file, a process or the platform; a part reads such
a value where it changes (`CopyToChooser.set_folder`, `refresh`) and holds it.

`Binder(shell, find, table=TABLE, sensitivity=SENSITIVITY, caps=None, visibility=VISIBILITY)`:
`find(id)` gives the widget (or the part) of an id; `shell` gives the facade, the scheduler
and `alert`; `caps` is the `Capabilities` the dialog read. With no
`visibility`, `VISIBILITY` is read at construction by a binder built with neither `table`
nor `sensitivity`; a binder given either one has no visibility rows.
- `Row.needs` names a `Capabilities` field. `rows()` gives the rows in force: those with
  `needs` None or a true field of `caps`, and every row with `caps` None. `connect`, `load`,
  `show`, `held` and `save` read `rows()`: no id of a skipped row is passed to `find`, and
  `save`, which starts from a fresh read, leaves its option at the file's value.
  `form(rows=None)` gives the rows of `rows` (default `sensitivity`) whose dependent and
  controllers are no id of a skipped row; `connect` and `evaluate` read it for both lists.
- `load()` (upstream `reload`): `flush()`, a fresh `Options()` read, every row's widgets
  set, then `evaluate()`. `loading` is True from the call until `LOADING_MS` later (upstream
  `:364-373`); a second `load()` inside that time starts the time again.
- `flush()`: a pending apply runs now (`cancel()`, `save()`). Difference from upstream:
  upstream's `reload` leaves the apply timer running, and the
  apply then writes the reloaded widgets, so a change made under 100 ms before the dialog
  was hidden and shown again is lost.
- `save()` (upstream `apply`): a fresh `Options()` read, every row written, `write()`, then
  `facade.reload_config()` and every row's `after` when `facade.running` (`:1132-1137`). A
  failure is logged and, when `facade.running`, shown through `shell.alert` (`:1141-1153`).
- `connect()`: a user change of a `check`, `combo`, `part` or `time` row calls
  `changed(row)`; a change of a controller calls `evaluate()`. The code that owns the
  widgets of a `custom` row calls `changed(row)` itself.
- `changed(row)` posts `save` after `FAST_MS` or `SLOW_MS`; `post(delay_ms)` does it for a
  delay. A newer post replaces the pending one (`:946-954`); nothing is posted while
  `loading`. `cancel()` drops the pending apply; `close()` drops it and the load guard,
  and nothing is posted on a closed binder.
  Delays are milliseconds on `shell.scheduler`.
- `show(attr, value)`: the row of `attr` shows `value`; no apply is posted. `held(attr)`:
  the value the widgets of a `check` or `time` row hold.
- `write(attr, value)`: one option no row binds is written now, on the calling
  (GUI) thread, with one `facade.reload_config()`.
- `options`: the last `Options` read.
"""

import dataclasses
import logging
import os
from typing import Any, Callable, Optional, Tuple

from variety.Options import Options
from variety.profile import get_profile_path
from variety.Util import Util

logger = logging.getLogger("variety")

FAST_MS = 100  # upstream `delayed_apply`, 0.1 s
SLOW_MS = 1000  # upstream `delayed_apply_slow`, 1 s
LOADING_MS = 1000  # the load guard
TIME_SHOWN_MIN = 5  # upstream `set_time`: a time under 5 s shows as 5 s
KINDS = ("check", "combo", "time", "part", "custom", "value", "text")
ADDED_OPTIONS = ("text_size_system", "text_size_percent")  # dialog text size; no Glade origin
DONE_TABS = ("general_tab_box", "effects_box", "quotes_box", "clock_box", "slideshow_box",
             "fetch_box", "filtering_box", "customize_box", "tips_and_tricks_box",
             "changelog_box", "donate_box")
GENERAL = "general_tab_box"
QUOTES = "quotes_box"
CLOCK = "clock_box"
SLIDESHOW = "slideshow_box"
DOWNLOADING = "fetch_box"
FILTERING = "filtering_box"
MIN_SIZES = (50, 80, 100)  # the entries of `min_size`, percent of the screen (`.ui:3028-3030`)
CUSTOMIZE = "customize_box"
# the option value of each entry of `icon` (upstream `:152-170`); `ICON_FILE`: an image file
ICONS = ("Light", "Dark", "1", "2", "3", "4", "Current", None, "None")
ICON_FILE = 7
# the option value of the first three entries of `favorites_operations` (`:171-178`)
FAVOPS = ([["/", "Copy"]], [["/", "Move"]], [["/", "Both"]])
FAVOPS_CUSTOM = 3


@dataclasses.dataclass(frozen=True)
class Row:
    attr: Optional[str]
    ids: Tuple[str, ...]
    tab: str
    kind: str
    apply: Optional[str] = None  # None: `slow` for a `text` row, `fast` for the others
    source: str = "options"
    load: Optional[Callable[..., Any]] = None
    save: Optional[Callable[..., Any]] = None
    minimum: int = 5
    after: Optional[Callable[..., Any]] = None
    scale: int = 1
    needs: Optional[str] = None  # a `Capabilities` field; the row is in force while it is true
    first: bool = False  # a `combo` row: a value that is no item shows the first item

    def __post_init__(self):
        if self.apply is None:
            object.__setattr__(self, "apply", "slow" if self.kind == "text" else "fast")


def _autostart_load(binder, options):
    value = bool(binder.shell.platform.get_autostart(get_profile_path()))
    binder.state["autostart"] = value
    binder.find("autostart").setChecked(value)


def _autostart_after(binder, options):
    checked = binder.find("autostart").isChecked()
    if checked != binder.state.get("autostart"):
        binder.shell.platform.set_autostart(checked, get_profile_path())
        binder.state["autostart"] = checked


def show_text_size(binder):
    """The slider and `text_size_value` show the system percent while `text_size_system` is
    checked, else the user's percent. No apply is posted."""
    slider = binder.find("text_size_percent")
    if binder.find("text_size_system").isChecked():
        percent = round(binder.shell.platform.text_scale() * 100)
    else:
        percent = binder.state.get("text_size_percent", slider.value())
    slider.blockSignals(True)
    slider.setValue(percent)
    slider.blockSignals(False)
    binder.find("text_size_value").setText("%d %%" % slider.value())


def _percent_load(binder, options):
    binder.state["text_size_percent"] = options.text_size_percent
    show_text_size(binder)


def _percent_save(binder, options):
    if not binder.find("text_size_system").isChecked():
        percent = binder.find("text_size_percent").value()
        options.text_size_percent = binder.state["text_size_percent"] = percent


def _percent_after(binder, options):
    binder.shell.apply_text_size()


def _monitor_load(binder, options):
    """Upstream `:257-271`: `All`, one entry per screen, then the stored index; a value that
    is no index of the list shows `All`."""
    from variety.qt.preferences import slideshow  # the page module imports this one

    combo = binder.find("slideshow_monitor")
    combo.blockSignals(True)
    combo.clear()
    for text in slideshow.monitor_items():
        combo.addItem(text)
    try:
        index = int(options.slideshow_monitor)
    except (TypeError, ValueError):
        index = 0
    combo.setCurrentIndex(index if 0 <= index < combo.count() else 0)
    combo.blockSignals(False)


def _monitor_save(binder, options):  # upstream `:1113-1116`
    index = binder.find("slideshow_monitor").currentIndex()
    options.slideshow_monitor = "All" if index <= 0 else index


def _hosts_load(binder, options):  # upstream `:150`
    binder.find("clipboard_hosts").setPlainText("\n".join(options.clipboard_hosts))


def _hosts_save(binder, options):  # upstream `:985-988`
    options.clipboard_hosts = Util.split(binder.find("clipboard_hosts").toPlainText())


def _min_size_load(binder, options):  # upstream `:198-202`
    index = 0
    while MIN_SIZES[index] < options.min_size and index < len(MIN_SIZES) - 1:
        index += 1
    binder.find("min_size").setCurrentIndex(index)


def _min_size_save(binder, options):  # upstream `:1036-1039`
    try:
        options.min_size = int(binder.find("min_size").currentText())
    except ValueError:
        pass


def _icon_load(binder, options):  # upstream `:152-170`
    named = isinstance(options.icon, str) and options.icon in ICONS
    binder.find("icon").setCurrentIndex(ICONS.index(options.icon) if named else ICON_FILE)
    if not named:
        binder.find("icon_chooser").set_text(str(options.icon or ""))


def _icon_save(binder, options):  # upstream `:990-1011`
    index = binder.find("icon").currentIndex()
    if index == ICON_FILE:
        path = binder.find("icon_chooser").text()
        options.icon = path if path and os.access(path, os.R_OK) else "Light"
    elif index >= 0:
        options.icon = ICONS[index]


def _favops_load(binder, options):  # upstream `:171-180`
    held = binder.state["favorites_operations"] = [
        list(pair) for pair in options.favorites_operations]
    binder.find("favorites_operations").setCurrentIndex(
        FAVOPS.index(held) if held in FAVOPS else FAVOPS_CUSTOM)


def _favops_save(binder, options):  # upstream `:970`, `:1013-1021`
    index = binder.find("favorites_operations").currentIndex()
    if 0 <= index < FAVOPS_CUSTOM:
        options.favorites_operations = [list(pair) for pair in FAVOPS[index]]
    elif "favorites_operations" in binder.state:
        options.favorites_operations = binder.state["favorites_operations"]


def _copyto_load(binder, options):  # upstream `:185`
    folder = binder.shell.facade.get_actual_copyto_folder(options.copyto_folder)
    binder.find("copyto_folder_chooser").set_folder(folder)


def _copyto_save(binder, options):  # upstream `:1025-1029`
    chooser = binder.find("copyto_folder_chooser")
    if chooser.get_folder():
        options.copyto_folder = "Default" if chooser.is_default() else chooser.get_folder()


def _copyto(v):
    """The chooser part while `copyto_enabled` is checked and a folder is held, else None
    (upstream `:1251`)."""
    chooser = v["folder_chooser_copyto"]
    return chooser if v["copyto_enabled"] and chooser.get_folder() else None


def _copyto_note(v):  # upstream `:1261`, `:1270`
    chooser = _copyto(v)
    return chooser is not None and chooser.read()[0]


def _copyto_link(v):  # `:1264`, `:1269`
    chooser = _copyto(v)
    if chooser is None:
        return True
    encrypted, can_write, can_read = chooser.read()
    return can_write and can_read and not encrypted


def _copyto_box(v):  # `:1265`, `:1271`
    chooser = _copyto(v)
    return chooser is not None and not all(chooser.read()[1:])


def _copyto_write(v):  # `:1266`
    chooser = _copyto(v)
    return chooser is not None and not chooser.read()[1]


def _copyto_read(v):  # `:1267`
    chooser = _copyto(v)
    return chooser is not None and not chooser.read()[2]


# the page posts the apply of the three rows: at `currentIndexChanged` of a combo, at
# `textChanged` of `icon_chooser`, after the Edit dialog and at the chooser's `on_change`
ICON_ROW = Row("icon", ("icon", "icon_chooser"), CUSTOMIZE, "custom", load=_icon_load,
               save=_icon_save)
FAVOPS_ROW = Row("favorites_operations", ("favorites_operations",), CUSTOMIZE, "custom",
                 load=_favops_load, save=_favops_save)
COPYTO_ROW = Row("copyto_folder", ("copyto_folder_chooser",), CUSTOMIZE, "custom",
                 load=_copyto_load, save=_copyto_save)
MONITOR_ROW = Row("slideshow_monitor", ("slideshow_monitor",), SLIDESHOW, "custom",
                  load=_monitor_load, save=_monitor_save, needs="slideshow")
# the page posts the apply at `currentIndexChanged` of the combo
MIN_SIZE_ROW = Row("min_size", ("min_size",), FILTERING, "custom", load=_min_size_load,
                   save=_min_size_save)
# the page posts the apply at `FocusOut` of the edit (`downloading.LeaveWatch`)
HOSTS_ROW = Row("clipboard_hosts", ("clipboard_hosts",), DOWNLOADING, "custom",
                load=_hosts_load, save=_hosts_save)
AUTOSTART_ROW = Row(None, ("autostart",), GENERAL, "custom", source="platform",
                    load=_autostart_load, after=_autostart_after)
TEXT_SIZE_ROW = Row("text_size_percent", ("text_size_percent",), GENERAL, "custom",
                    source="added", load=_percent_load, save=_percent_save,
                    after=_percent_after)
TABLE = [
    AUTOSTART_ROW,
    Row("text_size_system", ("text_size_system",), GENERAL, "check", source="added"),
    TEXT_SIZE_ROW,  # after `text_size_system`: its load reads the box
    Row("change_enabled", ("change_enabled",), GENERAL, "check"),
    Row("change_interval", ("change_interval_text", "change_interval_time_unit"), GENERAL,
        "time", apply="slow"),
    Row("change_on_start", ("change_on_start",), GENERAL, "check"),
    Row("internet_enabled", ("internet_enabled",), GENERAL, "check"),
    Row("sources", ("sources",), GENERAL, "part"),
    Row("favorites_folder", ("favorites_folder_chooser",), GENERAL, "part"),
    Row("wallpaper_auto_rotate", ("wallpaper_auto_rotate",), "effects_box", "check"),
    Row("wallpaper_display_mode", ("wallpaper_display_mode",), "effects_box", "combo"),
    Row("filters", ("filters_grid",), "effects_box", "part"),
    Row("clock_enabled", ("clock_enabled",), CLOCK, "check"),
    Row("clock_font", ("clock_font",), CLOCK, "part"),
    Row("clock_date_font", ("clock_date_font",), CLOCK, "part"),
    Row("quotes_enabled", ("quotes_enabled",), QUOTES, "check"),
    Row("quotes_change_enabled", ("quotes_change_enabled",), QUOTES, "check"),
    Row("quotes_change_interval",
        ("quotes_change_interval_text", "quotes_change_interval_time_unit"), QUOTES, "time",
        apply="slow", minimum=10),  # upstream `get_quotes_change_interval`, `:586-592`
    Row("quotes_text_color", ("quotes_text_color",), QUOTES, "part"),
    Row("quotes_font", ("quotes_font",), QUOTES, "part"),
    Row("quotes_text_shadow", ("quotes_text_shadow",), QUOTES, "check"),
    Row("quotes_bg_color", ("quotes_bg_color",), QUOTES, "part"),
    Row("quotes_bg_opacity", ("quotes_bg_opacity",), QUOTES, "value"),
    Row("quotes_hpos", ("quotes_hpos",), QUOTES, "value"),
    Row("quotes_width", ("quotes_width",), QUOTES, "value"),
    Row("quotes_vpos", ("quotes_vpos",), QUOTES, "value"),
    Row("quotes_disabled_sources", ("quote_source_<name>",), QUOTES, "part"),
    Row("quotes_tags", ("quotes_tags",), QUOTES, "text"),
    Row("quotes_authors", ("quotes_authors",), QUOTES, "text"),
    # the Slideshow page, built only with `caps.slideshow` (upstream `:236-287`, `:1091-1130`)
    Row("slideshow_sources_enabled", ("slideshow_sources_enabled",), SLIDESHOW, "check",
        needs="slideshow"),
    Row("slideshow_favorites_enabled", ("slideshow_favorites_enabled",), SLIDESHOW, "check",
        needs="slideshow"),
    Row("slideshow_downloads_enabled", ("slideshow_downloads_enabled",), SLIDESHOW, "check",
        needs="slideshow"),
    Row("slideshow_custom_enabled", ("slideshow_custom_enabled",), SLIDESHOW, "check",
        needs="slideshow"),
    Row("slideshow_custom_folder", ("slideshow_custom_chooser",), SLIDESHOW, "part",
        needs="slideshow"),
    Row("slideshow_sort_order", ("slideshow_sort_order",), SLIDESHOW, "combo",
        needs="slideshow", first=True),
    MONITOR_ROW,
    Row("slideshow_mode", ("slideshow_mode",), SLIDESHOW, "combo", needs="slideshow",
        first=True),
    Row("slideshow_seconds", ("slideshow_seconds",), SLIDESHOW, "value", needs="slideshow"),
    Row("slideshow_fade", ("slideshow_fade",), SLIDESHOW, "value", scale=100,
        needs="slideshow"),
    Row("slideshow_zoom", ("slideshow_zoom",), SLIDESHOW, "value", scale=100,
        needs="slideshow"),
    Row("slideshow_pan", ("slideshow_pan",), SLIDESHOW, "value", scale=100,
        needs="slideshow"),
    # the Downloading page (upstream `:147-150`, `:981-988`)
    Row("fetched_folder", ("fetched_folder_chooser",), DOWNLOADING, "part"),
    Row("clipboard_enabled", ("clipboard_enabled",), DOWNLOADING, "check"),
    Row("clipboard_use_whitelist", ("clipboard_use_whitelist",), DOWNLOADING, "check"),
    HOSTS_ROW,
    # the Filtering page (upstream `:187-211`, `:1031-1060`)
    Row("use_landscape_enabled", ("landscape_enabled",), FILTERING, "check"),
    Row("min_size_enabled", ("min_size_enabled",), FILTERING, "check"),
    MIN_SIZE_ROW,
    Row("lightness_enabled", ("lightness_enabled",), FILTERING, "check"),
    Row("lightness_mode", ("lightness",), FILTERING, "combo"),
    Row("desired_color_enabled", ("desired_color_enabled",), FILTERING, "check"),
    Row("desired_color", ("desired_color",), FILTERING, "part"),
    Row("min_rating_enabled", ("min_rating_enabled",), FILTERING, "check"),
    Row("min_rating", ("min_rating",), FILTERING, "combo"),
    Row("name_regex_enabled", ("name_regex_enabled",), FILTERING, "check"),
    Row("name_regex", ("name_regex",), FILTERING, "text", apply="fast"),
    # the Customize page (upstream `:152-185`, `:990-1029`)
    ICON_ROW,
    FAVOPS_ROW,
    Row("change_lock_screen", ("change_lock_screen_box",), CUSTOMIZE, "check"),
    Row("copyto_enabled", ("copyto_enabled",), CUSTOMIZE, "check"),
    COPYTO_ROW,
]


def _use(v):  # upstream `:794-797`
    return bool(v["sources"].selected) and set(v["sources"].selected) != set(v["sources"].enabled)


def _edit(v):  # `:805`, `:816`
    types = v["sources"].types
    return (len(types) == 1 and types[0] in Options.get_editable_source_types()
            and v["internet_enabled"])


def _remove(v):  # `:827-832`
    types = v["sources"].types
    return bool(types) and all(t in Options.get_removable_source_types() for t in types)


def _delete_files(v):  # `:477-482`, `:504`
    return any(t in Options.get_editable_source_types() for t in v["sources"].types)


SENSITIVITY = [
    # upstream `on_change_enabled_toggled`, `:1166-1168`
    ("change_interval_text", ("change_enabled",), lambda v: v["change_enabled"]),
    ("change_interval_time_unit", ("change_enabled",), lambda v: v["change_enabled"]),
    # text size: the slider holds the user's value; it is off while the system value is used
    ("text_size_percent", ("text_size_system",), lambda v: not v["text_size_system"]),
    # an add-menu entry of a source that needs the internet (upstream `:464-466`); the
    # dependent is the part `general.AddEntries`
    ("add_menu_<name>", ("internet_enabled",), lambda v: v["internet_enabled"]),
    # the sources table: upstream `on_sources_selection_changed`, `:792-832`, and `:504`
    ("remove_menu_delete_files", ("sources",), _delete_files),
    ("use_button", ("sources",), _use),
    ("edit_source", ("internet_enabled", "sources"), _edit),
    ("open_folder", ("sources",), lambda v: len(v["sources"].selected) == 1),
    ("remove_sources", ("sources",), _remove),
    # upstream `on_quotes_change_enabled_toggled`, `:1170-1176`
    ("quotes_change_interval_text", ("quotes_change_enabled",),
     lambda v: v["quotes_change_enabled"]),
    ("quotes_change_interval_time_unit", ("quotes_change_enabled",),
     lambda v: v["quotes_change_enabled"]),
    # no controller: the dependents are the check boxes of the quote sources whose tool the
    # platform lacks (`quotes.QuoteSources.dependents()`)
    ("quotes_sources_grid", (), lambda v: False),
    # upstream `update_clipboard_state`, `:1221-1222`
    ("clipboard_use_whitelist", ("clipboard_enabled",), lambda v: v["clipboard_enabled"]),
    # the Filtering page: upstream `:1178-1192`
    ("desired_color", ("desired_color_enabled",), lambda v: v["desired_color_enabled"]),
    ("min_size", ("min_size_enabled",), lambda v: v["min_size_enabled"]),
    ("min_size_label", ("min_size_enabled",), lambda v: v["min_size_enabled"]),
    ("min_rating", ("min_rating_enabled",), lambda v: v["min_rating_enabled"]),
    ("name_regex", ("name_regex_enabled",), lambda v: v["name_regex_enabled"]),
    ("lightness", ("lightness_enabled",), lambda v: v["lightness_enabled"]),
    # no controller: the note beside the color is disabled in every state (`.ui:3179`)
    ("label9", (), lambda v: False),
    # the Customize page: upstream `:1246-1255`
    ("folder_chooser_copyto", ("copyto_enabled",), lambda v: v["copyto_enabled"]),
    ("copyto_use_default", ("copyto_enabled", "folder_chooser_copyto"),
     lambda v: v["copyto_enabled"] and not v["folder_chooser_copyto"].is_default()),
    ("copyto_faq_link", ("copyto_enabled",), lambda v: v["copyto_enabled"]),
]

COPYTO = ("copyto_enabled", "folder_chooser_copyto")
# (dependent id, controller ids, predicate): the predicate gives the visible state
VISIBILITY = [
    # the Customize page: upstream `:1238-1271`
    ("icon_chooser", ("icon",), lambda v: v["icon"] == ICON_FILE),
    ("edit_favorites_operations", ("favorites_operations",),
     lambda v: v["favorites_operations"] == FAVOPS_CUSTOM),
    ("copyto_encrypted_note", COPYTO, _copyto_note),
    ("copyto_faq_link", COPYTO, _copyto_link),
    ("copyto_permissions_box", COPYTO, _copyto_box),
    ("copyto_write_permissions_warning", COPYTO, _copyto_write),
    ("copyto_read_permissions_warning", COPYTO, _copyto_read),
    # no controller: shown only while the platform can set the lock screen
    ("change_lock_screen_box", (), lambda v: v["caps"] is None or v["caps"].lock_screen),
]


class Binder:
    def __init__(self, shell, find, table=None, sensitivity=None, caps=None, visibility=None):
        self.shell = shell
        self.find = find
        self.table = TABLE if table is None else table
        self.sensitivity = SENSITIVITY if sensitivity is None else sensitivity
        if visibility is None:  # the module's rows go with the module's table and form
            visibility = VISIBILITY if table is None and sensitivity is None else []
        self.visibility = visibility
        self.caps = caps
        self.loading = False
        self.options = None
        self.state = {}
        self._pending = None
        self._guard = None
        self._closed = False

    # ---- the rows in force ----------------------------------------------------------------------

    def rows(self):
        """The rows of the table whose `needs` is None or names a true field of `caps`, in
        table order; every row while `caps` is None."""
        if self.caps is None:
            return list(self.table)
        return [row for row in self.table
                if row.needs is None or getattr(self.caps, row.needs)]

    def form(self, rows=None):
        """The rows of `rows` (default: `sensitivity`) that name no id of a skipped row."""
        active = self.rows()
        skipped = {name for row in self.table if row not in active for name in row.ids}
        return [entry for entry in (self.sensitivity if rows is None else rows)
                if entry[0] not in skipped and not skipped.intersection(entry[1])]

    # ---- wiring -------------------------------------------------------------------------------

    def connect(self):
        for row in self.rows():
            slot = (lambda *_args, row=row: self.changed(row))
            if row.kind == "check":
                self.find(row.ids[0]).toggled.connect(slot)
            elif row.kind == "combo":
                self.find(row.ids[0]).currentIndexChanged.connect(slot)
            elif row.kind == "part":
                self.find(row.ids[0]).on_change = slot
            elif row.kind == "time":
                self.find(row.ids[0]).textChanged.connect(slot)
                self.find(row.ids[1]).currentIndexChanged.connect(slot)
            elif row.kind == "value":
                self.find(row.ids[0]).valueChanged.connect(slot)
            elif row.kind == "text":
                self.find(row.ids[0]).textChanged.connect(slot)
        names = []
        for _dependent, controllers, _predicate in self.form() + self.form(self.visibility):
            names += [name for name in controllers if name not in names]
        for name in names:
            controller = self.find(name)
            if hasattr(controller, "toggled"):
                controller.toggled.connect(lambda *_args: self.evaluate())
            elif hasattr(controller, "currentIndexChanged"):
                controller.currentIndexChanged.connect(lambda *_args: self.evaluate())
            else:
                controller.on_state = self.evaluate

    @staticmethod
    def _state(controller):
        """The state a predicate reads: the checked state of a check box, the current index
        of a combo box, `state()` of a part."""
        if hasattr(controller, "isChecked"):
            return controller.isChecked()
        if hasattr(controller, "currentIndex"):
            return controller.currentIndex()
        return controller.state()

    @staticmethod
    def _set(dependent, enabled):
        """The one writer of an enabled state: the widget or menu entry itself, or each
        object of `dependents()` for a part that stands for several."""
        targets = dependent.dependents() if hasattr(dependent, "dependents") else (dependent,)
        for target in targets:
            target.setEnabled(enabled)

    @staticmethod
    def _show(dependent, visible):
        """The one writer of a visible state, on the targets `_set` takes."""
        targets = dependent.dependents() if hasattr(dependent, "dependents") else (dependent,)
        for target in targets:
            target.setVisible(visible)

    def evaluate(self):
        for rows, write in ((self.form(), self._set), (self.form(self.visibility), self._show)):
            for dependent, controllers, predicate in rows:
                values = {name: self._state(self.find(name)) for name in controllers}
                values["caps"] = self.caps
                write(self.find(dependent), bool(predicate(values)))

    # ---- load ---------------------------------------------------------------------------------

    def flush(self):
        if self._pending is not None:
            self.cancel()
            self.save()

    def load(self):
        self.flush()
        self.loading = True
        try:
            self.options = Options()
            self.options.read()
            for row in self.rows():
                self._load_row(row, self.options)
            self.evaluate()
        finally:
            if self._guard is not None:
                self.shell.scheduler.cancel(self._guard)
            self._guard = self.shell.scheduler.call_later(LOADING_MS, self._loaded)

    def _loaded(self):
        self._guard = None
        self.loading = False

    def show(self, attr, value):
        """The row of `attr` shows `value` and no apply is posted (a change the engine
        made: `Shell.options_changed`)."""
        loading, self.loading = self.loading, True
        try:
            for row in self.rows():
                if row.attr == attr and row.kind != "custom":
                    self._show_row(row, value)
        finally:
            self.loading = loading

    def _load_row(self, row, options):
        if row.kind == "custom":
            row.load(self, options)
        else:
            self._show_row(row, getattr(options, row.attr))

    def _show_row(self, row, value):
        if row.kind == "check":
            self.find(row.ids[0]).setChecked(bool(value))
        elif row.kind == "combo":
            combo = self.find(row.ids[0])
            index = combo.findData(value)
            combo.setCurrentIndex(0 if index < 0 and row.first else index)
        elif row.kind == "part":
            self.find(row.ids[0]).load(value)
        elif row.kind == "value":
            widget, shown = self.find(row.ids[0]), value * row.scale
            # a `QDoubleSpinBox` (it has `decimals`) holds a `float`
            widget.setValue(float(shown) if hasattr(widget, "decimals") else round(shown))
        elif row.kind == "text":
            self.find(row.ids[0]).setText(str(value))
        elif row.kind == "time":
            text, unit = self.find(row.ids[0]), self.find(row.ids[1])
            seconds = max(int(value), TIME_SHOWN_MIN)
            index = unit.count() - 1
            while index > 0 and unit.itemData(index) > seconds:
                index -= 1
            text.setText(str(seconds // unit.itemData(index)))
            unit.setCurrentIndex(index)

    # ---- save ---------------------------------------------------------------------------------

    def _save_row(self, row, options):
        if row.kind == "custom":
            if row.save is not None:
                row.save(self, options)
        elif row.kind == "check":
            setattr(options, row.attr, self.find(row.ids[0]).isChecked())
        elif row.kind == "combo":
            combo = self.find(row.ids[0])
            if combo.currentIndex() >= 0:
                setattr(options, row.attr, combo.currentData())
        elif row.kind == "part":
            part = self.find(row.ids[0])
            setattr(options, row.attr, part.save(getattr(options, row.attr)))
        elif row.kind == "value":
            held = self.find(row.ids[0]).value()
            whole = row.scale == 1 and not isinstance(held, float)
            setattr(options, row.attr, int(held) if whole else held / row.scale)
        elif row.kind == "text":
            setattr(options, row.attr, self.find(row.ids[0]).text())
        elif row.kind == "time":
            seconds = self._seconds(row)
            if seconds is None:
                logger.warning("preferences: could not read the interval %r of %s; the "
                               "option keeps its value", self.find(row.ids[0]).text(), row.attr)
                return
            setattr(options, row.attr, max(seconds, row.minimum))

    def _seconds(self, row):
        text, unit = self.find(row.ids[0]), self.find(row.ids[1])
        try:
            return int(text.text()) * unit.currentData()
        except (TypeError, ValueError):
            return None

    def held(self, attr):
        """The value the widgets of the `check` or `time` row of `attr` hold now; None for
        a time whose text is no number."""
        row = [r for r in self.rows() if r.attr == attr and r.kind in ("check", "time")][0]
        return self.find(row.ids[0]).isChecked() if row.kind == "check" else self._seconds(row)

    def write(self, attr, value):
        """One option no row binds, written now (the Wallhaven key of the add dialog):
        a fresh `Options()` read, the option set, `write()`, then
        `facade.reload_config()` when `facade.running`. A pending apply stays posted."""
        facade = self.shell.facade
        try:
            options = Options()
            options.read()
            setattr(options, attr, value)
            options.write()
            if facade.running:
                facade.reload_config()
        except Exception:
            logger.exception("Error while writing the option %s", attr)
            if facade.running:
                self.shell.alert("Oops", "An error occurred while saving preferences.\n"
                                 "Please run with the -v flag and try again.", True)

    def save(self):
        self._pending = None
        facade = self.shell.facade
        try:
            options = Options()
            options.read()
            for row in self.rows():
                self._save_row(row, options)
            self.options = options
            options.write()
            if facade.running:
                facade.reload_config()
                for row in self.rows():
                    if row.after is not None:
                        row.after(self, options)
        except Exception:
            logger.exception("Error while applying preferences")
            if facade.running:
                self.shell.alert("Oops", "An error occurred while saving preferences.\n"
                                 "Please run with the -v flag and try again.", True)

    # ---- timing -------------------------------------------------------------------------------

    def changed(self, row):
        self.post(SLOW_MS if row.apply == "slow" else FAST_MS)

    def post(self, delay_ms):
        if self.loading or self._closed:
            return
        self.cancel()
        self._pending = self.shell.scheduler.call_later(delay_ms, self.save)

    def cancel(self):
        if self._pending is not None:
            self.shell.scheduler.cancel(self._pending)
            self._pending = None

    def close(self):
        """Drop the pending apply and the load guard: no handle of the binder stays posted,
        and `post` posts none from here on (a `FocusOut` at the hide that follows)."""
        self._closed = True
        self.cancel()
        if self._guard is not None:
            self.shell.scheduler.cancel(self._guard)
            self._guard = None
