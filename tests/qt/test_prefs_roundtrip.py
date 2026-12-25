"""PFR-01: round trip of the Wallpaper bindings (TP-7.2a, `[7.2a2]`; gameplan Preferences
check; upstream `variety/PreferencesVarietyDialog.py:141-145` load, `:1088-1089` filters
written in place). The interface is in `tests/qt/_prefs.py`. Per binding: a value that is
not the default is set on the control of the built dialog, the apply runs 100 ms later on
the `ManualScheduler`, and a fresh `Options` read of `<tmp_path>/profile/variety.conf` holds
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
    """PFR-01 (RED-B). The table binds `wallpaper_auto_rotate` (`check`),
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
            # the `combo` driver of `_prefs.DRIVERS` (review S16 FIX-108): the table's one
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


# ---- PFR-01, General (TP-7.2b; interface in `tests/qt/test_prefs_general.py`) ------------------
# `[7.2b1]`: seven cases. The `sources` case joins at `[7.2b2]`.

GENERAL_KINDS = {"change_enabled": "check", "change_on_start": "check",
                 "internet_enabled": "check", "change_interval": "time",
                 "favorites_folder": "part", "text_size_system": "check"}


@pytest.mark.parametrize("case", ["change_enabled", "change_interval", "change_on_start",
                                  "internet_enabled", "favorites_folder", "text_size_system",
                                  "text_size_percent"])
def test_pfr01_round_trip_general(case, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 General (RED-B; upstream `variety/PreferencesVarietyDialog.py:135-140`,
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
        # the rows of this node's own attributes (review S14 FIX-79): `sources` joins the tab
        # at `[7.2b2]`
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


# ---- PFR-01, `sources` (TP-7.2b, `[7.2b2]`; interface in `tests/qt/test_prefs_sources.py`) -----


def test_pfr01_round_trip_sources(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 `sources` (RED-B; upstream `variety/PreferencesVarietyDialog.py:289-295`,
    `:966-976`). The table binds `sources` on `general_tab_box` with one `part`, `fast`
    row (review S14 FIX-79), and `general_tab_box` is in `DONE_TABS` or, until `[7.2b3]`,
    in `_prefs.OPEN_TABS` (FIX-77). The table shows the file's rows. One row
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


# ---- PFR-01, Clock (`[7.3a]`) and Quotes (`[7.3b]`) (TP-7.3; review S14 FIX-87; W2-SE2 N-9) ----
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
    """PFR-01 Clock (RED-B; `[7.3a]`). `clock_box` is in `DONE_TABS` and the `TABLE` rows of
    the tab are the three of `CLOCK_KINDS` (`clock_enabled` a `check`, the two fonts `part`
    rows on a `FontControl`), each `fast`, source `options`. Per option: the default of a
    new profile shows on the row's widgets, the driver of the row's kind sets another
    value, 0 `write` one millisecond before the row's delay, one `write` and one
    `reload_config` at it, and a fresh `Options` read holds the value."""
    _round_trip_73("clock_box", CLOCK_KINDS, attr, tmp_path, monkeypatch)


@pytest.mark.parametrize("attr", sorted(QUOTES_KINDS))
def test_pfr01_round_trip_quotes(attr, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 Quotes (RED-B; `[7.3b]`). `quotes_box` is in `DONE_TABS` and the `TABLE` rows
    of the tab are the 14 of `QUOTES_KINDS`: four `check`, one `time` (minimum 10 s), four
    `value`, two `text`, and four `part` rows (the two color buttons, the font control and
    the quote source grid, loaded from the `QuoteJumble` of `_prefs.quote_fixture`). The
    `time` and `text` rows are `slow`, the others `fast`. Per option: the criterion of
    PFR-01 Clock; a `value` option is an `int` in the file."""
    _round_trip_73("quotes_box", QUOTES_KINDS, attr, tmp_path, monkeypatch)
