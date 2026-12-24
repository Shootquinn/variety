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
         "filters": "custom"}


@pytest.mark.parametrize("case", ["wallpaper_auto_rotate", "wallpaper_display_mode", "filters",
                                  "load"])
def test_pfr01_round_trip_wallpaper(case, tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 (RED-B). The table binds `wallpaper_auto_rotate` (`check`),
    `wallpaper_display_mode` (`combo`) and `filters` (`custom`) on `effects_box`, each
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
