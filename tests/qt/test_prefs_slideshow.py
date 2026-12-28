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

"""SS-01, SL-01 [font_slideshow]: the Slideshow page of Preferences
(`variety/data/ui/PreferencesVarietyDialog.ui:2008-2664` the page, `:84-104` the four
adjustments; upstream `variety/PreferencesVarietyDialog.py:236-287` load, `:1091-1130`
apply, `:1298-1306` the two buttons, `:80-82` the folder chooser). Every dialog is built by
`_builder.build_prefs` with the slideshow capability on a profile under `tmp_path`; the
screens are `_prefs.SCREENS`; no folder dialog opens: `_blocking.get_existing_directory` is
replaced.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- `bindings.DONE_TABS` holds `slideshow_box`. Page `slideshow_box` holds by `objectName`:
  the four `QCheckBox` `slideshow_favorites_enabled`, `slideshow_sources_enabled`,
  `slideshow_downloads_enabled`, `slideshow_custom_enabled`; `slideshow_custom_chooser`;
  `error_fetched1` (a `QLabel` with no text); the three `QComboBox`
  `slideshow_sort_order`, `slideshow_monitor`, `slideshow_mode`; `slideshow_seconds`
  (`QDoubleSpinBox`); `slideshow_fade`, `slideshow_zoom`, `slideshow_pan` (`QSlider`, built
  by `Page.slider_row` with `scale=100`), each with its `QLabel` `<id>_value`;
  `btn_slideshow_reset`, `btn_slideshow_start` (`QPushButton`); the labels of the manifest.
- `slideshow_sort_order` and `slideshow_mode`: the item data is the option value, the text
  its translation; a value that is no item shows index 0.
- `slideshow_monitor`: `All`, then `"%d - %s, %dx%d"` per screen of `slideshow.screens()`;
  the load selects `int(option)`, index 0 on any failure; the save writes `"All"` for
  index 0 and the index as an `int` otherwise.
- `btn_slideshow_reset`: the four dynamics values 6, 0.4, 0.2, 0.05; one apply posted.
  `btn_slideshow_start`: `Binder.cancel()`, `Binder.save()`, then
  `facade.on_start_slideshow()`.
"""

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

PAGE = "slideshow_box"
SORT = ["Random", "Name, asc", "Name, desc", "Date, asc", "Date, desc"]
MODES = ["Fullscreen", "Desktop", "Maximized", "Window"]
# the entry texts of the two combo boxes (`.ui:2188-2192`, `:2299-2302`); they differ from
# the option values
SORT_TEXTS = ["Random", "By name, A to Z", "By name, Z to A", "By date, oldest first",
              "By date, newest first"]
MODE_TEXTS = ["Fullscreen", "Desktop (stays below other windows)", "Maximized window",
              "Normal window"]
DYNAMICS = ("slideshow_seconds", "slideshow_fade", "slideshow_zoom", "slideshow_pan")


