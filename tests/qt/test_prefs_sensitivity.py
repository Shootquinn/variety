"""PFS-01: sensitivity of the done Preferences tabs (TP-7.2a, `[7.2a1]`; TP-7.1c GM-05: the
`sensitivity` entries of `tests/qt/glade_manifest.json`, each with its case list). The
interface is in `tests/qt/_prefs.py`: `bindings.SENSITIVITY` holds `(dependent id,
controller ids, predicate)`, and `Binder.evaluate()` is the one function that sets a
dependent's enabled state, after every load and every change of a controller.
"""

import pytest

from tests.qt import _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

ENTRY = {"id": "dep", "kind": "widget", "controllers": {"ctl": [True, False]},
         "cases": [{"when": {"ctl": True}, "enabled": True},
                   {"when": {"ctl": False}, "enabled": False}]}


@pytest.mark.parametrize("case", ["done_tabs", "known_bad"])
def test_pfs01_sensitivity(case, tmp_path, watchdog):  # noqa: F811
    """PFS-01 (RED-B). [done_tabs] the manifest holds 23 `sensitivity` entries and each
    dependent id has a tab. The dependents of `SENSITIVITY` on the done tabs equal the
    dependents of the manifest entries on the done tabs (Wallpaper: 0 entries, so 0 rows),
    and no row names a dependent of another tab. With entries on a done tab, each case of
    each entry, driven on the built dialog, gives the dependent's `isEnabled()`.
    [known_bad] a fixture dialog with a check box `ctl` and a line edit `dep`, a fixture
    entry and a fixture row: both cases hold through `Binder.connect()` and `evaluate()`;
    with the row dropped the case `ctl` False names `dep`; a case whose controller state is
    no bool is named as having no driver."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    if case == "known_bad":
        from PySide6.QtWidgets import QCheckBox, QDialog, QLineEdit

        rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), dialog=False)
        try:
            top = QDialog()
            widgets = {"ctl": QCheckBox("Enable", top), "dep": QLineEdit(top)}
            rows = [("dep", ("ctl",), lambda values: values["ctl"])]
            binder = bindings.Binder(rig.shell, widgets.__getitem__, table=[], sensitivity=rows)
            binder.connect()
            binder.load()
            assert widgets["dep"].isEnabled() is False  # `evaluate()` after the load
            assert _prefs.sens_failures([ENTRY], widgets.__getitem__) == []
            for name in ("ctl", "dep"):
                widgets[name].deleteLater()
            widgets = {"ctl": QCheckBox("Enable", top), "dep": QLineEdit(top)}
            loose = bindings.Binder(rig.shell, widgets.__getitem__, table=[], sensitivity=[])
            loose.connect()
            loose.load()
            assert _prefs.sens_failures([ENTRY], widgets.__getitem__) == [
                "dep: enabled True with {'ctl': False}"]
            other = dict(ENTRY, cases=[{"when": {"ctl": "no_selection"}, "enabled": False}])
            assert _prefs.sens_failures([other], widgets.__getitem__) == [
                "dep: no driver for ctl='no_selection'"]
            top.deleteLater()
        finally:
            rig.close()
        return
    import json

    manifest = json.loads(_prefs.MANIFEST.read_text(encoding="utf-8"))
    assert len(manifest["sensitivity"]) == 23, len(manifest["sensitivity"])
    wanted = _prefs.sens_entries(bindings.DONE_TABS)
    everywhere = {s["id"] for s in manifest["sensitivity"]}
    held = {row[0] for row in bindings.SENSITIVITY}
    assert held == {s["id"] for s in wanted}, (sorted(held), sorted(s["id"] for s in wanted))
    assert held <= everywhere
    if "effects_box" in bindings.DONE_TABS:
        assert [s["id"] for s in _prefs.sens_entries(("effects_box",))] == []
    if not wanted:
        assert list(bindings.SENSITIVITY) == []
        return
    from PySide6.QtWidgets import QWidget

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        rig.scheduler.advance(bindings.LOADING_MS)

        def find(name):
            found = rig.prefs.findChildren(QWidget, name)
            assert len(found) == 1, (name, len(found))
            return found[0]

        assert _prefs.sens_failures(wanted, find) == []
    finally:
        rig.close()
