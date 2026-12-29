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

"""PB-01, PA-01: binding kinds and apply timing of `variety/qt/preferences/bindings.py`
(upstream `variety/PreferencesVarietyDialog.py:543-592` time fields,
`:926-961` close and apply, `:1132-1153` write and failure, `:364-373` the load guard;
`.ui:16-41` time units 1, 60, 3600, 86400). The interface is in `tests/qt/_prefs.py`.

Every row here runs a `Binder` over fixture widgets of a fixture `QDialog` and a fixture
table of real option attributes, on a `ManualScheduler` (`variety/core/scheduler.py:187`),
so a delay is a clock step. PA-01 [close] and [window_close] run on the built
`PreferencesDialog`. The `Options` file is `<tmp_path>/profile/variety.conf`.
"""

import os

import pytest

from tests.qt import _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

UNITS = (("seconds", 1), ("minutes", 60), ("hours", 3600), ("days", 86400))


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(conf="", **kwargs)` → a `build_prefs` rig on a `ManualScheduler`, with no dialog
    unless `dialog=True` is passed; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler

    rigs = []

    def _make(conf="", **kwargs):
        kwargs.setdefault("scheduler", ManualScheduler())
        kwargs.setdefault("dialog", False)
        r = _prefs.rig(tmp_path / "profile", conf=conf, **kwargs)
        rigs.append(r)
        return r

    yield _make
    for r in rigs:
        r.close()


class Fixture:
    """A `QDialog` with one widget set per kind, the fixture table and a `Binder` on it."""

    def __init__(self, rig, custom=None):
        from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QLineEdit, QPushButton,
                                       QVBoxLayout)

        from variety.qt.dialogs.folder_chooser import FolderChooser
        from variety.qt.preferences import bindings

        self.bindings = bindings
        self.top = QDialog()
        layout = QVBoxLayout(self.top)
        self.check, self.mode = QCheckBox("Rotate", self.top), QComboBox(self.top)
        self.text, self.unit = QLineEdit(self.top), QComboBox(self.top)
        self.button = QPushButton(self.top)
        for widget in (self.check, self.mode, self.text, self.unit, self.button):
            layout.addWidget(widget)
        for mode in rig.engine.get_display_modes():
            self.mode.addItem(mode.title, mode.id)
        for label, seconds in UNITS:
            self.unit.addItem(label, seconds)
        self.folder = FolderChooser(self.button)
        self.widgets = {"check": self.check, "mode": self.mode, "text": self.text,
                        "unit": self.unit, "folder": self.folder}
        Row = bindings.Row
        self.rows = {
            "check": Row("wallpaper_auto_rotate", ("check",), "fixture", "check"),
            "combo": Row("wallpaper_display_mode", ("mode",), "fixture", "combo"),
            "folder": Row("favorites_folder", ("folder",), "fixture", "part"),
            "time": Row("change_interval", ("text", "unit"), "fixture", "time", apply="slow",
                        minimum=5)}
        if custom is not None:
            self.rows["custom"] = Row("filters", ("check",), "fixture", "custom",
                                      load=custom[0], save=custom[1], after=custom[2])
        self.binder = bindings.Binder(rig.shell, self.widgets.__getitem__,
                                      table=list(self.rows.values()), sensitivity=[])
        self.binder.connect()

    def loaded(self, rig):
        """`load()` and the clock past the load guard."""
        self.binder.load()
        assert self.binder.loading is True
        rig.scheduler.advance(self.bindings.LOADING_MS)
        assert self.binder.loading is False
        return self

    def close(self):
        self.binder.cancel()
        self.top.close()
        self.top.deleteLater()


@pytest.mark.parametrize("case", ["check", "combo", "part", "time_set", "time_read_min",
                                  "time_read_bad", "custom"])
def test_pb01_binding_kinds(case, make, tmp_path):
    """PB-01. Each case: the file's value on the widget after `load()`, the
    widget's value in the file after `save()`. [check] False in the file → unchecked;
    checked → True. [combo] `zoom` in the file → the item whose data is `zoom`; the third
    item chosen → its id. [part] a `part` row on a
    `FolderChooser`: `load(value)` puts the file's folder on the chooser, `save(current)`
    gives the folder set on it, and the chooser's `on_change` posts the apply; a fixture
    part records `load` with the option value and `save` with the fresh value; on the
    built dialog `find` gives a part of `parts` before a widget of the same name, and
    `filters_grid` is a part.
    [time_set] 900 → `15` minutes; 5 → `5` seconds; 86400 → `1` days; 3 → `5`
    seconds (`:543-551`; `Options.read` and `set_time` both raise 3 to 5). [time_read_min]
    `1` seconds with minimum 5 → 5 (`:562-574`). [time_read_bad] `abc` → the file's value
    stays. [custom] a `custom` row: `load()` calls its `load` once and
    `save()` its `save` once, each with `(binder, options)`; `binder` gives `find`, `shell`
    and the dict `state`, which holds a value from the load at the save; `after(binder,
    options)` runs once per apply, after `reload_config`, and not at all with
    `facade.running` False; `_prefs.bound` lists the row by `attr`."""
    from variety.qt.preferences import bindings

    # `value` and `text` are checked by `test_pb01_value_text_kinds`
    assert {"check", "combo", "time", "part", "custom"} <= set(bindings.KINDS), bindings.KINDS
    if case == "check":
        rig = make("wallpaper_auto_rotate = False\n")
        fx = Fixture(rig)
        fx.binder.load()
        assert fx.check.isChecked() is False
        fx.check.setChecked(True)
        fx.binder.save()
        assert _prefs.file_options().wallpaper_auto_rotate is True
    elif case == "combo":
        rig = make("wallpaper_display_mode = zoom\n")
        fx = Fixture(rig)
        modes = [m.id for m in rig.engine.get_display_modes()]
        assert modes[0] == "os" and "zoom" in modes and len(modes) == 3, modes
        fx.binder.load()
        assert fx.mode.currentData() == "zoom", fx.mode.currentIndex()
        other = [i for i in range(3) if modes[i] not in ("os", "zoom")][0]
        fx.mode.setCurrentIndex(other)
        fx.binder.save()
        assert _prefs.file_options().wallpaper_display_mode == modes[other]
    elif case == "part":
        from PySide6.QtWidgets import QPushButton

        from variety.qt.dialogs.folder_chooser import FolderChooser

        first, second = tmp_path / "favs one", tmp_path / "favs two"
        rig = make("favorites_folder = %s\n" % first.as_posix(), dialog=True)
        fx = Fixture(rig)
        fx.loaded(rig)
        assert os.path.normcase(fx.folder.get_folder()) == os.path.normcase(str(first))
        fx.folder.set_folder(str(second))
        fx.binder.save()
        saved = os.path.expanduser(_prefs.file_options().favorites_folder)
        assert os.path.normcase(os.path.normpath(saved)) == os.path.normcase(str(second))
        writes = []
        fx.binder.save = lambda: writes.append(1)
        fx.folder.on_change()
        rig.scheduler.advance(bindings.FAST_MS)
        assert writes == [1], writes

        class Part:
            on_change = None
            seen = []

            def load(self, value):
                self.seen.append(("load", value))

            def save(self, current):
                self.seen.append(("save", current))
                return "from the part"

        part = Part()
        one = bindings.Binder(rig.shell, {"p": part}.__getitem__, sensitivity=[], table=[
            bindings.Row("wallpaper_display_mode", ("p",), "fixture", "part")])
        one.connect()
        assert callable(part.on_change)
        one.load()
        one.save()
        one.close()
        assert part.seen == [("load", "os"), ("save", "os")], part.seen
        assert _prefs.file_options().wallpaper_display_mode == "from the part"
        dialog = rig.prefs
        button = QPushButton(dialog)
        button.setObjectName("fixture_chooser")
        assert dialog.find("fixture_chooser") is button
        chooser = dialog.parts["fixture_chooser"] = FolderChooser(button)
        assert dialog.find("fixture_chooser") is chooser
        assert dialog.find("filters_grid") is dialog.parts["filters_grid"]
        with pytest.raises(KeyError):
            dialog.find("no_such_id")
    elif case == "time_set":
        shown = {}
        rig = make()
        fx = Fixture(rig)
        for seconds in (900, 5, 86400, 3):
            rig.conf.write_text("change_interval = %d\n" % seconds, encoding="utf-8")
            fx.binder.load()
            shown[seconds] = (fx.text.text(), fx.unit.currentText())
        assert shown == {900: ("15", "minutes"), 5: ("5", "seconds"), 86400: ("1", "days"),
                         3: ("5", "seconds")}, shown
    elif case == "time_read_min":
        rig = make("change_interval = 900\n")
        fx = Fixture(rig)
        fx.binder.load()
        fx.text.setText("1")
        fx.unit.setCurrentIndex(0)
        fx.binder.save()
        # the file's text: `Options.read` raises a value under 5 to 5 on its own (`:108-110`)
        raw = [line.split("=", 1)[1].strip()
               for line in rig.conf.read_text(encoding="utf-8").splitlines()
               if line.split("=", 1)[0].strip() == "change_interval"]
        assert raw == ["5"], raw
        fx.text.setText("2")
        fx.unit.setCurrentIndex(2)
        fx.binder.save()
        assert _prefs.file_options().change_interval == 7200
    elif case == "time_read_bad":
        rig = make("change_interval = 900\n")
        fx = Fixture(rig)
        fx.binder.load()
        fx.text.setText("abc")
        fx.binder.save()
        assert _prefs.file_options().change_interval == 900
    else:
        seen = []

        def load(binder, options):
            binder.state["loaded"] = "kept"
            seen.append(("load", binder.find("check") is fx.check, type(options).__name__))

        def save(binder, options):
            seen.append(("save", binder.find("check") is fx.check, type(options).__name__,
                         binder.state.get("loaded"), binder.shell is rig.shell))

        def after(binder, options):
            seen.append(("after", binder is fx.binder, type(options).__name__,
                         _prefs.calls(rig, "reload_config")))

        rig = make()
        fx = Fixture(rig, custom=(load, save, after))
        fx.binder.load()
        assert seen == [("load", True, "Options")], seen
        fx.binder.save()
        assert seen[1:] == [("save", True, "Options", "kept", True),
                            ("after", True, "Options", 1)], seen
        rig.engine.running = False
        fx.binder.save()
        assert seen[3:] == [("save", True, "Options", "kept", True)], seen
        assert _prefs.calls(rig, "reload_config") == 1
        table = list(fx.rows.values())
        assert _prefs.bound(table)["filters"].kind == "custom"
        assert sorted(_prefs.bound(table)) == ["change_interval", "favorites_folder", "filters",
                                               "wallpaper_auto_rotate",
                                               "wallpaper_display_mode"]
    fx.close()


@pytest.mark.parametrize("case", ["value", "text"])
def test_pb01_value_text_kinds(case, make, monkeypatch):
    """PB-01 [value], [text] (upstream `variety/PreferencesVarietyDialog.py:964-1131`:
    8 `get_value` and 4 `get_text` reads). `KINDS` holds the seven kinds. `Row` takes
    `scale=1`. [value] `ids[0]` is a `QSlider` or a `QSpinBox`: `load()` sets
    `setValue(round(option * scale))`, `save()` writes `value()` as an `int` with `scale` 1
    and `value() / scale` otherwise (a 0-1 option on a 0-100 slider with `scale=100`); a
    user change posts the apply after `FAST_MS`. [text] `ids[0]` is a `QLineEdit`: `load()`
    sets the text, `save()` writes `text()`; `Row(attr, ids, tab, "text").apply` is `slow`
    with no `apply` passed and `fast` when passed, and a row of another kind stays `fast`;
    a user change gives 0 `write` at 999 ms and one at 1,000."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QLineEdit, QSlider, QSpinBox, QVBoxLayout

    from variety.qt.preferences import bindings

    Row = bindings.Row
    assert set(bindings.KINDS) == {"check", "combo", "time", "part", "custom", "value",
                                   "text"}, bindings.KINDS
    rig = make("quotes_width = 40\nquotes_hpos = 15\nslideshow_fade = 0.3\n"
               "quotes_tags = funny\nquotes_authors = Voltaire\n")
    clock = rig.scheduler
    top = QDialog()
    layout = QVBoxLayout(top)
    slider = QSlider(Qt.Orientation.Horizontal, top)
    fade = QSlider(Qt.Orientation.Horizontal, top)
    spin, line, other = QSpinBox(top), QLineEdit(top), QLineEdit(top)
    for widget in (slider, fade, spin):
        widget.setRange(0, 100)
    widgets = {"slider": slider, "fade": fade, "spin": spin, "line": line, "other": other}
    for widget in widgets.values():
        layout.addWidget(widget)
    rows = [Row("quotes_width", ("slider",), "fixture", "value"),
            Row("quotes_hpos", ("spin",), "fixture", "value"),
            Row("slideshow_fade", ("fade",), "fixture", "value", scale=100),
            Row("quotes_tags", ("line",), "fixture", "text"),
            Row("quotes_authors", ("other",), "fixture", "text", apply="fast")]
    assert [row.apply for row in rows] == ["fast", "fast", "fast", "slow", "fast"], rows
    assert Row("wallpaper_auto_rotate", ("check",), "fixture", "check").apply == "fast"
    binder = bindings.Binder(rig.shell, widgets.__getitem__, table=rows, sensitivity=[])
    binder.connect()
    writes = _prefs.count_writes(monkeypatch)
    try:
        binder.load()
        assert (slider.value(), spin.value(), fade.value()) == (40, 15, 30)
        assert (line.text(), other.text()) == ("funny", "Voltaire")
        clock.advance(bindings.LOADING_MS)
        assert len(writes) == 0
        if case == "value":
            slider.setValue(65)
            clock.advance(bindings.FAST_MS - 1)
            assert len(writes) == 0
            clock.advance(1)
            assert len(writes) == 1
            spin.setValue(7)
            fade.setValue(75)
            binder.cancel()
            binder.save()
            now = _prefs.file_options()
            assert (now.quotes_width, now.quotes_hpos, now.slideshow_fade) == (65, 7, 0.75)
            assert type(now.quotes_width) is int and type(now.quotes_hpos) is int
            assert _prefs.raw_option(rig.conf, "quotes_width") == ["65"]
            assert (now.quotes_tags, now.quotes_authors) == ("funny", "Voltaire")
        else:
            line.setText("wise, short")
            clock.advance(bindings.SLOW_MS - 1)
            assert len(writes) == 0
            clock.advance(1)
            assert len(writes) == 1
            assert _prefs.file_options().quotes_tags == "wise, short"
            other.setText("")
            clock.advance(bindings.FAST_MS)
            assert len(writes) == 2
            now = _prefs.file_options()
            assert (now.quotes_tags, now.quotes_authors) == ("wise, short", "")
            assert (now.quotes_width, now.slideshow_fade) == (40, 0.3)
    finally:
        binder.close()
        top.close()
        top.deleteLater()


def test_pb01_value_float(make, monkeypatch):
    """PB-01 [value_float] (`variety/qt/preferences/bindings.py:
    380-381`, `:408-410`; upstream `variety/PreferencesVarietyDialog.py:1127`;
    `.ui:94-99`). Kind `value` on a `QDoubleSpinBox` (0.5 to 1000, step 0.5, one decimal),
    `scale` 1, bound to `slideshow_seconds`: `load()` of a file with 6.5 shows 6.5;
    `save()` with no change writes the `float` 6.5 (the file's text `6.5`); the box at 8.0
    posts the apply after `FAST_MS` and the file holds the `float` 8.0. A `QSpinBox` row
    beside it still writes an `int`."""
    from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QSpinBox, QVBoxLayout

    from variety.qt.preferences import bindings

    rig = make("slideshow_seconds = 6.5\nquotes_hpos = 15\n")
    clock = rig.scheduler
    top = QDialog()
    layout = QVBoxLayout(top)
    seconds, spin = QDoubleSpinBox(top), QSpinBox(top)
    seconds.setRange(0.5, 1000)
    seconds.setSingleStep(0.5)
    seconds.setDecimals(1)
    spin.setRange(0, 100)
    widgets = {"seconds": seconds, "spin": spin}
    for widget in widgets.values():
        layout.addWidget(widget)
    rows = [bindings.Row("slideshow_seconds", ("seconds",), "fixture", "value"),
            bindings.Row("quotes_hpos", ("spin",), "fixture", "value")]
    binder = bindings.Binder(rig.shell, widgets.__getitem__, table=rows, sensitivity=[])
    binder.connect()
    writes = _prefs.count_writes(monkeypatch)
    try:
        binder.load()
        assert (seconds.value(), spin.value()) == (6.5, 15)
        clock.advance(bindings.LOADING_MS)
        binder.save()
        now = _prefs.file_options()
        assert now.slideshow_seconds == 6.5 and type(now.slideshow_seconds) is float
        assert type(binder.options.slideshow_seconds) is float
        assert _prefs.raw_option(rig.conf, "slideshow_seconds") == ["6.5"]
        assert now.quotes_hpos == 15 and type(binder.options.quotes_hpos) is int
        seconds.setValue(8.0)
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == 1
        clock.advance(1)
        assert len(writes) == 2
        now = _prefs.file_options()
        assert now.slideshow_seconds == 8.0 and type(binder.options.slideshow_seconds) is float
        assert _prefs.raw_option(rig.conf, "slideshow_seconds") == ["8.0"]
    finally:
        binder.close()
        top.close()
        top.deleteLater()


@pytest.mark.parametrize("case", ["delayed", "coalesce", "slow", "loading", "close",
                                  "window_close", "fresh", "error"])
def test_pa01_apply_timing(case, make, monkeypatch):
    """PA-01 (delays in milliseconds on the `Scheduler`). [delayed] one change → 0
    `write` at 99 ms, one `write` and one `reload_config` at 100 ms; with `facade.running`
    False the next change gives one `write` and 0 `reload_config` (upstream `:1134-1135`).
    [coalesce] 5 changes 10
    ms apart → one apply, 100 ms after the last. [slow] a change of the time text → 0
    `write` at 999 ms, one at 1,000; a check change 500 ms after a text change replaces the
    pending apply: one `write`, at 600 ms. [loading] `load()` of a file whose values differ
    from the widgets → `loading` True for 1,000 ms and 0 `write` after 5,000; a user change
    while `loading` posts nothing. [close] `save` clicked → hidden, one `trigger_download`
    and 0 `write` at the click; 0 `write` at 99 ms; one `write` and one `reload_config` at
    100 ms; a click while `loading` → hidden, one `trigger_download`, no apply. [window_close]
    the window closed → hidden, one `trigger_download`, 0 `write` after 1,000 ms; with an
    apply pending from an earlier change the close leaves it: one `write` at its time;
    Escape on the shown dialog → hidden, one more `trigger_download`, no
    further `write` after 1,000 ms.
    [fresh] an attribute no row binds, changed in the file by another writer
    after `load()`, keeps the file's value at the apply. [error] `write` raising → one
    `alert`, 0 `reload_config`, the dialog still shown, and the next change applies; `write`
    raising with `facade.running` False → no alert (upstream `:1141`)."""
    from variety.Options import Options
    from variety.qt.preferences import bindings

    assert (bindings.FAST_MS, bindings.SLOW_MS, bindings.LOADING_MS) == (100, 1000, 1000)
    rig = make("wallpaper_auto_rotate = True\nchange_interval = 900\n",
               dialog=case in ("close", "window_close"))
    clock = rig.scheduler
    writes = _prefs.count_writes(monkeypatch)

    def state():
        return len(writes), _prefs.calls(rig, "reload_config")

    if case in ("close", "window_close"):
        from PySide6.QtWidgets import QPushButton

        dialog = rig.prefs
        save = dialog.findChild(QPushButton, "save")
        assert dialog.binder.loading is True  # the constructor ends with `reload()`
        dialog.show()
        if case == "close":
            save.click()
            assert dialog.isVisible() is False
            assert _prefs.calls(rig, "trigger_download") == 1
            clock.advance(5000)
            assert state() == (0, 0), state()  # clicked while loading: no apply
            dialog.reload()
            clock.advance(bindings.LOADING_MS)
            dialog.show()
            save.click()
            assert dialog.isVisible() is False
            assert (_prefs.calls(rig, "trigger_download"), state()) == (2, (0, 0))
            clock.advance(99)
            assert state() == (0, 0), state()
            clock.advance(1)
            assert state() == (1, 1), state()
            clock.advance(5000)
            assert state() == (1, 1), state()
            return
        clock.advance(bindings.LOADING_MS)
        dialog.close()
        assert dialog.isVisible() is False
        assert _prefs.calls(rig, "trigger_download") == 1
        clock.advance(1000)
        assert state() == (0, 0), state()
        dialog.reload()
        clock.advance(bindings.LOADING_MS)
        dialog.show()
        dialog.binder.post(bindings.FAST_MS)  # an earlier change
        clock.advance(40)
        dialog.close()
        assert (dialog.isVisible(), _prefs.calls(rig, "trigger_download")) == (False, 2)
        clock.advance(59)
        assert state() == (0, 0), state()
        clock.advance(1)
        assert state() == (1, 1), state()
        clock.advance(5000)
        assert state() == (1, 1), state()
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        dialog.reload()
        clock.advance(bindings.LOADING_MS)
        dialog.show()
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        assert (dialog.isVisible(), _prefs.calls(rig, "trigger_download")) == (False, 3)
        clock.advance(1000)
        assert state() == (1, 1), state()
        return

    fx = Fixture(rig)
    if case == "loading":
        for widget, put in ((fx.check, lambda: fx.check.setChecked(False)),
                            (fx.text, lambda: fx.text.setText("1"))):
            widget.blockSignals(True)  # differs from the file: `load()` changes the widget
            put()
            widget.blockSignals(False)
        fx.binder.load()
        assert fx.binder.loading is True and fx.check.isChecked() is True
        fx.check.setChecked(False)  # a user change inside the guard
        clock.advance(bindings.LOADING_MS - 1)
        assert fx.binder.loading is True
        clock.advance(1)
        assert fx.binder.loading is False
        clock.advance(5000)
        assert state() == (0, 0), state()
        assert _prefs.file_options().wallpaper_auto_rotate is True
        fx.close()
        return
    fx.loaded(rig)
    assert state() == (0, 0), state()
    if case == "delayed":
        fx.check.setChecked(False)
        clock.advance(99)
        assert state() == (0, 0), state()
        clock.advance(1)
        assert state() == (1, 1), state()
        assert _prefs.file_options().wallpaper_auto_rotate is False
        clock.advance(5000)
        assert state() == (1, 1), state()
        rig.engine.running = False
        fx.check.setChecked(True)
        clock.advance(100)
        assert state() == (2, 1), state()
        assert _prefs.file_options().wallpaper_auto_rotate is True
    elif case == "coalesce":
        for i in range(5):
            fx.check.setChecked(i % 2 == 1)
            clock.advance(10)
        clock.advance(89)
        assert state() == (0, 0), state()
        clock.advance(1)
        assert state() == (1, 1), state()
        clock.advance(5000)
        assert state() == (1, 1), state()
    elif case == "slow":
        fx.text.setText("20")
        clock.advance(999)
        assert state() == (0, 0), state()
        clock.advance(1)
        assert state() == (1, 1), state()
        assert _prefs.file_options().change_interval == 1200
        fx.text.setText("30")
        clock.advance(500)
        fx.check.setChecked(False)
        clock.advance(99)
        assert state() == (1, 1), state()
        clock.advance(1)
        assert state() == (2, 2), state()
        clock.advance(5000)
        assert state() == (2, 2), state()
        assert _prefs.file_options().change_interval == 1800
    elif case == "fresh":
        other = Options()
        other.read()
        assert other.change_on_start is False
        other.change_on_start = True
        other.write()
        del writes[:]
        fx.check.setChecked(False)
        clock.advance(100)
        assert state() == (1, 1), state()
        now = _prefs.file_options()
        assert (now.change_on_start, now.wallpaper_auto_rotate) == (True, False)
    else:
        alerts = []
        monkeypatch.setattr(rig.shell, "alert", lambda *args, **kwargs: alerts.append(args))
        fx.top.show()
        counted, refusing = Options.write, [True]

        def write(self):
            if refusing:
                writes.append(1)
                raise OSError("write refused")
            return counted(self)

        monkeypatch.setattr(Options, "write", write)
        fx.check.setChecked(False)
        clock.advance(100)
        assert (len(alerts), state()) == (1, (1, 0)), (alerts, state())
        assert fx.top.isVisible() is True
        del refusing[:]
        fx.check.setChecked(True)
        clock.advance(100)
        assert (len(alerts), state()) == (1, (2, 1)), (alerts, state())
        refusing.append(True)
        rig.engine.running = False
        fx.check.setChecked(False)
        clock.advance(100)
        assert (len(alerts), state()) == (1, (3, 1)), (alerts, state())
    fx.close()


# ---- SN-01: the dependency form with `visible`, the combo reader --------------------------------
# Interface: `tests/qt/_prefs.py`.


class _Part:
    """A part as a controller (`state()`, `on_state` set by `Binder.connect`) and as a
    dependent that stands for several widgets (`dependents()`)."""

    def __init__(self, widgets=()):
        self.held, self.on_state, self.widgets = "start", None, tuple(widgets)

    def state(self):
        return self.held

    def dependents(self):
        return self.widgets


class FormFixture:
    """An unshown `QDialog` with a check box `ctl`, a combo box `combo` of three items, a
    part `part`, the labels `dep_v`, `dep_c`, `dep_e`, `dep_p`, `dep_k`, and the part
    `dep_part` over the labels `dep_a` and `dep_b`; a `Binder` over an empty table with
    the `sensitivity` and `visibility` rows passed and `caps` as its capabilities."""

    def __init__(self, rig, sensitivity=(), visibility=(), caps=None):
        from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QLabel, QVBoxLayout

        from variety.qt.preferences import bindings

        self.top = QDialog()
        layout = QVBoxLayout(self.top)
        self.widgets = {"ctl": QCheckBox("Controller", self.top), "combo": QComboBox(self.top)}
        self.widgets["combo"].addItems(["zero", "one", "two"])
        for name in ("dep_v", "dep_c", "dep_e", "dep_p", "dep_k", "dep_a", "dep_b"):
            self.widgets[name] = QLabel(name, self.top)
        for widget in self.widgets.values():
            layout.addWidget(widget)
        self.widgets["part"] = _Part()
        self.widgets["dep_part"] = _Part((self.widgets["dep_a"], self.widgets["dep_b"]))
        self.binder = bindings.Binder(rig.shell, self.widgets.__getitem__, table=[],
                                      sensitivity=list(sensitivity),
                                      visibility=list(visibility), caps=caps)
        self.binder.connect()

    def visible(self, name):
        return self.widgets[name].isVisibleTo(self.top)

    def close(self):
        self.binder.close()
        self.top.close()
        self.top.deleteLater()


@pytest.mark.parametrize("case", ["visible", "combo_reader", "part_controller"])
def test_sn01_form(case, make, monkeypatch):
    """SN-01 (`variety/qt/preferences/bindings.py:408-451`). `bindings.VISIBILITY`
    is a list of 3-tuples. [visible] a `VISIBILITY` row of `dep_v` on the check box `ctl`:
    after `load()` (which ends with `evaluate()`) `dep_v` is not visible to its unshown
    dialog; checking `ctl` shows it and unchecking hides it, with no call of `evaluate` by
    the test; every change went through `Binder._show` (the spy holds each `(dependent,
    visible)` pair) and `Binder._set` got no call for a `VISIBILITY` row; a row with no
    controller and a constant predicate (`dep_k`, False) is written at each pass; a part
    dependent with `dependents()` has each of its widgets hidden and shown; a `SENSITIVITY`
    row of the same dependent keeps its own writer (`dep_v` is disabled and visible, then
    enabled and hidden, by two rows with opposite predicates); a row with no controller
    whose predicate reads `v["caps"]` hides its dependent on a binder whose capabilities
    hold `lock_screen` False and shows it with `lock_screen` True and with `caps` None.
    [combo_reader]
    `Binder._state` of a `QComboBox` is its `currentIndex()` (of a check box its checked
    state, of a part `state()`); a `VISIBILITY` row and a `SENSITIVITY` row with the combo
    as controller follow `setCurrentIndex` with no call of `evaluate` by the test: index 2
    shows `dep_c`, index 0 disables `dep_e`; the combo holds no attribute `on_state` after
    `connect()` (known-bad `combo_as_part`). [part_controller] a two-controller row (`ctl`
    and the part): `connect()` sets the part's `on_state`; the dependent is visible only
    with `ctl` checked and the part's state `other`, after a toggle of `ctl` and after a
    call of the part's `on_state()`."""
    from PySide6.QtWidgets import QComboBox

    from variety.qt.preferences import bindings

    rig = make()
    assert isinstance(bindings.VISIBILITY, list)
    assert all(len(row) == 3 and isinstance(row[1], tuple) and callable(row[2])
               for row in bindings.VISIBILITY), bindings.VISIBILITY
    shows, sets = [], []
    real_show, real_set = bindings.Binder._show, bindings.Binder._set

    def spy_show(dependent, visible):
        shows.append((dependent, visible))
        real_show(dependent, visible)

    def spy_set(dependent, enabled):
        sets.append((dependent, enabled))
        real_set(dependent, enabled)

    monkeypatch.setattr(bindings.Binder, "_show", staticmethod(spy_show))
    monkeypatch.setattr(bindings.Binder, "_set", staticmethod(spy_set))
    if case == "visible":
        fx = FormFixture(rig, sensitivity=[("dep_v", ("ctl",), lambda v: not v["ctl"])],
                         visibility=[("dep_v", ("ctl",), lambda v: v["ctl"]),
                                     ("dep_k", (), lambda v: False),
                                     ("dep_part", ("ctl",), lambda v: v["ctl"])])
        w = fx.widgets
        assert all(fx.visible(name) for name in ("dep_v", "dep_k", "dep_a", "dep_b"))
        fx.binder.load()
        assert [fx.visible(n) for n in ("dep_v", "dep_k", "dep_a", "dep_b")] == [False] * 4
        assert (w["dep_v"].isEnabled(), w["dep_k"].isEnabled()) == (True, True)
        assert (w["dep_v"], False) in shows and (w["dep_k"], False) in shows
        assert (w["dep_part"], False) in shows
        assert [d for d, _e in sets] == [w["dep_v"]], sets
        del shows[:], sets[:]
        w["dep_k"].setVisible(True)
        w["ctl"].setChecked(True)
        assert [fx.visible(n) for n in ("dep_v", "dep_k", "dep_a", "dep_b")] == [
            True, False, True, True]
        assert w["dep_v"].isEnabled() is False
        assert (w["dep_v"], True) in shows and (w["dep_k"], False) in shows
        assert set(sets) == {(w["dep_v"], False)}, sets
        w["ctl"].setChecked(False)
        assert [fx.visible(n) for n in ("dep_v", "dep_a", "dep_b")] == [False] * 3
        assert w["dep_v"].isEnabled() is True
        # `evaluate` hands the binder's capabilities to each
        # predicate under the key `"caps"`; known-bad `caps_not_passed` → `KeyError`
        from variety.platform.base import Capabilities

        def lock_row(v):
            return v["caps"] is None or v["caps"].lock_screen

        seen = {}
        for name, lock_screen in (("false", False), ("true", True), ("none", None)):
            caps = None if lock_screen is None else Capabilities(
                lock_screen=lock_screen, slideshow=False, fortune=False, trash=True)
            other = FormFixture(rig, visibility=[("dep_k", (), lock_row)], caps=caps)
            try:
                other.binder.load()
                seen[name] = other.visible("dep_k")
            finally:
                other.close()
        assert seen == {"false": False, "true": True, "none": True}, seen
    elif case == "combo_reader":
        fx = FormFixture(rig, sensitivity=[("dep_e", ("combo",), lambda v: v["combo"] != 0)],
                         visibility=[("dep_c", ("combo",), lambda v: v["combo"] == 2)])
        w = fx.widgets
        assert isinstance(w["combo"], QComboBox)
        assert bindings.Binder._state(w["combo"]) == 0
        w["ctl"].setChecked(True)
        assert bindings.Binder._state(w["ctl"]) is True
        assert bindings.Binder._state(w["part"]) == "start"
        fx.binder.load()
        assert (fx.visible("dep_c"), w["dep_e"].isEnabled()) == (False, False)
        assert not hasattr(w["combo"], "on_state")  # known-bad `combo_as_part`
        states = []
        for index in (2, 1, 0, 2):
            w["combo"].setCurrentIndex(index)
            assert bindings.Binder._state(w["combo"]) == index
            states.append((fx.visible("dep_c"), w["dep_e"].isEnabled()))
        assert states == [(True, True), (False, True), (False, False), (True, True)], states
        assert (w["dep_c"], True) in shows and (w["dep_e"], True) in sets
        assert [d for d, _v in shows if d is not w["dep_c"]] == []
        assert [d for d, _e in sets if d is not w["dep_e"]] == []
    else:
        def both(v):
            return v["ctl"] and v["part"] == "other"

        fx = FormFixture(rig, sensitivity=[("dep_e", ("ctl", "part"), both)],
                         visibility=[("dep_p", ("ctl", "part"), both)])
        w = fx.widgets
        assert callable(w["part"].on_state)
        fx.binder.load()
        assert (fx.visible("dep_p"), w["dep_e"].isEnabled()) == (False, False)
        w["ctl"].setChecked(True)
        assert (fx.visible("dep_p"), w["dep_e"].isEnabled()) == (False, False)
        w["part"].held = "other"
        w["part"].on_state()
        assert (fx.visible("dep_p"), w["dep_e"].isEnabled()) == (True, True)
        w["ctl"].setChecked(False)
        assert (fx.visible("dep_p"), w["dep_e"].isEnabled()) == (False, False)
        w["ctl"].setChecked(True)
        w["part"].held = "start"
        w["part"].on_state()
        assert (fx.visible("dep_p"), w["dep_e"].isEnabled()) == (False, False)
    fx.close()