@pytest.fixture
def make(tmp_path, monkeypatch, watchdog):  # noqa: F811
    """`make(conf="")` → a `build_prefs` rig with the slideshow capability on a
    `ManualScheduler`, the screens of `_prefs.SCREENS`, the Slideshow page current and the
    load guard over; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rigs = []

    def _make(conf=""):
        assert PAGE in bindings.DONE_TABS, bindings.DONE_TABS
        _prefs.screens_fixture(monkeypatch)
        r = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler(),
                       slideshow=True)
        rigs.append(r)
        r.prefs.select_page(PAGE)
        r.scheduler.advance(bindings.LOADING_MS)
        assert r.prefs.binder.loading is False
        return r

    yield _make
    for r in rigs:
        r.close()


def _reload(rig, text):
    """The file rewritten with `text`, the dialog reloaded, the load guard over."""
    from variety.qt.preferences import bindings

    rig.conf.write_text(text, encoding="utf-8")
    rig.prefs.reload()
    rig.scheduler.advance(bindings.LOADING_MS)


def _dynamics():
    now = _prefs.file_options()
    return tuple(getattr(now, name) for name in DYNAMICS)


@pytest.mark.parametrize("case", ["sort_order", "monitor", "mode", "seconds", "sliders",
                                  "reset", "start", "custom_folder"])
def test_ss01_slideshow_tab(case, make, tmp_path, monkeypatch):
    """SS-01. [sort_order] five entries whose item data is `SORT` in order; a
    stored `Date, asc` shows index 3; a value outside the five shown through
    `Binder.show` gives index 0. [monitor] with the two screens of `_prefs.SCREENS` the
    entries are `All`, `1 - A, 1920x1080`, `2 - B, 1280x1024`; a stored `2` shows index 2;
    a stored `All`, `x` or `7` shows index 0; index 0 saves `All` and index 2 the `int` 2.
    [mode] four entries with the item data `MODES`; a stored `Maximized` shows index 2; a
    value outside the four gives index 0. [seconds] a `QDoubleSpinBox` from 0.5 to 1000,
    step 0.5, one decimal, at 6.0; 6.5 is written as the `float` 6.5; a value under the
    range is held and written as 0.5. [sliders] ranges 0-100, 0-100 and 0-20, single steps
    5, 5 and 1, positions 40, 20 and 5 at the defaults, the value labels `0.40`, `0.20`
    and `0.05`; a save with no change writes 0.4, 0.2, 0.05; positions 55, 35 and 11 write
    0.55, 0.35 and 0.11 and show in the labels. [reset] after other values were applied,
    `btn_slideshow_reset` shows 6, 40, 20, 5 and posts one apply: 0 new `write` at 99 ms,
    one at 100 ms, and the file holds 6, 0.4, 0.2, 0.05. [start] with an apply pending,
    `btn_slideshow_start` writes once now, then calls `on_start_slideshow` once, after the
    one `reload_config` (order in `rig.engine.calls`); no second `write` follows.
    [custom_folder] a pick through the chooser's button writes the folder (read from the
    file's text); a pick of a folder `os.access` refuses leaves the text; `error_fetched1`
    stays empty."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QLabel, QPushButton
    from PySide6.QtWidgets import QSlider

    from variety.qt.preferences import bindings

    conf = {"sort_order": 'slideshow_sort_order = "Date, asc"\n',
            "monitor": "slideshow_monitor = 2\n",
            "mode": "slideshow_mode = Maximized\n"}.get(case, "")
    rig = make(conf)
    dialog, clock = rig.prefs, rig.scheduler
    writes = _prefs.count_writes(monkeypatch)

    def applied(count):
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == count - 1, len(writes)
        clock.advance(1)
        assert len(writes) == count, len(writes)

    if case in ("sort_order", "mode"):
        name, values, texts, shown = (
            ("slideshow_sort_order", SORT, SORT_TEXTS, 3) if case == "sort_order"
            else ("slideshow_mode", MODES, MODE_TEXTS, 2))
        combo = _dialogs.child(dialog, name, QComboBox)
        assert [combo.itemData(i) for i in range(combo.count())] == values
        assert [combo.itemText(i) for i in range(combo.count())] == texts
        assert combo.currentIndex() == shown, combo.currentIndex()
        dialog.binder.show(name, "Bogus")
        assert combo.currentIndex() == 0, combo.currentIndex()
        clock.advance(5000)
        assert len(writes) == 0
        combo.setCurrentIndex(len(values) - 1)
        applied(1)
        assert getattr(_prefs.file_options(), name) == values[-1]
    elif case == "monitor":
        combo = _dialogs.child(dialog, "slideshow_monitor", QComboBox)
        assert [combo.itemText(i) for i in range(combo.count())] == _prefs.MONITOR_ITEMS
        assert combo.currentIndex() == 2
        for stored in ("All", "x", "7"):
            _reload(rig, "slideshow_monitor = %s\n" % stored)
            assert combo.count() == 3 and combo.currentIndex() == 0, (stored, combo.count())
        _reload(rig, "slideshow_monitor = 2\n")
        assert combo.currentIndex() == 2
        combo.setCurrentIndex(0)
        applied(1)
        assert _prefs.raw_option(rig.conf, "slideshow_monitor") == ["All"]
        assert dialog.binder.options.slideshow_monitor == "All"
        combo.setCurrentIndex(2)
        applied(2)
        assert _prefs.raw_option(rig.conf, "slideshow_monitor") == ["2"]
        held = dialog.binder.options.slideshow_monitor
        assert held == 2 and type(held) is int, held
    elif case == "seconds":
        box = _dialogs.child(dialog, "slideshow_seconds", QDoubleSpinBox)
        assert (box.minimum(), box.maximum(), box.singleStep(), box.decimals(),
                box.value()) == (0.5, 1000.0, 0.5, 1, 6.0)
        box.setValue(6.5)
        applied(1)
        now = _prefs.file_options().slideshow_seconds
        assert now == 6.5 and type(dialog.binder.options.slideshow_seconds) is float, now
        box.setValue(0.1)
        assert box.value() == 0.5
        applied(2)
        assert _prefs.file_options().slideshow_seconds == 0.5
        assert _prefs.raw_option(rig.conf, "slideshow_seconds") == ["0.5"]
    elif case == "sliders":
        sliders = {name: _dialogs.child(dialog, name, QSlider)
                   for name in _prefs.SLIDESHOW_SLIDERS}
        labels = {name: _dialogs.child(dialog, name + "_value", QLabel) for name in sliders}
        got = {name: (s.orientation(), s.minimum(), s.maximum(), s.singleStep(), s.value())
               for name, s in sliders.items()}
        assert got == {name: (Qt.Orientation.Horizontal, 0, most, single, default)
                       for name, (most, single, default, _widest)
                       in _prefs.SLIDESHOW_SLIDERS.items()}, got
        assert {name: label.text() for name, label in labels.items()} == {
            "slideshow_fade": "0.40", "slideshow_zoom": "0.20", "slideshow_pan": "0.05"}
        dialog.binder.save()
        assert len(writes) == 1 and _dynamics()[1:] == (0.4, 0.2, 0.05), _dynamics()
        for name, position in (("slideshow_fade", 55), ("slideshow_zoom", 35),
                               ("slideshow_pan", 11)):
            sliders[name].setValue(position)
        assert {name: label.text() for name, label in labels.items()} == {
            "slideshow_fade": "0.55", "slideshow_zoom": "0.35", "slideshow_pan": "0.11"}
        applied(2)
        assert _dynamics()[1:] == (0.55, 0.35, 0.11), _dynamics()
        assert all(type(getattr(dialog.binder.options, name)) is float for name in sliders)
    elif case == "reset":
        box = _dialogs.child(dialog, "slideshow_seconds", QDoubleSpinBox)
        sliders = [_dialogs.child(dialog, name, QSlider) for name in DYNAMICS[1:]]
        box.setValue(9.0)
        for slider in sliders:
            slider.setValue(10)
        applied(1)
        assert _dynamics() == (9.0, 0.1, 0.1, 0.1), _dynamics()
        _dialogs.child(dialog, "btn_slideshow_reset", QPushButton).click()
        assert [box.value()] + [s.value() for s in sliders] == [6.0, 40, 20, 5]
        applied(2)
        assert _dynamics() == (6.0, 0.4, 0.2, 0.05), _dynamics()
        clock.advance(5000)
        assert len(writes) == 2
    elif case == "start":
        box = _dialogs.child(dialog, "slideshow_downloads_enabled", QCheckBox)
        assert box.isChecked() is False
        box.setChecked(True)  # an apply is pending
        assert len(writes) == 0 and _prefs.calls(rig, "on_start_slideshow") == 0
        _dialogs.child(dialog, "btn_slideshow_start", QPushButton).click()
        assert len(writes) == 1
        assert _prefs.file_options().slideshow_downloads_enabled is True
        order = [call[0] for call in rig.engine.calls
                 if call[0] in ("reload_config", "on_start_slideshow")]
        assert order == ["reload_config", "on_start_slideshow"], order
        clock.advance(5000)
        assert (len(writes), _prefs.calls(rig, "on_start_slideshow")) == (1, 1)
    else:
        answers = _prefs.folder_answers(monkeypatch)
        button = _dialogs.child(dialog, "slideshow_custom_chooser", QPushButton)
        error = _dialogs.child(dialog, "error_fetched1", QLabel)
        picked, locked = tmp_path / "shows", tmp_path / "locked shows"
        for folder in (picked, locked):
            folder.mkdir()
        _prefs.refuse_access(monkeypatch, locked)
        answers.append(str(picked))
        button.click()
        applied(1)
        raw = _prefs.raw_option(rig.conf, "slideshow_custom_folder")
        assert len(raw) == 1 and _prefs.same_folder(raw[0], picked), raw
        answers.append(str(locked))
        button.click()
        applied(2)
        # the refused folder is not written. The text is not compared with the first pick:
        # `Options.read` tests `os.path.isdir` on the collapsed text (`Options.py:489`), so
        # a folder under the home folder reads back as the Pictures folder
        after = _prefs.raw_option(rig.conf, "slideshow_custom_folder")
        assert len(after) == 1 and not _prefs.same_folder(after[0], locked), after
        assert error.text() == ""


