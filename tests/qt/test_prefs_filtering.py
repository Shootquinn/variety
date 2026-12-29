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

"""FL-01: the Filtering page of Preferences
(`variety/data/ui/PreferencesVarietyDialog.ui:2933-3375`; upstream
`variety/PreferencesVarietyDialog.py:187-211` load, `:1031-1060` apply, `:1178-1192` the six
`set_sensitive` lines). Every dialog is built by `_builder.build_prefs` on a profile under
`tmp_path`; no color dialog opens: `_blocking.get_color` is replaced.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- `bindings.DONE_TABS` holds `filtering_box`. Page `filtering_box` holds by `objectName`:
  the six `QCheckBox` `landscape_enabled`, `min_size_enabled`, `lightness_enabled`,
  `desired_color_enabled`, `min_rating_enabled`, `name_regex_enabled`; the three `QComboBox`
  `min_size` (texts `50`, `80`, `100`), `lightness` (`Dark`, `Light`), `min_rating` (`1` to
  `5`); `min_size_label`; `desired_color` (a `QPushButton` under a `quotes.ColorControl`,
  the part of that id); `name_regex` (`QLineEdit`); the labels of the manifest.
- `min_size`: the load selects the first entry not below the stored value, the last when
  every entry is below; the save writes `int` of the entry's text.
- `desired_color`: a stored None shows (160, 160, 160), and every apply writes the three
  components the control holds. SW-02: the swatch frame is the button
  palette's `ButtonText` in the group of the button's enabled state, drawn again at each
  `EnabledChange`.
- `name_regex` is a `text` row with `apply="fast"`.
"""

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

