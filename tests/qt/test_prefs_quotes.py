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

"""QT-01, CK-01, OC-01 [quotes]: the Quotes and Clock pages of Preferences
(`variety/data/ui/PreferencesVarietyDialog.ui:971-1792` Quotes,
`:1803-1997` Clock, `:64-83` the four adjustments; upstream
`variety/PreferencesVarietyDialog.py:212-234` load, `:320-333` quote source check boxes,
`:1063-1086` apply, `:1170-1176` the interval's sensitivity; `variety/platform/base.py:97-101`
the `fortune` capability). Every dialog is built by `_builder.build_prefs` on a profile
under `tmp_path`; no color or font dialog opens: `_blocking.get_color` is replaced.

Interface this suite fixes, on top of `tests/qt/_prefs.py` and
`tests/qt/test_font_control.py`:
- `bindings.KINDS` holds `value` and `text` (PB-01 [value], [text] in
  `tests/qt/test_prefs_bindings.py`). `bindings.DONE_TABS` holds `clock_box` and
  `quotes_box`.
- Page `quotes_box` holds by `objectName`: `quotes_enabled`, `quotes_change_enabled`,
  `quotes_text_shadow` (`QCheckBox`); `quotes_change_interval_text` (`QLineEdit`) and
  `quotes_change_interval_time_unit` (`QComboBox`, the units of the General page), a `time`
  row with minimum 10 s; `quotes_text_color` and `quotes_bg_color` (`QPushButton` swatches;
  `dialog.find(id)` gives the part, entered in `dialog.parts`); `quotes_font`
  (`QPushButton`, a `FontControl` part); `quotes_bg_opacity`, `quotes_hpos`, `quotes_width`,
  `quotes_vpos` (`QSlider`, horizontal, 0 to 100, single step 1, page step 10; `value`
  rows), each with a `QLabel` `<id>_value` beside it that shows the slider's value (standard
  A7: GtkScale → QSlider + value label); `quotes_authors`, `quotes_tags` (`QLineEdit`,
  `text` rows, `slow`); `quotes_sources_grid` (the part of the `quotes_disabled_sources`
  row) and the labels the manifest lists for the tab.
- Color part: `load(value)` takes the option's three 0-255 components, `save(current)`
  returns a tuple of three `int`. A click asks `_blocking.get_color(<QColor of the held
  color>, <the button's window>, <title>)`; a valid `QColor` is held, shown and followed by
  one `on_change()`; None or an invalid `QColor` changes nothing.
- Quote source grid: at each load, one `QCheckBox` `quote_source_<name>` per plugin of
  `shell.facade.jumble.get_plugins(IQuoteSource)` in that order (no box while `jumble` is
  None), text the plugin's `info["name"]`, tooltip its `info["description"]`, checked when
  the name is not in the loaded list; `save(current)` returns the names of the unchecked
  boxes in box order. The box of the plugin whose class is `FortuneSource` is disabled,
  with its tooltip and checked state as loaded, while `dialog.caps.fortune` is False.
- Page `clock_box`: `clock_enabled` with the manifest's tooltip, the headings and the help
  label `label11` with its two links.
- `PreferencesDialog.options_changed()`: also shows `facade.options.quotes_enabled` and
  `quotes_change_enabled` in their boxes; no apply is posted.
"""

import pytest

from tests.qt import _dialogs, _prefs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

QUOTES, CLOCK = "quotes_box", "clock_box"
SLIDERS = {"quotes_bg_opacity": 55, "quotes_hpos": 100, "quotes_width": 70, "quotes_vpos": 40}


