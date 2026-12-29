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

"""PFR-01: round trip of the Wallpaper bindings (upstream
`variety/PreferencesVarietyDialog.py:141-145` load, `:1088-1089` filters written in place).
The interface is in `tests/qt/_prefs.py`. Per binding: a value that is not the default is
set on the control of the built dialog, the apply runs 100 ms later on the
`ManualScheduler`, and a fresh `Options` read of `<tmp_path>/profile/variety.conf` holds
it. The rows read are the rows of `bindings.TABLE` on the tab `effects_box`.
"""

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

KINDS = {"wallpaper_auto_rotate": "check", "wallpaper_display_mode": "combo",
         "filters": "part"}


@pytest.mark.parametrize("case", ["wallpaper_auto_rotate", "wallpaper_display_mode", "filters",
                                  "load"])
def test_pfr01_round_trip_wallpaper(case, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01. The table binds `wallpaper_auto_rotate` (`check`),
    `wallpaper_display_mode` (`combo`) and `filters` (`part`) on `effects_box`, each
    `fast`. [wallpaper_auto_rotate] default True, unchecked → False in the file.
    [wallpaper_display_mode] default `os`, the item `zoom` chosen → `zoom`. [filters] every
    flag False by default, `filter_Grayscale` checked → that entry's flag True and no
    other. One `write` and one `reload_config` each. [load] a file with False, `zoom` and
    the Grayscale flag set → the three controls show it after `reload()`, with no
    `write`."""
    from PySide6.QtWidgets import QCheckBox, QComboBox

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    try:
        dialog, clock = rig.prefs, rig.scheduler
        rows = {attr: row for attr, row in _prefs.bound(bindings.TABLE).items()
                if row.tab == "effects_box"}
        assert {attr: row.kind for attr, row in rows.items()} == KINDS, rows
        assert {row.apply for row in rows.values()} == {"fast"}
        rotate = _dialogs.child(dialog, "wallpaper_auto_rotate", QCheckBox)
        mode = _dialogs.child(dialog, "wallpaper_display_mode", QComboBox)
        gray = _dialogs.child(dialog, "filter_Grayscale", QCheckBox)
        start = _prefs.file_options()
        assert (start.wallpaper_auto_rotate, start.wallpaper_display_mode) == (True, "os")
        assert [f[0] for f in start.filters] == [False] * len(start.filters)
        assert (rotate.isChecked(), mode.currentData(), gray.isChecked()) == (True, "os", False)
        writes = _prefs.count_writes(monkeypatch)
        if case == "load":
            for f in start.filters:
                f[0] = f[1] == "Grayscale"
            start.wallpaper_auto_rotate, start.wallpaper_display_mode = False, "zoom"
            start.write()
            del writes[:]
            dialog.reload()
            gray = _dialogs.child(dialog, "filter_Grayscale", QCheckBox)
            assert (rotate.isChecked(), mode.currentData(), gray.isChecked()) == (
                False, "zoom", True)
            clock.advance(5000)
            assert (len(writes), _prefs.calls(rig, "reload_config")) == (0, 0)
            return
        clock.advance(bindings.LOADING_MS)
        if case == "wallpaper_auto_rotate":
            rotate.setChecked(False)
        elif case == "wallpaper_display_mode":
            # the `combo` driver of `_prefs.DRIVERS`: the table's one
            # `combo` row; it takes the first item that is not the start value
            assert _prefs.DRIVERS["combo"](dialog, rows[case], "os") == "zoom"
            assert mode.currentData() == "zoom"
        else:
            gray.setChecked(True)
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0
        clock.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
        now = _prefs.file_options()
        got = (now.wallpaper_auto_rotate, now.wallpaper_display_mode,
               sorted(f[1] for f in now.filters if f[0]))
        want = {"wallpaper_auto_rotate": (False, "os", []),
                "wallpaper_display_mode": (True, "zoom", []),
                "filters": (True, "os", ["Grayscale"])}[case]
        assert got == want, got
    finally:
        rig.close()


# ---- PFR-01, General (interface in `tests/qt/test_prefs_general.py`) ----------------------------
# Seven cases. The `sources` round trip is `test_pfr01_round_trip_sources`.

GENERAL_KINDS = {"change_enabled": "check", "change_on_start": "check",
                 "internet_enabled": "check", "change_interval": "time",
                 "favorites_folder": "part", "text_size_system": "check"}


@pytest.mark.parametrize("case", ["change_enabled", "change_interval", "change_on_start",
                                  "internet_enabled", "favorites_folder", "text_size_system",
                                  "text_size_percent"])
def test_pfr01_round_trip_general(case, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 General (upstream `variety/PreferencesVarietyDialog.py:135-140`,
    `:956-968`). The table binds the six attributes of `GENERAL_KINDS` and
    `text_size_percent` on `general_tab_box`; `change_interval` is `slow`, the others
    `fast`; the two text size rows have the source `added`. Per case: the default of a new
    profile shows on the control, a value that is not the default is set, and after the
    row's delay a fresh `Options` read holds it, with one `write` and one `reload_config`.
    [change_interval] "2" and hours → 7200 after 1,000 ms. [favorites_folder] a folder
    under `tmp_path` set on the chooser of the row. [text_size_percent] the box unchecked
    and the slider at 150 → False and 150."""
    import os

    from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QSlider

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    try:
        dialog, clock = rig.prefs, rig.scheduler
        # the rows of this node's own attributes; `sources` has its own node
        rows = {attr: row for attr, row in _prefs.bound(bindings.TABLE).items()
                if attr in GENERAL_KINDS or attr == "text_size_percent"}
        assert {attr: row.kind for attr, row in rows.items()
                if attr != "text_size_percent"} == GENERAL_KINDS, rows
        assert "text_size_percent" in rows
        assert {row.tab for row in rows.values()} == {"general_tab_box"}, rows
        assert {attr: row.apply for attr, row in rows.items()} == dict(
            {attr: "fast" for attr in rows}, change_interval="slow")
        assert {attr for attr, row in rows.items() if row.source == "added"} == {
            "text_size_system", "text_size_percent"}
        start = _prefs.file_options()
        assert (start.change_enabled, start.change_interval, start.change_on_start,
                start.internet_enabled, start.text_size_system, start.text_size_percent) == (
                    True, 300, False, True, True, 100)
        clock.advance(bindings.LOADING_MS)
        writes = _prefs.count_writes(monkeypatch)
        delay, want = bindings.FAST_MS, None
        if case in ("change_enabled", "change_on_start", "internet_enabled",
                    "text_size_system"):
            box = _dialogs.child(dialog, case, QCheckBox)
            assert box.isChecked() is getattr(start, case)
            box.setChecked(not box.isChecked())
            want = not getattr(start, case)
        elif case == "change_interval":
            text = _dialogs.child(dialog, "change_interval_text", QLineEdit)
            unit = _dialogs.child(dialog, "change_interval_time_unit", QComboBox)
            assert (text.text(), unit.currentData()) == ("5", 60)
            unit.setCurrentIndex(unit.findData(3600))
            text.setText("2")
            delay, want = bindings.SLOW_MS, 7200
        elif case == "favorites_folder":
            folder = tmp_path / "my favorites"
            folder.mkdir()
            chooser = dialog.find(rows[case].ids[0])
            shown = os.path.expanduser(start.favorites_folder)
            assert os.path.normcase(chooser.get_folder()) == os.path.normcase(
                os.path.normpath(shown))
            chooser.set_folder(str(folder))
            chooser.on_change()
            want = str(folder)
        else:
            slider = _dialogs.child(dialog, "text_size_percent", QSlider)
            _dialogs.child(dialog, "text_size_system", QCheckBox).setChecked(False)
            slider.setValue(150)
            want = 150
        clock.advance(delay - 1)
        assert len(writes) == 0
        clock.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
        got = getattr(_prefs.file_options(), case)
        if case == "favorites_folder":
            got, want = (os.path.normcase(os.path.normpath(os.path.expanduser(p)))
                         for p in (got, want))
        assert got == want, (got, want)
        if case == "text_size_percent":
            assert _prefs.file_options().text_size_system is False
    finally:
        rig.close()


# ---- PFR-01, `sources` (interface in `tests/qt/test_prefs_sources.py`) --------------------------


def test_pfr01_round_trip_sources(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 `sources` (upstream `variety/PreferencesVarietyDialog.py:289-295`,
    `:966-976`). The table binds `sources` on `general_tab_box` with one `part`, `fast`
    row, and `general_tab_box` is in `DONE_TABS` or
    in `_prefs.OPEN_TABS`. The table shows the file's rows. One row
    toggled → one write at 100 ms and the flag in the file; one row added through
    `add_sources` → a second write and the row in the file, after the rows the table held;
    one row removed through the remove menu → a third write and the row gone. After each
    write a fresh `Options` read equals the table's rows in order, a `Texts.SOURCES` type
    with its untranslated text, followed by the entry of the unsupported type; one
    `reload_config` per write."""
    import os

    from variety import Texts
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    fx = _prefs.source_fixture(monkeypatch, tmp_path / "fixture")
    rig = _prefs.rig(tmp_path / "profile", conf=fx.conf, scheduler=ManualScheduler())
    try:
        dialog, clock = rig.prefs, rig.scheduler
        rows = {attr: row for attr, row in _prefs.bound(bindings.TABLE).items()
                if attr == "sources"}
        assert [(row.tab, row.kind, row.apply, row.source) for row in rows.values()] == [
            ("general_tab_box", "part", "fast", "options")], rows
        assert "general_tab_box" in bindings.DONE_TABS + _prefs.OPEN_TABS, bindings.DONE_TABS
        view = _prefs.sources_view(dialog)
        start = [list(s) for s in _prefs.file_options().sources]
        assert len(start) == 8 and start[6] == [True, "gone_type", "kept"], start

        def want():
            shown = [[enabled, kind, Texts.SOURCES[kind][0] if kind in Texts.SOURCES else text]
                     for enabled, kind, text in _prefs.table_rows(view)]
            return shown + [[True, "gone_type", "kept"]]

        assert sorted(map(repr, want())) == sorted(map(repr, start))
        clock.advance(bindings.LOADING_MS)
        writes = _prefs.count_writes(monkeypatch)

        def applied(count):
            clock.advance(bindings.FAST_MS - 1)
            assert len(writes) == count - 1, len(writes)
            clock.advance(1)
            assert (len(writes), _prefs.calls(rig, "reload_config")) == (count, count)
            got = [list(s) for s in _prefs.file_options().sources]
            assert got == want(), got
            return got

        _prefs.set_row_enabled(view, "folder_b", True)
        got = applied(1)
        assert [True, "folder", fx.locations["folder_b"]] in got
        new = tmp_path / "fixture" / "walls new"
        new.mkdir()
        assert dialog.add_sources("folder", [str(new)]) == 1
        got = applied(2)
        assert got[7] == [True, "folder", os.path.normpath(str(new))] and len(got) == 9, got
        _prefs.select_rows(view, ["folder_a"])
        _prefs.finder(dialog)("remove_menu_keep_files").trigger()
        got = applied(3)
        assert len(got) == 8 and [s for s in got if s[2] == fx.locations["folder_a"]] == []
    finally:
        rig.close()


# ---- PFR-01, Clock and Quotes ----------------------------------------------------------------------
# One driver per kind (`_prefs.DRIVERS`) over the `TABLE` rows of the tab, against the hand
# list of the tab's attributes below (upstream `variety/PreferencesVarietyDialog.py:212-234`
# load, `:1063-1086` apply). Interface: `tests/qt/test_prefs_quotes.py`,
# `tests/qt/test_font_control.py`.

CLOCK_KINDS = {"clock_enabled": "check", "clock_font": "part", "clock_date_font": "part"}
QUOTES_KINDS = {
    "quotes_enabled": "check", "quotes_change_enabled": "check",
    "quotes_change_interval": "time", "quotes_text_color": "part", "quotes_font": "part",
    "quotes_text_shadow": "check", "quotes_bg_color": "part", "quotes_bg_opacity": "value",
    "quotes_hpos": "value", "quotes_width": "value", "quotes_vpos": "value",
    "quotes_authors": "text", "quotes_tags": "text", "quotes_disabled_sources": "part"}
SLOW_KINDS = ("time", "text")
# the defaults of a new profile (`variety/Options.py:734-752`)
DEFAULTS_73 = {
    "clock_enabled": False, "clock_font": "Serif 70", "clock_date_font": "Serif 30",
    "quotes_enabled": False, "quotes_change_enabled": False, "quotes_change_interval": 300,
    "quotes_text_color": [255, 255, 255], "quotes_font": "Serif 30",
    "quotes_text_shadow": False, "quotes_bg_color": [80, 80, 80], "quotes_bg_opacity": 55,
    "quotes_hpos": 100, "quotes_width": 70, "quotes_vpos": 40, "quotes_authors": "",
    "quotes_tags": "", "quotes_disabled_sources": []}


def _round_trip_73(tab, kinds, attr, tmp_path, monkeypatch):
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler())
    try:
        _prefs.quote_fixture(rig)
        dialog, clock = rig.prefs, rig.scheduler
        assert tab in bindings.DONE_TABS, bindings.DONE_TABS
        rows = {a: row for a, row in _prefs.bound(bindings.TABLE).items() if row.tab == tab}
        assert {a: row.kind for a, row in rows.items()} == kinds, rows
        assert {a: row.apply for a, row in rows.items()} == {
            a: "slow" if kind in SLOW_KINDS else "fast" for a, kind in kinds.items()}
        assert {row.source for row in rows.values()} == {"options"}
        if "quotes_change_interval" in rows:  # upstream `get_quotes_change_interval`, `:586-592`
            assert rows["quotes_change_interval"].minimum == 10
        row = rows[attr]
        start = getattr(_prefs.file_options(), attr)
        assert _prefs.plain(start) == DEFAULTS_73[attr], (attr, start)
        clock.advance(bindings.LOADING_MS)
        writes = _prefs.count_writes(monkeypatch)
        want = _prefs.DRIVERS[row.kind](dialog, row, start)
        assert _prefs.plain(want) != _prefs.plain(start), (attr, want)
        delay = bindings.SLOW_MS if row.apply == "slow" else bindings.FAST_MS
        clock.advance(delay - 1)
        assert len(writes) == 0
        clock.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
        got = getattr(_prefs.file_options(), attr)
        assert _prefs.plain(got) == _prefs.plain(want), (attr, got, want)
        if isinstance(want, int) and not isinstance(want, bool):
            assert type(got) is int, (attr, got)
    finally:
        rig.close()


@pytest.mark.parametrize("attr", sorted(CLOCK_KINDS))
def test_pfr01_round_trip_clock(attr, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 Clock. `clock_box` is in `DONE_TABS` and the `TABLE` rows of
    the tab are the three of `CLOCK_KINDS` (`clock_enabled` a `check`, the two fonts `part`
    rows on a `FontControl`), each `fast`, source `options`. Per option: the default of a
    new profile shows on the row's widgets, the driver of the row's kind sets another
    value, 0 `write` one millisecond before the row's delay, one `write` and one
    `reload_config` at it, and a fresh `Options` read holds the value."""
    _round_trip_73("clock_box", CLOCK_KINDS, attr, tmp_path, monkeypatch)


@pytest.mark.parametrize("attr", sorted(QUOTES_KINDS))
def test_pfr01_round_trip_quotes(attr, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 Quotes. `quotes_box` is in `DONE_TABS` and the `TABLE` rows
    of the tab are the 14 of `QUOTES_KINDS`: four `check`, one `time` (minimum 10 s), four
    `value`, two `text`, and four `part` rows (the two color buttons, the font control and
    the quote source grid, loaded from the `QuoteJumble` of `_prefs.quote_fixture`). The
    `time` and `text` rows are `slow`, the others `fast`. Per option: the criterion of
    PFR-01 Clock; a `value` option is an `int` in the file."""
    _round_trip_73("quotes_box", QUOTES_KINDS, attr, tmp_path, monkeypatch)


# ---- PFR-01, Slideshow and Downloading ------------------------------------------------------------
# The hand lists of the two tabs (upstream `variety/PreferencesVarietyDialog.py:147-150`,
# `:236-287` load, `:981-988`, `:1091-1130` apply). `check`, `combo` and `value` rows go
# through `_prefs.DRIVERS`; the two folder parts, the monitor combo and the hosts edit have
# the drivers below. Interface: `tests/qt/_prefs.py` (8.1), `tests/qt/test_prefs_slideshow.py`,
# `tests/qt/test_prefs_downloading.py`.

SLIDESHOW_KINDS = {
    "slideshow_sources_enabled": "check", "slideshow_favorites_enabled": "check",
    "slideshow_downloads_enabled": "check", "slideshow_custom_enabled": "check",
    "slideshow_custom_folder": "part", "slideshow_sort_order": "combo",
    "slideshow_monitor": "custom", "slideshow_mode": "combo", "slideshow_seconds": "value",
    "slideshow_fade": "value", "slideshow_zoom": "value", "slideshow_pan": "value"}
DOWNLOADING_KINDS = {"fetched_folder": "part", "clipboard_enabled": "check",
                     "clipboard_use_whitelist": "check", "clipboard_hosts": "custom"}
SCALES_81 = {"slideshow_seconds": 1, "slideshow_fade": 100, "slideshow_zoom": 100,
             "slideshow_pan": 100}
# the defaults of a new profile (`variety/Options.py:697-700`, `:760-771`); a folder is
# compared with the path the default names
DEFAULTS_81 = {
    "slideshow_sources_enabled": True, "slideshow_favorites_enabled": True,
    "slideshow_downloads_enabled": False, "slideshow_custom_enabled": False,
    "slideshow_sort_order": "Random", "slideshow_monitor": "All",
    "slideshow_mode": "Fullscreen", "slideshow_seconds": 6, "slideshow_fade": 0.4,
    "slideshow_zoom": 0.2, "slideshow_pan": 0.05, "clipboard_enabled": False,
    "clipboard_use_whitelist": True,
    "clipboard_hosts": ["wallhaven.cc", "ns223506.ovh.net", "wallpapers.net", "imgur.com",
                        "deviantart.com", "interfacelift.com", "vladstudio.com"]}
FOLDERS_81 = {"slideshow_custom_folder": "slideshow_custom_chooser",
              "fetched_folder": "fetched_folder_chooser"}


def _round_trip_81(tab, kinds, attr, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QComboBox, QPlainTextEdit

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    assert tab in bindings.DONE_TABS, bindings.DONE_TABS
    if tab == "slideshow_box":
        _prefs.screens_fixture(monkeypatch)
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        dialog, clock = rig.prefs, rig.scheduler
        rows = {a: row for a, row in _prefs.bound(bindings.TABLE).items() if row.tab == tab}
        assert {a: row.kind for a, row in rows.items()} == kinds, rows
        assert {row.apply for row in rows.values()} == {"fast"}
        assert {row.source for row in rows.values()} == {"options"}
        assert {row.needs for row in rows.values()} == {
            "slideshow" if tab == "slideshow_box" else None}
        assert {a: row.scale for a, row in rows.items() if row.kind == "value"} == {
            a: scale for a, scale in SCALES_81.items() if a in rows}
        row = rows[attr]
        start = getattr(_prefs.file_options(), attr)
        clock.advance(bindings.LOADING_MS)
        writes = _prefs.count_writes(monkeypatch)
        if attr in FOLDERS_81:
            assert row.ids == (FOLDERS_81[attr],), row.ids
            chooser = dialog.find(row.ids[0])
            assert chooser is dialog.parts[row.ids[0]]
            assert _prefs.same_folder(chooser.get_folder(), start), (chooser.get_folder(), start)
            want = tmp_path / "picked folder"
            want.mkdir()
            chooser.set_folder(str(want))
            chooser.on_change()
        elif attr == "slideshow_monitor":
            combo = _dialogs.child(dialog, "slideshow_monitor", QComboBox)
            assert (start, combo.currentIndex()) == (DEFAULTS_81[attr], 0)
            assert [combo.itemText(i) for i in range(combo.count())] == _prefs.MONITOR_ITEMS
            combo.setCurrentIndex(2)
            want = "2"  # the `int` 2 as `Options.read` gives it back (`variety/Options.py:510`)
        elif attr == "clipboard_hosts":
            edit = _dialogs.child(dialog, "clipboard_hosts", QPlainTextEdit)
            assert start == DEFAULTS_81[attr], start
            assert edit.toPlainText() == "\n".join(start), edit.toPlainText()
            edit.setPlainText("a.com, c.net\nd.org")
            clock.advance(5000)
            assert len(writes) == 0  # the text alone posts no apply (`.ui:2890`)
            _prefs.focus_out(edit)
            want = ["a.com", "c.net", "d.org"]
        else:
            assert _prefs.plain(start) == DEFAULTS_81[attr], (attr, start)
            want = _prefs.DRIVERS[row.kind](dialog, row, start)
            assert want != start, (attr, want)
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0
        clock.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
        if attr == "slideshow_custom_folder":
            # `Options.read` tests `os.path.isdir` on the collapsed text (`Options.py:489`)
            got = _prefs.raw_option(rig.conf, attr)
            assert len(got) == 1 and _prefs.same_folder(got[0], want), (got, want)
            return
        got = getattr(_prefs.file_options(), attr)
        if attr in FOLDERS_81:
            assert _prefs.same_folder(got, want), (got, want)
            return
        assert got == want, (attr, got, want)
        if attr == "slideshow_monitor":
            held = dialog.binder.options.slideshow_monitor
            assert held == 2 and type(held) is int, held
        if row.kind == "value":
            assert type(got) is float and type(getattr(dialog.binder.options, attr)) is float
    finally:
        rig.close()


@pytest.mark.parametrize("attr", sorted(SLIDESHOW_KINDS))
def test_pfr01_round_trip_slideshow(attr, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 Slideshow, on a rig with the slideshow capability and the
    two screens of `_prefs.SCREENS`. `slideshow_box` is in `DONE_TABS` and the `TABLE` rows
    of the tab are the 12 of `SLIDESHOW_KINDS`: four `check`, one `part` (the folder
    chooser), two `combo`, one `custom` (the monitor), four `value` (`slideshow_seconds`
    with `scale` 1, the three sliders with 100); each `fast`, source `options`,
    `needs="slideshow"`. Per option: the default of a new profile shows, the driver sets
    another value, 0 `write` one millisecond before 100 ms, one `write` and one
    `reload_config` at it, and a fresh `Options` read holds the value; a `value` option is
    a `float`; `slideshow_monitor` at index 2 is the `int` 2 on the options written;
    `slideshow_custom_folder` is read from the file's text."""
    _round_trip_81("slideshow_box", SLIDESHOW_KINDS, attr, tmp_path, monkeypatch)


@pytest.mark.parametrize("attr", sorted(DOWNLOADING_KINDS))
def test_pfr01_round_trip_downloading(attr, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 Downloading. `fetch_box` is in `DONE_TABS` and the `TABLE`
    rows of the tab are the four of `DOWNLOADING_KINDS`: `fetched_folder` (`part`), two
    `check`, `clipboard_hosts` (`custom`); each `fast`, source `options`, `needs` None.
    The criterion of PFR-01 Slideshow per option; `clipboard_hosts`: the seven default
    hosts show one a line, a new text posts no apply, `FocusOut` posts it, and the file
    holds `Util.split` of the text."""
    _round_trip_81("fetch_box", DOWNLOADING_KINDS, attr, tmp_path, monkeypatch)


# ---- PFR-01, Filtering and Customize --------------------------------------------------------------
# The hand lists of the two tabs (upstream `variety/PreferencesVarietyDialog.py:152-211`
# load, `:990-1060` apply). `check`, `combo` and `text` rows go through `_prefs.DRIVERS`;
# `min_size`, `desired_color` and the three `custom` rows of Customize have the drivers
# below. Interface: `tests/qt/_prefs.py`, `tests/qt/test_prefs_filtering.py`,
# `tests/qt/test_prefs_customize.py`.

FILTERING_KINDS = {
    "use_landscape_enabled": "check", "min_size_enabled": "check", "min_size": "custom",
    "lightness_enabled": "check", "lightness_mode": "combo", "desired_color_enabled": "check",
    "desired_color": "part", "min_rating_enabled": "check", "min_rating": "combo",
    "name_regex_enabled": "check", "name_regex": "text"}
CUSTOMIZE_KINDS = {"icon": "custom", "favorites_operations": "custom",
                   "change_lock_screen": "check", "copyto_enabled": "check",
                   "copyto_folder": "custom"}
# option -> the first id of its row, where it is not the option's name
IDS_82 = {"use_landscape_enabled": "landscape_enabled", "lightness_mode": "lightness",
          "change_lock_screen": "change_lock_screen_box",
          "copyto_folder": "copyto_folder_chooser"}
# the defaults of a new profile (`variety/Options.py:675`, `:688-692`, `:704`, `:711-721`,
# `:731-732`)
DEFAULTS_82 = {
    "use_landscape_enabled": True, "min_size_enabled": False, "min_size": 80,
    "lightness_enabled": False, "lightness_mode": 0, "desired_color_enabled": False,
    "desired_color": None, "min_rating_enabled": False, "min_rating": 4,
    "name_regex_enabled": False, "name_regex": ".*", "icon": "Light",
    "favorites_operations": [["Downloaded", "Copy"], ["Fetched", "Move"], ["Others", "Copy"]],
    "change_lock_screen": False, "copyto_enabled": False, "copyto_folder": "Default"}


def _round_trip_82(tab, kinds, attr, tmp_path, monkeypatch):
    import os

    from PySide6.QtWidgets import QComboBox

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    assert tab in bindings.DONE_TABS, bindings.DONE_TABS
    if tab == "customize_box":
        _prefs.copyto_fixture(monkeypatch)
    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), lock_screen=True)
    try:
        os.makedirs(rig.copyto_default, exist_ok=True)
        dialog, clock = rig.prefs, rig.scheduler
        rows = {a: row for a, row in _prefs.bound(bindings.TABLE).items() if row.tab == tab}
        assert {a: row.kind for a, row in rows.items()} == kinds, rows
        assert {row.apply for row in rows.values()} == {"fast"}
        assert {(row.source, row.needs, row.scale) for row in rows.values()} == {
            ("options", None, 1)}
        assert {a: row.ids[0] for a, row in rows.items()} == {
            a: IDS_82.get(a, a) for a in kinds}
        row = rows[attr]
        start = getattr(_prefs.file_options(), attr)
        assert _prefs.plain(start) == DEFAULTS_82[attr], (attr, start)
        clock.advance(bindings.LOADING_MS)
        writes = _prefs.count_writes(monkeypatch)

        def applied(count):
            clock.advance(bindings.FAST_MS - 1)
            assert len(writes) == count - 1, len(writes)
            clock.advance(1)
            assert (len(writes), _prefs.calls(rig, "reload_config")) == (count, count)

        if attr == "min_size":
            combo = _dialogs.child(dialog, "min_size", QComboBox)
            assert combo.currentText() == str(start), combo.currentText()
            combo.setCurrentIndex(2)
            want = 100
        elif attr == "desired_color":
            part = dialog.find("desired_color")
            assert tuple(part.value) == (160, 160, 160), part.value
            part.load((10, 200, 30))
            part.on_change()
            want = [10, 200, 30]
        elif attr == "icon":
            combo = _dialogs.child(dialog, "icon", QComboBox)
            assert (combo.count(), combo.currentIndex()) == (9, 0)
            combo.setCurrentIndex(1)
            want = "Dark"
        elif attr == "favorites_operations":
            combo = _dialogs.child(dialog, "favorites_operations", QComboBox)
            assert (combo.count(), combo.currentIndex()) == (4, 3)
            combo.setCurrentIndex(1)
            want = [["/", "Move"]]
        elif attr == "copyto_folder":
            chooser = dialog.find("folder_chooser_copyto")
            assert chooser is dialog.parts["copyto_folder_chooser"]
            assert _prefs.same_folder(chooser.get_folder(), rig.copyto_default)
            want = tmp_path / "copy here"
            want.mkdir()
            chooser.set_folder(str(want))
            chooser.on_change()
        else:
            want = _prefs.DRIVERS[row.kind](dialog, row, start)
            assert want != start, (attr, want)
        applied(1)
        got = getattr(_prefs.file_options(), attr)
        if attr == "copyto_folder":
            assert _prefs.same_folder(got, want), (got, want)
            # upstream `:1025-1029`: the default folder is written as `Default`
            chooser.set_folder(rig.copyto_default)
            chooser.on_change()
            applied(2)
            assert _prefs.raw_option(rig.conf, attr) == ["Default"]
            return
        assert _prefs.plain(got) == _prefs.plain(want), (attr, got, want)
        if isinstance(want, int) and not isinstance(want, bool):
            assert type(got) is int and type(getattr(dialog.binder.options, attr)) is int
    finally:
        rig.close()


@pytest.mark.parametrize("attr", sorted(FILTERING_KINDS))
def test_pfr01_round_trip_filtering(attr, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 Filtering. `filtering_box` is in `DONE_TABS` and the `TABLE`
    rows of the tab are the 11 of `FILTERING_KINDS`: six `check`, two `combo` whose item
    data is the option value (`lightness_mode` 0 and 1, `min_rating` 1 to 5), `min_size`
    (`custom`), `desired_color` (`part`, a `ColorControl`) and `name_regex` (`text`); each
    `fast`, source `options`, `needs` None; the first id of each row is the Glade id of
    its control (`IDS_82`). Per option: the default of a new profile shows, the driver sets
    another value, 0 `write` one millisecond before 100 ms, one `write` and one
    `reload_config` at it, and a fresh `Options` read holds the value; `min_size` and
    `min_rating` are `int`; `desired_color` starts at None with (160, 160, 160) shown."""
    _round_trip_82("filtering_box", FILTERING_KINDS, attr, tmp_path, monkeypatch)


@pytest.mark.parametrize("attr", sorted(CUSTOMIZE_KINDS))
def test_pfr01_round_trip_customize(attr, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 Customize, on a rig whose platform reports `lock_screen`
    True, with `customize.copyto_state` replaced. `customize_box` is in `DONE_TABS` and the
    `TABLE` rows of the tab are the five of `CUSTOMIZE_KINDS`: `icon`,
    `favorites_operations` and `copyto_folder` (`custom`), `change_lock_screen` and
    `copyto_enabled` (`check`). The criterion of PFR-01 Filtering per option: `icon` index
    1 writes `Dark`; `favorites_operations` starts at index 3 (the default list is no
    fixed entry) and index 1 writes `[["/", "Move"]]`; `copyto_folder` shows the engine's
    default folder, another folder is written as its path and the default folder as
    `Default`."""
    _round_trip_82("customize_box", CUSTOMIZE_KINDS, attr, tmp_path, monkeypatch)
