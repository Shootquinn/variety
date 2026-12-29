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

"""FS-02: the font control of the Clock and Quotes tabs (GtkFontButton → a button that
shows the font and opens `QFontDialog`; upstream
`variety/PreferencesVarietyDialog.py:213-214`, `:217` `set_font_name`, `:1063-1066`
`get_font_name`; `variety/core/fontspec.py:77-118`; `variety/Options.py:735-736`, `:740`).
Every dialog is built by `_builder.build_prefs` on a profile under `tmp_path`; no font dialog
opens: `_blocking.get_font` is replaced.

Interface this suite fixes, on top of `tests/qt/_prefs.py`:
- `variety/qt/preferences/font_control.py`: `FontControl(button, default, on_change=None)`,
  the part of a `part` row (`bindings.py`). It holds the option string.
  `load(value)` keeps `value` and shows it: the button's text holds the family through
  `fontspec.windows_family` and the size of `fontspec.parse(value)`. `save(current)` returns
  the held string, byte for byte (`current` while none was loaded). A click asks
  `_blocking.get_font(<QFont of the shown font>, <the button's window>, <title>)`; a `QFont`
  makes the held string `fontspec.format` of its family, `bold` weight when `font.bold()`,
  `italic` style when `font.italic()` and `font.pointSize()`, shows it and calls
  `on_change()` once; None (the user canceled) changes nothing.
- A string `fontspec.parse` rejects (a `px` size, an empty string): the control shows
  `default`, logs one WARNING on a `variety` logger at that load, and `save` still returns
  the stored string until a pick.
- Clock page `clock_box`: `clock_enabled` (`QCheckBox`), `clock_font` and
  `clock_date_font` (`QPushButton`; `dialog.find(id)` gives the `FontControl`, entered in
  `dialog.parts`), with the defaults `Serif 70` and `Serif 30`. `bindings.TABLE` holds
  `clock_enabled` (`check`), `clock_font` and `clock_date_font` (`part`), each `fast`;
  `clock_box` is in `bindings.DONE_TABS`.
"""

import logging

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

PAGE = "clock_box"
# FS-03 table (`tests/core/test_fontspec.py`): families × style words × sizes
FAMILIES = ("Segoe UI", "Arial", "Times New Roman")
STYLES = ((False, False, ""), (True, False, " Bold"), (False, True, " Italic"),
          (True, True, " Bold Italic"))