@pytest.fixture
def make(tmp_path, watchdog):  # noqa: F811
    """`make(conf="", page=QUOTES, **kwargs)` → a `build_prefs` rig on a `ManualScheduler`
    with the `QuoteJumble` of `_prefs.quote_fixture` as `engine.jumble`, the dialog
    reloaded, `page` current and the load guard over; every rig is closed at teardown."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.preferences import bindings

    rigs = []

    def _make(conf="", page=QUOTES, **kwargs):
        r = _prefs.rig(tmp_path / "profile", conf=conf, scheduler=ManualScheduler(), **kwargs)
        rigs.append(r)
        assert page in bindings.DONE_TABS, bindings.DONE_TABS
        r.jumble = _prefs.quote_fixture(r)
        r.prefs.select_page(page)
        r.scheduler.advance(bindings.LOADING_MS)
        assert r.prefs.binder.loading is False
        return r

    yield _make
    for r in rigs:
        r.close()


def _source_boxes(dialog):
    from PySide6.QtWidgets import QApplication, QCheckBox

    return [w for w in QApplication.allWidgets()
            if isinstance(w, QCheckBox) and w.objectName().startswith("quote_source_")
            and dialog.isAncestorOf(w)]


def _disabled_sources():
    """The names in the file's `quotes_disabled_sources` (an empty list is written as an
    empty text, which `Options.read` gives back as `[""]`, `variety/Options.py:404`)."""
    return sorted(name for name in _prefs.file_options().quotes_disabled_sources if name)


@pytest.mark.parametrize("case", ["sources", "sources_write", "sources_refresh", "fortune_off",
                                  "color_text", "color_cancel", "sliders"])
def test_qt01_quotes_tab(case, make, monkeypatch):
    """QT-01. [sources] a file with `Fixture B` disabled, the `fortune` capability
    True: `get_plugins` was asked with `IQuoteSource`; one check box per plugin, named
    `quote_source_<name>`, text the name, tooltip the description, `Fixture B` alone
    unchecked, each enabled. [sources_write] `quote_source_Fixture A` unchecked → after 100
    ms the file's list is `Fixture A`; checked again → the list is empty; one `write` each.
    [sources_refresh] 20 `reload()` → the same number of quote source check boxes in
    `QApplication.allWidgets()` once the deferred deletes have run. [fortune_off] the
    capability False (the rig's default, `WindowsPlatform` with no `fortune` tool) and
    `UNIX fortune program` in the file's list: that box is disabled and unchecked with its
    tooltip, the two fixture boxes are enabled; `SENSITIVITY` holds one row for
    `quotes_sources_grid` with no controller and a predicate that gives False, the part's
    `dependents()` is that box, and `Binder.evaluate()` disables it again after a
    `setEnabled(True)`; an apply of `Fixture A` writes both names;
    with the name outside the file's list the box is disabled and checked, and an apply
    leaves the name out. [color_text] a click on `quotes_text_color` with
    `_blocking.get_color` replaced by one that returns (10, 200, 30): asked once with the
    white `QColor` of the default, the dialog and a title; 0 `write` at 99 ms, one at 100;
    the option is a sequence of three `int` 10, 200, 30 and the file's text `10 200 30`.
    The four corner pixels of the icon's pixmap have the color
    of the button palette's role `ButtonText` and its center pixel the option's color,
    before and after the pick; the accessible name is `Text color: <r>, <g>, <b>` of the
    held color; a palette with another `ButtonText` set on the button gives corners of that
    color, and a font of twice the size a wider icon with the same colors.
    [color_cancel] the getter returns None, then an invalid `QColor`: asked twice, 0
    `write` after 5,000 ms, `quotes_bg_color` unchanged. [sliders] each of the four sliders
    is horizontal, 0 to 100, single step 1, page step 10, shows the option's default, and
    the label `<id>_value` holds that number; `setValue(25)` → the label holds 25 and
    after 100 ms the option is 25."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton, QSlider

    from variety.plugins.builtin.quotes.FortuneSource import FortuneSource
    from variety.plugins.IQuoteSource import IQuoteSource
    from variety.qt import _blocking
    from variety.qt.preferences import bindings

    fortune_text = FortuneSource.get_info()["description"]
    if case == "sources":
        rig = make("quotes_disabled_sources = Fixture B\n", fortune=True)
        dialog = rig.prefs
        assert rig.jumble.asked and all(c is IQuoteSource for c in rig.jumble.asked)
        assert dialog.find("quotes_sources_grid") is dialog.parts["quotes_sources_grid"]
        got = {w.objectName(): (w.text().replace("&", ""), w.toolTip(), w.isChecked(),
                                w.isEnabled()) for w in _source_boxes(dialog)}
        assert got == {
            "quote_source_Fixture A": ("Fixture A", "Quotes from A", True, True),
            "quote_source_Fixture B": ("Fixture B", "Quotes from B", False, True),
            "quote_source_" + _prefs.FORTUNE: (_prefs.FORTUNE, fortune_text, True, True)}, got
        assert dialog.find("quotes_sources_grid").dependents() == []
        return
    if case in ("sources_write", "fortune_off"):
        stored = case == "fortune_off"
        rig = make("quotes_disabled_sources = %s\n" % _prefs.FORTUNE if stored else "")
        dialog, clock = rig.prefs, rig.scheduler
        assert dialog.caps.fortune is False
        writes = _prefs.count_writes(monkeypatch)
        box = _dialogs.child(dialog, "quote_source_Fixture A", QCheckBox)
        other = _dialogs.child(dialog, "quote_source_Fixture B", QCheckBox)
        fortune = _dialogs.child(dialog, "quote_source_" + _prefs.FORTUNE, QCheckBox)
        assert (fortune.isEnabled(), fortune.isChecked(), fortune.toolTip()) == (
            False, not stored, fortune_text)
        # `Binder.evaluate()` disables the box through one
        # `SENSITIVITY` row with no controller; the grid part names the box
        grid = dialog.find("quotes_sources_grid")
        rows = [row for row in bindings.SENSITIVITY if row[0] == "quotes_sources_grid"]
        assert [(tuple(row[1]), row[2]({})) for row in rows] == [((), False)], rows
        assert grid.dependents() == [fortune], grid.dependents()
        fortune.setEnabled(True)
        dialog.binder.evaluate()
        assert fortune.isEnabled() is False
        assert (box.isEnabled(), box.isChecked(), other.isEnabled(), other.isChecked()) == (
            True, True, True, True)
        kept = [_prefs.FORTUNE] if stored else []
        box.setChecked(False)
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0
        clock.advance(1)
        assert (len(writes), _disabled_sources()) == (1, sorted(["Fixture A"] + kept))
        box.setChecked(True)
        clock.advance(bindings.FAST_MS)
        assert (len(writes), _disabled_sources()) == (2, kept)
        assert (fortune.isEnabled(), fortune.isChecked()) == (False, not stored)
        return
    if case == "sources_refresh":
        rig = make()
        dialog = rig.prefs
        _dialogs.census()
        before = len(_source_boxes(dialog))
        assert before == 3, before
        for _ in range(20):
            dialog.reload()
        _dialogs.census()
        assert len(_source_boxes(dialog)) == before, len(_source_boxes(dialog))
        return
    rig = make()
    dialog, clock = rig.prefs, rig.scheduler
    writes = _prefs.count_writes(monkeypatch)
    if case == "sliders":
        for name, default in SLIDERS.items():
            slider = _dialogs.child(dialog, name, QSlider)
            label = _dialogs.child(dialog, name + "_value", QLabel)
            assert (slider.orientation(), slider.minimum(), slider.maximum(),
                    slider.singleStep(), slider.pageStep(), slider.value()) == (
                        Qt.Orientation.Horizontal, 0, 100, 1, 10, default), name
            assert str(default) in label.text(), (name, label.text())
            slider.setValue(25)
            assert "25" in label.text() and str(default) not in label.text(), label.text()
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0
        clock.advance(1)
        now = _prefs.file_options()
        assert (len(writes), {name: getattr(now, name) for name in SLIDERS}) == (
            1, dict.fromkeys(SLIDERS, 25))
        return
    answers, asked = [], []

    def get_color(initial, parent, title):
        asked.append((initial, parent, title))
        return answers.pop(0)

    monkeypatch.setattr(_blocking, "get_color", get_color)
    if case == "color_text":
        button = _dialogs.child(dialog, "quotes_text_color", QPushButton)
        assert dialog.find("quotes_text_color") is dialog.parts["quotes_text_color"]

        def swatch():
            """The icon's pixmap: (the colors of its four corner pixels, its center color)."""
            image = button.icon().pixmap(button.iconSize()).toImage()
            right, low = image.width() - 1, image.height() - 1
            assert right >= 2 and low >= 2, (image.width(), image.height())
            corners = {image.pixelColor(x, y).name() for x in (0, right) for y in (0, low)}
            return corners, image.pixelColor(right // 2, low // 2).name()

        # a 1 px frame in the button palette's `ButtonText`; the center holds the option's color
        frame = button.palette().color(QPalette.ColorRole.ButtonText).name()
        assert frame != "#ffffff", frame
        assert swatch() == ({frame}, "#ffffff"), (swatch(), frame)
        assert button.accessibleName() == "Text color: 255, 255, 255", button.accessibleName()
        answers.append(QColor(10, 200, 30))
        button.click()
        assert swatch() == ({frame}, "#0ac81e"), (swatch(), frame)
        assert button.accessibleName() == "Text color: 10, 200, 30", button.accessibleName()
        other = button.palette()
        other.setColor(QPalette.ColorRole.ButtonText, QColor(200, 0, 100))
        button.setPalette(other)  # sends `PaletteChange` to the button
        assert swatch() == ({"#c80064"}, "#0ac81e"), swatch()
        wide = button.iconSize().width()
        larger = button.font()
        larger.setPointSizeF(2 * larger.pointSizeF())
        button.setFont(larger)  # sends `FontChange`
        assert button.iconSize().width() > wide, (wide, button.iconSize())
        assert swatch() == ({"#c80064"}, "#0ac81e"), swatch()
        assert len(asked) == 1 and asked[0][0] == QColor(255, 255, 255), asked
        assert asked[0][1] is dialog and asked[0][2].strip(), asked
        clock.advance(bindings.FAST_MS - 1)
        assert len(writes) == 0
        clock.advance(1)
        assert (len(writes), _prefs.calls(rig, "reload_config")) == (1, 1)
        color = _prefs.file_options().quotes_text_color
        assert list(color) == [10, 200, 30] and all(type(c) is int for c in color), color
        assert _prefs.raw_option(rig.conf, "quotes_text_color") == ["10 200 30"]
        saved = dialog.find("quotes_text_color").save(None)
        assert saved == (10, 200, 30) and all(type(c) is int for c in saved), saved
        return
    button = _dialogs.child(dialog, "quotes_bg_color", QPushButton)
    answers += [None, QColor()]
    assert answers[1].isValid() is False
    button.click()
    button.click()
    clock.advance(5000)
    assert (len(asked), len(writes)) == (2, 0), (asked, writes)
    assert [a[0] for a in asked] == [QColor(80, 80, 80)] * 2, asked
    assert list(_prefs.file_options().quotes_bg_color) == [80, 80, 80]
    assert dialog.find("quotes_bg_color").save(None) == (80, 80, 80)


def _plain(text):
    """The plain text of a label text or a manifest label (Pango or Qt rich text)."""
    from PySide6.QtGui import QTextDocumentFragment

    return " ".join(QTextDocumentFragment.fromHtml(text).toPlainText().split())


@pytest.mark.parametrize("case", ["tooltip", "help"])
def test_ck01_clock_tab(case, make):
    """CK-01 (`.ui:1803-1997`). [tooltip] `clock_enabled` is a `QCheckBox` whose
    text is the manifest label and whose tooltip equals the manifest tooltip of the entry
    with each of its two `~/.config/variety/` replaced by `get_profile_path()`, and holds
    no `~/.config`.
    [help] the labels `label52` (`:1852`) and `label11` (`:1961`) show the manifest
    strings: the plain text of each label equals the plain text of its manifest label, and
    the text of `label11` holds its two link targets; `label28` is the page heading."""
    import json
    import os
    import re

    from PySide6.QtWidgets import QCheckBox, QLabel

    from variety.profile import get_profile_path

    manifest = {e["id"]: e for e in json.loads(_prefs.MANIFEST.read_text(encoding="utf-8"))[
        "entries"] if e["file"] == _prefs.UI and e["tab"] and e["tab"]["id"] == CLOCK}
    rig = make(page=CLOCK)
    dialog = rig.prefs
    if case == "tooltip":
        box = _dialogs.child(dialog, "clock_enabled", QCheckBox)
        entry = manifest["clock_enabled"]
        assert entry["tooltip"] and entry["line"] == 1827, entry
        assert box.text().replace("&", "") == entry["label"]
        # the manifest keeps upstream's text; the Qt tooltip names the
        # profile folder, where both files of the text are on Windows
        posix = "~/.config/variety/"
        assert entry["tooltip"].count(posix) == 2, entry["tooltip"]
        folder = get_profile_path()
        assert folder[-1] in "/\\" and os.path.samefile(folder, rig.conf.parent), folder
        assert box.toolTip() == entry["tooltip"].replace(posix, folder), box.toolTip()
        assert "~/.config" not in box.toolTip() and box.toolTip().count(folder) == 2
        return
    assert (manifest["label52"]["line"], manifest["label11"]["line"]) == (1852, 1961)
    for name in ("label28", "label52", "label11"):
        label = _dialogs.child(dialog, name, QLabel)
        assert _plain(label.text()) == _plain(manifest[name]["label"]), (name, label.text())
    targets = re.findall(r'href="([^"]+)"', manifest["label11"]["label"])
    assert len(targets) == 2, targets
    text = _dialogs.child(dialog, "label11", QLabel).text()
    assert all(target in text for target in targets), text


def test_oc01_engine_side_toggle_quotes(make, monkeypatch):
    """OC-01 [quotes] (`variety/VarietyWindow.py:238-245`;
    `variety/core/commands.py:613-635`). Preferences open, the engine's
    `options.quotes_enabled` and `options.quotes_change_enabled` flipped,
    `ui_port.options_changed()` → both boxes show the engine's values and no apply is
    posted (0 `write` after 1,000 ms, the file unchanged); a later apply of another control
    writes the engine's values."""
    from PySide6.QtWidgets import QCheckBox

    from variety.qt.preferences import bindings

    rig = make("quotes_enabled = True\nquotes_change_enabled = False\n")
    dialog = rig.prefs
    dialog.show()
    enabled = _dialogs.child(dialog, "quotes_enabled", QCheckBox)
    change = _dialogs.child(dialog, "quotes_change_enabled", QCheckBox)
    other = _dialogs.child(dialog, "quotes_text_shadow", QCheckBox)
    writes = _prefs.count_writes(monkeypatch)
    engine = rig.engine.options
    assert (enabled.isChecked(), change.isChecked()) == (True, False)
    assert (engine.quotes_enabled, engine.quotes_change_enabled) == (True, False)
    engine.quotes_enabled, engine.quotes_change_enabled = False, True
    rig.port.options_changed()
    assert (enabled.isChecked(), change.isChecked()) == (False, True)
    rig.scheduler.advance(1000)
    assert len(writes) == 0
    now = _prefs.file_options()
    assert (now.quotes_enabled, now.quotes_change_enabled) == (True, False)
    other.setChecked(not other.isChecked())
    rig.scheduler.advance(bindings.FAST_MS)
    assert len(writes) == 1
    now = _prefs.file_options()
    assert (now.quotes_enabled, now.quotes_change_enabled, now.quotes_text_shadow) == (
        False, True, other.isChecked())


# ---- SL-01 [helper], [font_quotes]; SW-01 ---------------------------------------------------------
# Interface:
# - `page.Page.slider_row(grid, at, name, labels, *, maximum=100, single=1, page=10, scale=1,
#   indent=0)` builds one slider row in the columns `TITLE, LOW, TRACK, VALUE, HIGH` and
#   returns the `QSlider`. Two `QSlider(` calls stand under `variety/qt/preferences/`: the
#   helper in `page.py` and the text size row at `general.py:114` (one row, no end labels).
#   The value label `<name>_value` shows the option value: the position with `scale` 1,
#   `position / scale` with two decimals otherwise.
# - The value label's minimum width is the widest `horizontalAdvance` over the texts the
#   slider's range can show, set at the build and at each `FontChange` of the label.
# - `quotes.REDRAW_ON` holds `QEvent.Type.DevicePixelRatioChange` and `EnabledChange`
#   (SW-02 in `tests/qt/test_prefs_filtering.py`).


def slider_calls(path):
    """The line numbers of the calls `QSlider(...)` (a bare name or the last attribute of a
    chain) in the module `path`."""
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return sorted(node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)
                  and getattr(node.func, "id", getattr(node.func, "attr", None)) == "QSlider")


def _shown(rig, monkeypatch=None):
    """The rig's dialog shown offscreen with the Quotes page laid out; the four sliders and
    their value labels."""
    from PySide6.QtWidgets import QLabel, QSlider

    from tests.qt._util import spin

    dialog = rig.prefs
    dialog.show()
    sliders = [_dialogs.child(dialog, name, QSlider) for name in SLIDERS]
    labels = [_dialogs.child(dialog, name + "_value", QLabel) for name in SLIDERS]
    assert spin(lambda: all(s.isVisible() and s.width() > 0 for s in sliders), 2.0)
    return dialog, sliders, labels


@pytest.mark.parametrize("case", ["helper", "font_quotes"])
def test_sl01_slider_helper(case, make, tmp_path):
    """SL-01 (`variety/qt/preferences/quotes.py:241-254`). [helper]
    control first: a scratch module with two `QSlider(` calls gives their two lines. Then
    `quotes.py`, and `slideshow.py` once it exists, hold no `QSlider(` call, `page.py`
    holds one and `Page` has `slider_row`; on the dialog shown offscreen the four Quotes
    sliders share x and right edge and their value labels share x (the asserts of CS-12
    (d)). [font_quotes] the dialog shown offscreen, the text factor set to 2.25 and applied
    live by `Shell.apply_text_size()`, then a wait of 2 s at most for the labels' font and
    the page layout: the four `<id>_value` labels share x and each
    `minimumWidth()` is at least `fontMetrics().horizontalAdvance("100")` at the new font;
    with every slider at 0 and then at 100 the sliders keep one x and one right edge."""
    from tests.qt._util import spin
    from variety.qt.preferences import page

    preferences = _prefs.CLONE / "variety" / "qt" / "preferences"
    if case == "helper":
        scratch = tmp_path / "scratch.py"
        scratch.write_text("a = QSlider(o, body)\n\n\ndef f():\n    return W.QSlider(o)\n",
                           encoding="utf-8")
        assert slider_calls(scratch) == [1, 5]
        assert slider_calls(preferences / "quotes.py") == []
        if (preferences / "slideshow.py").exists():
            assert slider_calls(preferences / "slideshow.py") == []
        assert len(slider_calls(preferences / "page.py")) == 1
        assert callable(getattr(page.Page, "slider_row", None))
        rig = make()
        dialog, sliders, labels = _shown(rig)
        try:
            edges = {(s.x(), s.x() + s.width()) for s in sliders}
            assert len(edges) == 1, edges
            assert len({label.x() for label in labels}) == 1, [label.x() for label in labels]
        finally:
            dialog.hide()
        return
    rig = make()
    dialog, sliders, labels = _shown(rig)
    try:
        before = labels[0].fontMetrics().horizontalAdvance("100")
        assert all(label.minimumWidth() >= before for label in labels)
        built = [label.minimumWidth() for label in labels]
        rig.platform.set_text_scale(2.25)
        rig.shell.apply_text_size()

        def wide(label):
            return label.fontMetrics().horizontalAdvance("100")

        def settled():
            return (all(wide(label) > before and label.width() >= label.minimumWidth()
                        for label in labels)
                    and len({label.x() for label in labels}) == 1
                    and len({(s.x(), s.x() + s.width()) for s in sliders}) == 1)

        spin(settled, timeout=2.0)
        assert all(wide(label) > before for label in labels), (before, wide(labels[0]))
        assert len({label.x() for label in labels}) == 1, [label.x() for label in labels]
        short = {label.objectName(): (label.minimumWidth(), wide(label)) for label in labels
                 if label.minimumWidth() < wide(label)}
        assert short == {}, short
        edges = []
        for value in (0, 100):
            for slider in sliders:
                slider.setValue(value)
            spin(lambda: all(label.text() == str(value) for label in labels), 2.0)
            spin(lambda: len({(s.x(), s.x() + s.width()) for s in sliders}) == 1, 2.0)
            edges.append({(s.x(), s.x() + s.width()) for s in sliders})
        assert len(edges[0]) == 1 and edges[0] == edges[1], edges
        # back at 1.0 the minimum is the one of the build: `QLabel.sizeHint` grows to the
        # minimum size in force, so the width is measured with none (a width of 45
        # against 18 here without that)
        rig.platform.set_text_scale(1.0)
        rig.shell.apply_text_size()
        spin(lambda: [label.minimumWidth() for label in labels] == built, timeout=2.0)
        assert [label.minimumWidth() for label in labels] == built, built
    finally:
        dialog.hide()


def test_sw01_swatch_ratio_redraw(make):
    """SW-01 [color_ratio] (`variety/qt/preferences/quotes.py:91`, `:136-140`).
    `QEvent.Type.DevicePixelRatioChange` sent to
    `quotes_text_color`: the button's icon is drawn again, so its `cacheKey()` changes; an
    event of a type outside `REDRAW_ON` (`ToolTipChange`; `EnabledChange`
    is inside, SW-02) leaves it."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication, QPushButton

    from variety.qt.preferences import quotes

    rig = make()
    button = _dialogs.child(rig.prefs, "quotes_text_color", QPushButton)
    key = button.icon().cacheKey()
    assert QEvent.Type.ToolTipChange not in quotes.REDRAW_ON
    QApplication.sendEvent(button, QEvent(QEvent.Type.ToolTipChange))
    assert button.icon().cacheKey() == key
    QApplication.sendEvent(button, QEvent(QEvent.Type.DevicePixelRatioChange))
    assert button.icon().cacheKey() != key, quotes.REDRAW_ON
    assert QEvent.Type.DevicePixelRatioChange in quotes.REDRAW_ON


UNIX_SOURCES = ("UNIX fortune program", "Custom Unix Command")


@pytest.mark.parametrize("case", ["default", "stored"])
def test_uq05_unix_sources_hidden(case, make, monkeypatch, tmp_path):
    """UQ-05: `engine.jumble` is the jumble `VarietyEngine._load_jumble()` builds on
    `WindowsPlatform` from the built-in plugins (`tests/core/test_unix_quote_sources.py`),
    then `reload()`. [default] no `quotes_disabled_sources` in the file: no check box for
    `UNIX fortune program` or `Custom Unix Command`, a box for `Local text files`, and no
    box tooltip names `quotes_unix_cmd`. [stored] the file's list names both: the same
    boxes, each checked; `quote_source_Local text files` unchecked → one write and the
    file's list is `Local text files`; checked again → one more write and the list is
    empty."""
    from types import SimpleNamespace

    from PySide6.QtWidgets import QCheckBox

    from variety.core.engine import VarietyEngine
    from variety.platform.windows import WindowsPlatform
    from variety.qt.preferences import bindings

    stored = case == "stored"
    rig = make("quotes_disabled_sources = %s\n" % "|".join(UNIX_SOURCES) if stored else "")
    host = SimpleNamespace(platform=WindowsPlatform(), plugins_folder=str(tmp_path / "plugins"))
    VarietyEngine._load_jumble(host)
    rig.engine.jumble = host.jumble
    dialog, clock = rig.prefs, rig.scheduler
    dialog.reload()
    clock.advance(bindings.LOADING_MS)
    assert dialog.binder.loading is False
    boxes = {w.objectName()[len("quote_source_"):]: w for w in _source_boxes(dialog)}
    assert "Local text files" in boxes, sorted(boxes)
    assert [name for name in UNIX_SOURCES if name in boxes] == [], sorted(boxes)
    assert [n for n, w in boxes.items() if "quotes_unix_cmd" in w.toolTip()] == [], boxes
    assert all(w.isChecked() and w.isEnabled() for w in boxes.values()), sorted(boxes)
    if not stored:
        return
    writes = _prefs.count_writes(monkeypatch)
    local = _dialogs.child(dialog, "quote_source_Local text files", QCheckBox)
    local.setChecked(False)
    clock.advance(bindings.FAST_MS)
    assert (len(writes), _disabled_sources()) == (1, ["Local text files"])
    local.setChecked(True)
    clock.advance(bindings.FAST_MS)
    assert (len(writes), _disabled_sources()) == (2, [])
