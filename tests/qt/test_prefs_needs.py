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

"""RN-01, PFR-01 [absent]: a row whose page a capability leaves out. The
capability rows of `test_prefs_bindings.py` and `test_prefs_roundtrip.py` stand here, so
that no file holds rows of both halves.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- `bindings.Row` takes `needs=None`: the name of a `variety.platform.base.Capabilities`
  field.
- `bindings.Binder(shell, find, table=None, sensitivity=None, caps=None)`: `caps` is the
  `Capabilities` the dialog read. `Binder.rows()` gives, in table order, the rows whose
  `needs` is None or names a true field of `caps`; with `caps` None every row. `connect`,
  `load`, `save`, `show`, `held` and `evaluate` read `rows()`: a skipped row's ids are never
  passed to `find`, and `save` leaves its option at the value of the fresh read.
- A `SENSITIVITY` row whose dependent or controller is an id of a skipped row is skipped
  by `connect` and `evaluate`.
"""

import logging
import os

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

CONF = "slideshow_favorites_enabled = False\nwallpaper_auto_rotate = False\n"
SKIPPED_IDS = ("check_s",)


class Fixture:
    """A `QDialog` with two check boxes and two line edits, a table of two `check` rows
    (`check_s` with `needs="slideshow"`), a `find` that records each id asked, and a
    `Binder` built with `caps`."""

    def __init__(self, rig, slideshow, sensitivity=(), caps=True):
        from PySide6.QtWidgets import QCheckBox, QDialog, QLineEdit, QVBoxLayout

        from variety.platform.base import Capabilities
        from variety.qt.preferences import bindings

        self.top = QDialog()
        layout = QVBoxLayout(self.top)
        self.widgets = {"check_a": QCheckBox("Rotate", self.top),
                        "check_s": QCheckBox("Favorites", self.top),
                        "dep_a": QLineEdit(self.top), "dep_s": QLineEdit(self.top)}
        for widget in self.widgets.values():
            layout.addWidget(widget)
        self.asked = []
        self.rows = [
            bindings.Row("wallpaper_auto_rotate", ("check_a",), "fixture", "check"),
            bindings.Row("slideshow_favorites_enabled", ("check_s",), "fixture", "check",
                         needs="slideshow")]
        held = Capabilities(lock_screen=False, slideshow=slideshow, fortune=False, trash=True)
        self.binder = bindings.Binder(rig.shell, self.find, table=self.rows,
                                      sensitivity=list(sensitivity),
                                      caps=held if caps else None)
        self.binder.connect()

    def find(self, name):
        self.asked.append(name)
        return self.widgets[name]

    def close(self):
        self.binder.close()
        self.top.close()
        self.top.deleteLater()


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    from variety.core.scheduler import ManualScheduler

    made = []

    def _make(**kwargs):
        rig = _prefs.rig(tmp_path / "profile", conf=CONF, scheduler=ManualScheduler(),
                         dialog=False)
        fx = Fixture(rig, **kwargs)
        made.append((rig, fx))
        return rig, fx

    yield _make
    for rig, fx in made:
        fx.close()
        rig.close()


