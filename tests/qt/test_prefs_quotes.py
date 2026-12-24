"""QT-01, CK-01, OC-01 [quotes]: the Quotes and Clock pages of Preferences (TP-7.3, `[7.3a]`
Clock, `[7.3b]` Quotes; `variety/data/ui/PreferencesVarietyDialog.ui:971-1792` Quotes,
`:1803-1997` Clock, `:64-83` the four adjustments; upstream
`variety/PreferencesVarietyDialog.py:212-234` load, `:320-333` quote source check boxes,
`:1063-1086` apply, `:1170-1176` the interval's sensitivity; `variety/platform/base.py:82-86`
the `fortune` capability; N-2). Every dialog is built by `_builder.build_prefs` on a profile
under `tmp_path`; no color or font dialog opens: `_blocking.get_color` is replaced.

Interface this suite fixes (DECLARED, red stage S15c), on top of `tests/qt/_prefs.py` and
`tests/qt/test_font_control.py`:
- `bindings.KINDS` gains `value` and `text` (review S14 FIX-87; PB-01 [value], [text] in
  `tests/qt/test_prefs_bindings.py`). `bindings.DONE_TABS` gains `clock_box` at `[7.3a]` and
  `quotes_box` at `[7.3b]`.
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


def _plain(text):
    """The plain text of a label text or a manifest label (Pango or Qt rich text)."""
    from PySide6.QtGui import QTextDocumentFragment

    return " ".join(QTextDocumentFragment.fromHtml(text).toPlainText().split())


@pytest.mark.parametrize("case", ["tooltip", "help"])
def test_ck01_clock_tab(case, make):
    """CK-01 (RED-B; `.ui:1803-1997`). [tooltip] `clock_enabled` is a `QCheckBox` whose
    text is the manifest label and whose tooltip equals the manifest tooltip of the entry
    with each of its two `~/.config/variety/` replaced by `get_profile_path()`, and holds
    no `~/.config` (review S16 FIX-105).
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
        # review S16 FIX-105: the manifest keeps upstream's text; the Qt tooltip names the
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