SIZES = (8, 30, 70)


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(conf="")` → a `build_prefs` rig on a `ManualScheduler` with the Clock page
    current and the load guard over; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rigs = []

    def _make(conf=""):
        r = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler())
        rigs.append(r)
        assert PAGE in bindings.DONE_TABS, bindings.DONE_TABS
        r.prefs.select_page(PAGE)
        r.scheduler.advance(bindings.LOADING_MS)
        return r

    yield _make
    for r in rigs:
        r.close()


def _font(family, size, bold=False, italic=False):
    from PySide6.QtGui import QFont

    font = QFont(family, size)
    font.setBold(bold)
    font.setItalic(italic)
    return font


def _apply_other(rig):
    """An apply another control posts: `clock_enabled` toggled, 100 ms."""
    from PySide6.QtWidgets import QCheckBox

    from variety.qt.preferences import bindings

    box = _dialogs.child(rig.prefs, "clock_enabled", QCheckBox)
    box.setChecked(not box.isChecked())
    rig.scheduler.advance(bindings.FAST_MS)


@pytest.mark.parametrize("case", ["untouched", "pick", "cancel", "tail", "px", "every_written"])
def test_fs02_font_control(case, make, monkeypatch, caplog):
    """FS-02. [untouched] `clock_font = Serif 70` in the file: the button shows
    Times New Roman and 70, `find("clock_font")` is a part of `dialog.parts`, and an apply
    of another control leaves the text `Serif 70` in the file. [pick] a click with
    `_blocking.get_font` replaced by one that returns Arial bold 24: it is asked once with
    a `QFont`, the dialog and a title; 0 `write` at 99 ms, one at 100, and the file holds
    `Arial Bold 24`; the button shows Arial and 24. [cancel] the getter returns None: asked
    once, 0 `write` after 5,000 ms, the file's text unchanged. [tail] `Serif 30 @wght=300`
    in the file: the button has a text, and an apply of another control writes the string
    back unchanged. [px] `Sans 12px`: the button shows the default (Times New Roman, 70),
    the load logs one WARNING on a `variety` logger, and an apply of another control
    leaves `Sans 12px` in the file; a pick then writes `Arial 12`. [every_written] for the
    36 fonts of the FS-03 table the string the control holds after the pick is
    `fontspec.format(FontSpec(family, weight, style, size))`: the 24
    of Segoe UI and Arial are `<family>[ Bold][ Italic] <size>`, the 12 of Times New Roman
    carry Pango's family comma; each parses back to the picked family, weight, style and
    size, and `format(parse(s)) == s`; the last one, `Times New Roman, Bold Italic 70`, is
    the option read from the file after 100 ms, and the file's text holds it in ConfigObj's
    double quotes (a value with a comma)."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QPushButton

    from variety.core import fontspec
    from variety.qt import _blocking
    from variety.qt.preferences import bindings

    conf = {"untouched": "clock_font = Serif 70\n", "tail": "clock_font = Serif 30 @wght=300\n",
            "px": "clock_font = Sans 12px\n"}.get(case, "")
    caplog.set_level(logging.DEBUG)
    rig = make(conf)
    dialog = rig.prefs
    button = _dialogs.child(dialog, "clock_font", QPushButton)
    control = dialog.find("clock_font")
    assert control is dialog.parts["clock_font"] and control is not button
    answers, asked = [], []

    def get_font(initial, parent, title):
        asked.append((initial, parent, title))
        return answers.pop(0)

    monkeypatch.setattr(_blocking, "get_font", get_font)
    writes = _prefs.count_writes(monkeypatch)

    def shown():
        return button.text().replace("&&", "&")

    def raw():
        return _prefs.raw_option(rig.conf, "clock_font")

    if case == "untouched":
        assert "Times New Roman" in shown() and "70" in shown(), shown()
        assert control.save("other") == "Serif 70"
        _apply_other(rig)
        assert (len(writes), raw(), asked) == (1, ["Serif 70"], [])
    elif case == "pick":
        assert "Times New Roman" in shown() and "70" in shown(), shown()
        answers.append(_font("Arial", 24, bold=True))
        button.click()
        assert len(asked) == 1 and isinstance(asked[0][0], QFont), asked
        assert asked[0][1] is dialog and asked[0][2].strip(), asked
        rig.scheduler.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0
        rig.scheduler.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
        assert raw() == ["Arial Bold 24"], raw()
        assert _prefs.file_options().clock_font == "Arial Bold 24"
        assert "Arial" in shown() and "24" in shown(), shown()
    elif case == "cancel":
        before = shown()
        answers.append(None)
        button.click()
        rig.scheduler.advance(5000)
        assert (len(asked), len(writes), shown()) == (1, 0, before)
        assert control.save("other") == "Serif 70"
        assert _prefs.file_options().clock_font == "Serif 70"
    elif case == "tail":
        assert shown().strip(), shown()
        assert control.save("other") == "Serif 30 @wght=300"
        _apply_other(rig)
        assert (len(writes), raw()) == (1, ["Serif 30 @wght=300"]), raw()
    elif case == "px":
        with pytest.raises(ValueError):
            fontspec.parse("Sans 12px")
        assert "Times New Roman" in shown() and "70" in shown(), shown()
        warnings = [r for r in caplog.records if r.name.startswith("variety")
                    and r.levelno == logging.WARNING and "Sans 12px" in r.getMessage()]
        assert len(warnings) == 1, [r.getMessage() for r in caplog.records]
        assert control.save("other") == "Sans 12px"
        _apply_other(rig)
        assert (len(writes), raw()) == (1, ["Sans 12px"]), raw()
        answers.append(_font("Arial", 12))
        button.click()
        rig.scheduler.advance(bindings.FAST_MS)
        assert (len(writes), raw()) == (2, ["Arial 12"]), raw()
    else:
        held, specs = {}, {}
        for family in FAMILIES:
            for bold, italic, words in STYLES:
                for size in SIZES:
                    spec = fontspec.FontSpec(family, "bold" if bold else "normal",
                                             "italic" if italic else "normal", size)
                    answers.append(_font(family, size, bold, italic))
                    button.click()
                    want = fontspec.format(spec)
                    comma = "," if family == "Times New Roman" else ""
                    assert want == "%s%s%s %d" % (family, comma, words, size), want
                    held[want] = control.save("other")
                    specs[want] = spec
        assert len(held) == 36 and len(asked) == 36
        assert len([s for s in held if s.startswith("Times New Roman,")]) == 12, sorted(held)
        assert {want: got for want, got in held.items() if want != got} == {}
        assert {s: fontspec.parse(s) for s in held.values()
                if fontspec.parse(s) != specs[s]} == {}
        assert [s for s in held.values() if fontspec.format(fontspec.parse(s)) != s] == []
        rig.scheduler.advance(bindings.FAST_MS)
        # ConfigObj quotes a value that holds a comma and reads it back as one string
        assert (len(writes), raw()) == (1, ['"Times New Roman, Bold Italic 70"']), raw()
        assert _prefs.file_options().clock_font == "Times New Roman, Bold Italic 70"