@pytest.mark.parametrize("case", ["skipped", "active", "form"])
def test_rn01_row_needs(case, make, monkeypatch):
    """RN-01 (`variety/qt/preferences/bindings.py:139-151`, `:300-343`,
    `:467-486`). The file holds False for `wallpaper_auto_rotate` and
    `slideshow_favorites_enabled` (both default True). [skipped] `caps.slideshow` False:
    `rows()` is the first row alone; after `connect`, `load`, `show` of the skipped
    option, `evaluate` and `save`, `find` was never asked for `check_s`; a toggle of
    `check_s` posts no apply; `save` writes True for the active row and leaves the skipped
    option False in the file. [active] `caps.slideshow` True: `rows()` is both rows, the
    load unchecks `check_s`, a toggle posts the apply and the file holds True; with `caps`
    None `rows()` is both rows too. [form] three form rows: `dep_a` on `check_a`, `dep_s`
    on `check_s` (its controller belongs to the skipped row) and `check_s` on `check_a`
    (its dependent does). With `caps.slideshow` False the first runs and the two others
    leave their dependents enabled and ask `find` for neither `check_s` nor `dep_s`; with
    True all three run."""
    from variety.qt.preferences import bindings

    form = [("dep_a", ("check_a",), lambda v: v["check_a"]),
            ("dep_s", ("check_s",), lambda v: v["check_s"]),
            ("check_s", ("check_a",), lambda v: v["check_a"])]
    writes = _prefs.count_writes(monkeypatch)
    if case == "skipped":
        rig, fx = make(slideshow=False)
        binder, clock = fx.binder, rig.scheduler
        assert binder.rows() == fx.rows[:1], binder.rows()
        binder.load()
        assert fx.widgets["check_a"].isChecked() is False
        assert fx.widgets["check_s"].isChecked() is False  # never loaded: the widget's start
        clock.advance(bindings.LOADING_MS)
        fx.widgets["check_s"].setChecked(True)  # not connected: no apply
        clock.advance(5000)
        assert len(writes) == 0
        binder.show("slideshow_favorites_enabled", False)
        assert fx.widgets["check_s"].isChecked() is True  # `show` skipped the row
        binder.evaluate()
        fx.widgets["check_a"].setChecked(True)
        clock.advance(bindings.FAST_MS)
        assert len(writes) == 1
        binder.save()
        now = _prefs.file_options()
        assert (now.wallpaper_auto_rotate, now.slideshow_favorites_enabled) == (True, False)
        assert _prefs.raw_option(rig.conf, "slideshow_favorites_enabled") == ["False"]
        assert [name for name in fx.asked if name in SKIPPED_IDS] == [], fx.asked
        assert "check_a" in fx.asked
    elif case == "active":
        rig, fx = make(slideshow=True)
        binder, clock = fx.binder, rig.scheduler
        assert binder.rows() == fx.rows, binder.rows()
        # signals blocked: a toggle of the connected box posts an apply, and `load()` flushes
        # a pending apply into the file before it reads
        fx.widgets["check_s"].blockSignals(True)
        fx.widgets["check_s"].setChecked(True)
        fx.widgets["check_s"].blockSignals(False)
        binder.load()
        assert fx.widgets["check_s"].isChecked() is False
        clock.advance(bindings.LOADING_MS)
        fx.widgets["check_s"].setChecked(True)
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0
        clock.advance(1)
        assert len(writes) == 1
        now = _prefs.file_options()
        assert (now.wallpaper_auto_rotate, now.slideshow_favorites_enabled) == (False, True)
        assert "check_s" in fx.asked
        _rig, loose = make(slideshow=False, caps=False)
        assert loose.binder.rows() == loose.rows, loose.binder.rows()
        loose.binder.load()
        assert "check_s" in loose.asked
    else:
        rig, fx = make(slideshow=False, sensitivity=form)
        widgets = fx.widgets
        fx.binder.load()
        assert widgets["dep_a"].isEnabled() is False  # the first row ran
        assert (widgets["dep_s"].isEnabled(), widgets["check_s"].isEnabled()) == (True, True)
        rig.scheduler.advance(bindings.LOADING_MS)
        widgets["check_a"].setChecked(True)
        assert widgets["dep_a"].isEnabled() is True  # its controller is connected
        widgets["check_a"].setChecked(False)
        fx.binder.evaluate()
        assert (widgets["dep_a"].isEnabled(), widgets["dep_s"].isEnabled(),
                widgets["check_s"].isEnabled()) == (False, True, True)
        assert [name for name in fx.asked if name in ("check_s", "dep_s")] == [], fx.asked
        _rig, full = make(slideshow=True, sensitivity=form)
        full.binder.load()
        assert (full.widgets["dep_a"].isEnabled(), full.widgets["dep_s"].isEnabled(),
                full.widgets["check_s"].isEnabled()) == (False, False, False)
        full.widgets["check_a"].setChecked(True)
        full.widgets["check_s"].setChecked(True)
        assert (full.widgets["dep_a"].isEnabled(), full.widgets["dep_s"].isEnabled(),
                full.widgets["check_s"].isEnabled()) == (True, True, True)


# ---- PFR-01 [absent] (`variety/qt/preferences/dialog.py:114`) ------------------------------------

SLIDESHOW_OPTIONS = (
    "slideshow_sources_enabled", "slideshow_favorites_enabled", "slideshow_downloads_enabled",
    "slideshow_custom_enabled", "slideshow_custom_folder", "slideshow_sort_order",
    "slideshow_monitor", "slideshow_mode", "slideshow_seconds", "slideshow_fade",
    "slideshow_zoom", "slideshow_pan")


class _Errors(logging.Handler):
    def __init__(self):
        super().__init__(logging.ERROR)
        self.records = []

    def emit(self, record):
        self.records.append(record.getMessage())


def absent_conf(folder):
    """The text of a file whose 12 Slideshow options differ from the defaults
    (`variety/Options.py:760-771`); `folder` is the custom folder."""
    values = dict(zip(SLIDESHOW_OPTIONS, (
        "False", "False", "True", "True", str(folder), '"Date, desc"', "2", "Window", "7.5",
        "0.3", "0.6", "0.1")))
    return "".join("%s = %s\n" % pair for pair in values.items())


