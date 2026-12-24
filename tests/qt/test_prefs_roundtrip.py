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
            mode.setCurrentIndex(mode.findData("zoom"))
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