PAGE = "filtering_box"
GRAY = (160, 160, 160)  # upstream `:188-190`


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(conf="")` → a `build_prefs` rig on a `ManualScheduler`, the Filtering page
    current and the load guard over; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rigs = []

    def _make(conf=""):
        assert PAGE in bindings.DONE_TABS, bindings.DONE_TABS
        r = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler())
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


@pytest.mark.parametrize("case", ["min_size", "lightness", "min_rating", "desired_color",
                                  "name_regex"])
def test_fl01_filtering_tab(case, make, monkeypatch):
    """FL-01. [min_size] the entries are `50`, `80`, `100`; a stored 60 shows `80`,
    30 shows `50`, 100 shows `100` and 500 (read back as 100, `variety/Options.py:255`)
    shows `100`; the entry `80` chosen writes the `int` 80 and `50` the `int` 50; the combo
    and `min_size_label` are disabled until `min_size_enabled` is checked. [lightness] the
    entries are `Dark`, `Light`; a new profile shows index 0 and a stored 1 index 1; index
    1 writes `Options.LightnessMode.LIGHT` and index 0 `DARK`. [min_rating] the entries
    are `1` to `5`; a stored 3 shows index 2; the entry `4` writes the `int` 4.
    [desired_color] with None stored the control holds (160, 160, 160) and the file's text
    is `None`; the first apply (the box `desired_color_enabled` checked) writes `160 160
    160`; with `_blocking.get_color` replaced, a click on the swatch asks once with that
    color as the start, and the picked (10, 200, 30) is written 100 ms later; a canceled
    pick writes nothing; `label9` is disabled with the box unchecked and checked
    (`.ui:3179`). [name_regex] the row is `text` with `apply` `fast`; with
    `name_regex_enabled` True in the file the line holds `.*`; one key typed posts the
    apply: 0 `write` at 99 ms, one at 100 ms, and the file holds the text."""
    from PySide6.QtGui import QColor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox, QComboBox, QLabel, QLineEdit, QPushButton

    from variety.Options import Options
    from variety.qt import _blocking
    from variety.qt.preferences import bindings

    conf = {"min_size": "min_size = 60\n", "min_rating": "min_rating = 3\nmin_rating_enabled = "
            "True\n", "name_regex": "name_regex_enabled = True\n"}.get(case, "")
    rig = make(conf)
    dialog, clock = rig.prefs, rig.scheduler
    writes = _prefs.count_writes(monkeypatch)

    def applied(count):
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == count - 1, len(writes)
        clock.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (count, count)

    def texts(combo):
        return [combo.itemText(i) for i in range(combo.count())]

    if case == "min_size":
        combo = _dialogs.child(dialog, "min_size", QComboBox)
        label = _dialogs.child(dialog, "min_size_label", QLabel)
        box = _dialogs.child(dialog, "min_size_enabled", QCheckBox)
        assert texts(combo) == ["50", "80", "100"], texts(combo)
        assert (combo.currentText(), box.isChecked()) == ("80", False)
        assert (combo.isEnabled(), label.isEnabled()) == (False, False)
        for stored, text in ((30, "50"), (100, "100"), (500, "100"), (80, "80"), (60, "80")):
            _reload(rig, "min_size = %d\n" % stored)
            assert combo.currentText() == text, (stored, combo.currentText())
        assert len(writes) == 0
        box.setChecked(True)
        assert (combo.isEnabled(), label.isEnabled()) == (True, True)
        applied(1)
        now = _prefs.file_options()
        assert (now.min_size_enabled, now.min_size) == (True, 80)  # 60 shown as `80`
        combo.setCurrentIndex(0)
        applied(2)
        got = _prefs.file_options().min_size
        assert got == 50 and type(got) is int, got
        assert type(dialog.binder.options.min_size) is int
        return
    if case == "lightness":
        combo = _dialogs.child(dialog, "lightness", QComboBox)
        assert texts(combo) == ["Dark", "Light"], texts(combo)
        assert (Options.LightnessMode.DARK, Options.LightnessMode.LIGHT) == (0, 1)
        assert combo.currentIndex() == 0 and combo.isEnabled() is False
        _reload(rig, "lightness_mode = 1\nlightness_enabled = True\n")
        assert combo.currentIndex() == 1 and combo.isEnabled() is True
        combo.setCurrentIndex(0)
        applied(1)
        assert _prefs.file_options().lightness_mode == Options.LightnessMode.DARK
        combo.setCurrentIndex(1)
        applied(2)
        assert _prefs.file_options().lightness_mode == Options.LightnessMode.LIGHT
        return
    if case == "min_rating":
        combo = _dialogs.child(dialog, "min_rating", QComboBox)
        assert texts(combo) == ["1", "2", "3", "4", "5"], texts(combo)
        assert (combo.currentIndex(), combo.isEnabled()) == (2, True)
        combo.setCurrentIndex(3)
        applied(1)
        got = _prefs.file_options().min_rating
        assert got == 4 and type(got) is int, got
        return
    if case == "desired_color":
        button = _dialogs.child(dialog, "desired_color", QPushButton)
        control = dialog.find("desired_color")
        assert control is dialog.parts["desired_color"] and control.button is button
        assert _prefs.file_options().desired_color is None
        assert tuple(control.value) == GRAY, control.value
        assert button.isEnabled() is False and not button.icon().isNull()
        note = _dialogs.child(dialog, "label9", QLabel)
        assert note.isEnabled() is False  # `.ui:3179`, in both states of the box
        asked, answers = [], [QColor(10, 200, 30), None]

        def get_color(initial, parent, title):
            asked.append(((initial.red(), initial.green(), initial.blue()), parent))
            return answers.pop(0)

        monkeypatch.setattr(_blocking, "get_color", get_color)
        _dialogs.child(dialog, "desired_color_enabled", QCheckBox).setChecked(True)
        assert (button.isEnabled(), note.isEnabled()) == (True, False)
        applied(1)
        assert _prefs.raw_option(rig.conf, "desired_color") == ["160 160 160"]
        assert _prefs.plain(_prefs.file_options().desired_color) == list(GRAY)
        button.click()
        assert asked == [(GRAY, dialog)], asked
        assert tuple(control.value) == (10, 200, 30)
        applied(2)
        assert _prefs.plain(_prefs.file_options().desired_color) == [10, 200, 30]
        button.click()
        assert len(asked) == 2 and tuple(control.value) == (10, 200, 30)
        clock.advance(5000)
        assert len(writes) == 2
        return
    rows = _prefs.bound(bindings.TABLE)
    assert (rows["name_regex"].kind, rows["name_regex"].apply) == ("text", "fast")
    line = _dialogs.child(dialog, "name_regex", QLineEdit)
    assert (line.text(), line.isEnabled()) == (".*", True)
    QTest.keyClicks(line, "x")
    text = line.text()
    assert "x" in text and text != ".*", text
    applied(1)
    assert _prefs.file_options().name_regex == text


def test_sw02_swatch_enabled_redraw(make):
    """SW-02 (`variety/qt/preferences/quotes.py`
    `REDRAW_ON`, `ColorControl.eventFilter`, `_show`). A dialog loaded with
    `desired_color_enabled` off. `ring(button)` is pixel (0, 0) of the button icon's pixmap
    in mode `Normal`. (1) `ButtonText` of the button's palette differs between the groups
    `Active` and `Disabled`. (2) `PaletteChange` sent to the disabled `desired_color`: the
    ring is the disabled color and the center pixel (160, 160, 160). (3) the box checked: the
    button is enabled and the ring is the active color. (4) unchecked: the disabled color.
    (5) the ring of `quotes_bg_color` is the active color."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QIcon, QPalette
    from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton

    rig = make()
    dialog = rig.prefs
    button = _dialogs.child(dialog, "desired_color", QPushButton)
    box = _dialogs.child(dialog, "desired_color_enabled", QCheckBox)
    assert (box.isChecked(), button.isEnabled()) == (False, False)

    def image(widget):
        return widget.icon().pixmap(widget.iconSize(), QIcon.Mode.Normal).toImage()

    def ring(widget):
        return image(widget).pixelColor(0, 0).getRgb()[:3]

    def role(group):
        return button.palette().color(group, QPalette.ColorRole.ButtonText).getRgb()[:3]

    active, off = role(QPalette.ColorGroup.Active), role(QPalette.ColorGroup.Disabled)
    assert active != off, (active, off)  # (1)
    QApplication.sendEvent(button, QEvent(QEvent.Type.PaletteChange))
    shown = image(button)
    center = shown.pixelColor(shown.width() // 2, shown.height() // 2).getRgb()[:3]
    assert (ring(button), center) == (off, GRAY), (ring(button), center, active, off)  # (2)
    box.setChecked(True)
    assert button.isEnabled() is True
    assert ring(button) == active, (ring(button), active, off)  # (3)
    box.setChecked(False)
    assert button.isEnabled() is False
    assert ring(button) == off, (ring(button), active, off)  # (4)
    other = _dialogs.child(dialog, "quotes_bg_color", QPushButton)
    assert other.isEnabled() is True
    assert ring(other) == active, (ring(other), active, off)  # (5)