def test_pfr01_absent_page(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """PFR-01 [absent]. `build_prefs(slideshow=False)` on a file that holds a value
    other than the default for each of the 12 Slideshow options: the dialog has no
    `slideshow_box` page; each `TABLE` row on `slideshow_box` carries `needs="slideshow"`
    and is outside `binder.rows()`; one apply of `wallpaper_auto_rotate` writes once, logs
    no ERROR record on the `variety` logger and shows no alert; a fresh `Options` read
    gives the 12 values the file held, and the raw text of each of the 11 that hold no
    path is unchanged."""
    from PySide6.QtWidgets import QCheckBox, QWidget

    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    folder = tmp_path / "shows"
    folder.mkdir()
    rig = _prefs.rig(tmp_path / "profile", conf=absent_conf(folder),
                     scheduler=ManualScheduler(), slideshow=False)
    errors = _Errors()
    logging.getLogger("variety").addHandler(errors)
    try:
        dialog, clock = rig.prefs, rig.scheduler
        assert dialog.findChildren(QWidget, "slideshow_box") == []
        on_page = [row for row in bindings.TABLE if row.tab == "slideshow_box"]
        assert [row.attr for row in on_page if getattr(row, "needs", None) != "slideshow"] == []
        assert [row for row in dialog.binder.rows() if row.tab == "slideshow_box"] == []
        before = _prefs.file_options()
        held = {attr: getattr(before, attr) for attr in SLIDESHOW_OPTIONS}
        defaults = type(before)()
        defaults.set_defaults()
        same = [attr for attr in SLIDESHOW_OPTIONS
                if str(held[attr]) == str(getattr(defaults, attr))]
        assert same == [], same
        raw = {attr: _prefs.raw_option(rig.conf, attr) for attr in SLIDESHOW_OPTIONS}
        clock.advance(bindings.LOADING_MS)
        writes = _prefs.count_writes(monkeypatch)
        _dialogs.child(dialog, "wallpaper_auto_rotate", QCheckBox).setChecked(False)
        clock.advance(bindings.FAST_MS)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
        assert errors.records == [], errors.records
        now = _prefs.file_options()
        assert now.wallpaper_auto_rotate is False
        # the folder is compared by its text in the file: `Options.write` collapses the home
        # prefix (`variety/Options.py:888`) and `Options.read` tests `os.path.isdir` on the
        # collapsed text (`:489`)
        got = {attr: getattr(now, attr) for attr in SLIDESHOW_OPTIONS
               if attr != "slideshow_custom_folder"}
        assert got == {attr: held[attr] for attr in got}, (got, held)
        raw_now = {attr: _prefs.raw_option(rig.conf, attr) for attr in SLIDESHOW_OPTIONS}
        paths = [os.path.normcase(os.path.expanduser(both.pop("slideshow_custom_folder")[0]))
                 for both in (raw, raw_now)]
        assert paths == [os.path.normcase(str(folder))] * 2, paths
        assert raw_now == raw, (raw_now, raw)
    finally:
        logging.getLogger("variety").removeHandler(errors)
        rig.close()


# ---- BC-01 ----------------------------------------------------------------------------------------


def test_bc01_no_post_after_close(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """BC-01 (`Binder.post` honors a closed state;
    `variety/qt/preferences/bindings.py:605-621`, `variety/qt/shell.py:192-198`). The dialog
    shown offscreen and active on a `ManualScheduler`, the focus in `clipboard_hosts`. On
    the open binder each of `post(FAST_MS)`, `changed(HOSTS_ROW)` and a sent
    `QEvent.Type.FocusOut` on the edit leaves a pending apply (the control). After
    `binder.close()` each of the three leaves `binder._pending` None; then
    `rig.shell.close()` and 5,000 ms on the scheduler: 0 `write`, 0 ERROR records on the
    `variety` logger, 0 alerts."""
    from PySide6.QtWidgets import QPlainTextEdit

    from tests.qt._util import spin
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rig = _prefs.rig(tmp_path / "profile", conf="", scheduler=ManualScheduler())
    errors = _Errors()
    logging.getLogger("variety").addHandler(errors)
    try:
        dialog, clock = rig.prefs, rig.scheduler
        binder = dialog.binder
        dialog.select_page("fetch_box")
        clock.advance(bindings.LOADING_MS)
        assert binder.loading is False
        dialog.show()
        dialog.activateWindow()
        assert spin(dialog.isActiveWindow, 2.0), "the offscreen dialog is not the active window"
        edit = _dialogs.child(dialog, "clipboard_hosts", QPlainTextEdit)
        edit.setFocus()
        assert spin(lambda: dialog.focusWidget() is edit, 2.0), dialog.focusWidget()
        writes = _prefs.count_writes(monkeypatch)
        alerts = []
        monkeypatch.setattr(rig.shell, "alert", lambda *args, **kwargs: alerts.append(args))
        acts = (("post", lambda: binder.post(bindings.FAST_MS)),
                ("changed", lambda: binder.changed(bindings.HOSTS_ROW)),
                ("focus_out", lambda: _prefs.focus_out(edit)))

        def pending():
            out = []
            for name, act in acts:
                binder.cancel()
                act()
                out.append((name, binder._pending is not None))
            return out

        assert pending() == [(name, True) for name, _act in acts]
        binder.close()
        assert binder._pending is None
        assert pending() == [(name, False) for name, _act in acts]
        rig.shell.close()
        clock.advance(5000)
        assert (len(writes), errors.records, alerts) == (0, [], [])
    finally:
        logging.getLogger("variety").removeHandler(errors)
        rig.close()