def test_sl01_font_slideshow(make):
    """SL-01 [font_slideshow]. The dialog shown offscreen on the
    Slideshow page, the text factor set to 2.25 and applied live by
    `Shell.apply_text_size()`, then a wait of 2 s at most for the labels' font and the page
    layout: the three `<id>_value` labels share x; each `minimumWidth()`
    is at least `fontMetrics().horizontalAdvance` of the widest text of its slider
    (`1.00`, `1.00`, `0.20`) at the new font; the three sliders share x and right edge with
    every slider at its minimum and at its maximum."""
    from PySide6.QtWidgets import QLabel, QSlider

    from tests.qt._util import spin

    rig = make()
    dialog = rig.prefs
    widest = {name: row[3] for name, row in _prefs.SLIDESHOW_SLIDERS.items()}
    sliders = [_dialogs.child(dialog, name, QSlider) for name in widest]
    labels = {name: _dialogs.child(dialog, name + "_value", QLabel) for name in widest}
    dialog.show()
    try:
        assert spin(lambda: all(s.isVisible() and s.width() > 0 for s in sliders), 2.0)

        def wide(name):
            return labels[name].fontMetrics().horizontalAdvance(widest[name])

        def edges():
            return {(s.x(), s.x() + s.width()) for s in sliders}

        before = {name: wide(name) for name in widest}
        assert all(labels[name].minimumWidth() >= before[name] for name in widest)
        rig.platform.set_text_scale(2.25)
        rig.shell.apply_text_size()
        spin(lambda: all(wide(name) > before[name] for name in widest)
             and len({label.x() for label in labels.values()}) == 1 and len(edges()) == 1,
             timeout=2.0)
        assert all(wide(name) > before[name] for name in widest), before
        assert len({label.x() for label in labels.values()}) == 1
        short = {name: (labels[name].minimumWidth(), wide(name)) for name in widest
                 if labels[name].minimumWidth() < wide(name)}
        assert short == {}, short
        seen = []
        for end in ("minimum", "maximum"):
            for slider in sliders:
                slider.setValue(getattr(slider, end)())
            spin(lambda: len(edges()) == 1, timeout=2.0)
            seen.append(edges())
        assert len(seen[0]) == 1 and seen[0] == seen[1], seen
    finally:
        dialog.hide()
