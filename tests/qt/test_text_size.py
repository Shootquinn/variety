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

"""TS-01..TS-04: the application text size (the Windows "Text size" setting and the two
text-size options; `qapplication.cpp:1365-1371`, `:1754-1762` at Qt `v6.12.1`).

Interface this suite fixes:
- `variety.platform.fake.FakePlatform.set_text_scale(value)`; `text_scale()` returns the value
  (the float 1.0 by default) and records `("text_scale", ())` in `calls`.
- `tests/qt/_builder.py` `build(profile, *, platform=None, scheduler=None, engine=None,
  slideshow=False)`: a collaborator passed in is used as given; a scheduler
  passed in is neither started nor stopped by the rig. The rows pass a `FakePlatform` with
  the text scale set, a `ManualScheduler` and a `FakeEngine` whose `options` is set, since the
  `Shell` applies the factor in `__init__`.
- `variety.qt.shell.TEXT_SIZE_POLL_MS` = 2000.
- `Shell.text_factor()` → float, the one copy of the rule: `facade.options` None, or its
  `text_size_system` True → `platform.text_scale()`; else `text_size_percent / 100`. The two
  are never multiplied.
- `Shell.apply_text_size()`: when the factor differs from the one last applied,
  `QApplication.setFont` with the base family at base point size × factor. The base font is
  `QApplication.font()` at construction, recorded once. It runs in `Shell.__init__`, then on
  a poll every `TEXT_SIZE_POLL_MS` through `scheduler.call_later`, and on a direct call.
  A `platform.text_scale()` that raises: one record at WARNING or above on the `variety`
  logger, the font unchanged, the poll posted again.
- `Shell.close()` cancels the poll and sets the base font again (the application font
  is process state and the `qt` session holds one `QApplication`).
Every row puts the application font of its start back (`base`), also when it fails.
"""

import logging
import types

import pytest

from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

POLL_MS = 2000


@pytest.fixture
def base():
    """The application font before the row; set again after it."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    font = QFont(QApplication.font())
    assert font.pointSizeF() > 0, font.toString()
    yield font
    QApplication.setFont(font)


def _size():
    from PySide6.QtWidgets import QApplication

    return QApplication.font().pointSizeF()


def _options(follow=True, percent=100):
    return types.SimpleNamespace(text_size_system=follow, text_size_percent=percent)


class _Rig:
    """The builder's rig on a `ManualScheduler`, with every handle `call_later` returned."""

    def __init__(self, tmp_path, system=1.0, options=None):
        from tests.qt import _builder
        from variety.core.scheduler import ManualScheduler
        from variety.platform.fake import FakePlatform

        profile = tmp_path / "profile"
        profile.mkdir(parents=True, exist_ok=True)
        self.platform = FakePlatform(str(profile))
        self.platform.set_capabilities(lock_screen=False, slideshow=False)
        self.platform.set_text_scale(system)
        self.scheduler = ManualScheduler()
        self.handles = []
        call_later = self.scheduler.call_later

        def collecting(delay_ms, fn, *args):
            self.handles.append((delay_ms, call_later(delay_ms, fn, *args)))
            return self.handles[-1][1]

        self.scheduler.call_later = collecting
        self.engine = _builder.FakeEngine(self.scheduler)
        self.engine.options = options
        self.rig = _builder.build(profile, platform=self.platform, scheduler=self.scheduler,
                                  engine=self.engine)
        self.shell = self.rig.shell
        assert self.rig.platform is self.platform and self.rig.scheduler is self.scheduler
        assert self.rig.engine is self.engine

    def polls(self):
        """The pending handles posted `TEXT_SIZE_POLL_MS` ahead."""
        return [h for delay, h in self.handles if delay == POLL_MS and h.pending]

    def close(self):
        self.rig.close()


@pytest.mark.parametrize("case", ["startup", "base_once", "no_options", "close", "restore"])
def test_ts01_shell_applies(case, tmp_path, base):
    """TS-01 [startup] system 1.5, options following → after construction the application
    font is the base family at base × 1.5 and `text_factor()` is 1.5; `TEXT_SIZE_POLL_MS` is
    2000. [base_once] 1.5, then 2.25 and `apply_text_size()` → base × 2.25 (a base read from
    the scaled font gives base × 3.375). [no_options] `facade.options` None → the system
    factor. [close] one poll is pending after construction; after `Shell.close()` no handle
    the Shell's parts posted is pending and the font is the base font. [restore] a
    build at 2.25, then `rig.close()` → `QApplication.font()` equals the font read before
    the build."""
    from PySide6.QtWidgets import QApplication

    import variety.qt.shell as shell_mod

    size, family = base.pointSizeF(), base.family()
    if case == "restore":
        before = QApplication.font().toString()
        r = _Rig(tmp_path, system=2.25, options=_options())
        try:
            assert _size() == pytest.approx(size * 2.25)
        finally:
            r.close()
        assert QApplication.font().toString() == before
        return
    r = _Rig(tmp_path, system=1.5, options=None if case == "no_options" else _options())
    try:
        assert shell_mod.TEXT_SIZE_POLL_MS == POLL_MS
        assert r.shell.text_factor() == 1.5
        assert _size() == pytest.approx(size * 1.5), (_size(), size)
        assert QApplication.font().family() == family
        if case == "base_once":
            r.platform.set_text_scale(2.25)
            r.shell.apply_text_size()
            assert _size() == pytest.approx(size * 2.25), (_size(), size)
        elif case == "close":
            assert len(r.polls()) == 1, r.handles
            r.shell.close()
            assert [h for _delay, h in r.handles if h.pending] == [], r.handles
            assert _size() == pytest.approx(size)
    finally:
        r.close()


@pytest.mark.parametrize("own", ["follow", 100, 225])
@pytest.mark.parametrize("system", [1.0, 1.5, 2.25])
def test_ts02_matrix(system, own, tmp_path, base):
    """TS-02 [matrix], 9 cells: system 1.0, 1.5, 2.25 × own follow, 100, 225. Following: the
    font is base × system (the stored percent, 175 in these cells, is not used). Own value:
    base × own / 100, whatever the system factor. Known-bad: the two multiplied (system 1.5,
    own 225 → base × 3.375; the cell expects base × 2.25)."""
    follow = own == "follow"
    r = _Rig(tmp_path, system=system, options=_options(follow, 175 if follow else own))
    try:
        factor = system if follow else own / 100
        assert r.shell.text_factor() == pytest.approx(factor)
        assert _size() == pytest.approx(base.pointSizeF() * factor), (_size(), factor)
    finally:
        r.close()


class _Records(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.records = []

    def emit(self, record):
        self.records.append(record)


def _spy_set_font(monkeypatch):
    """Each `QApplication.setFont` call, by the class or by the instance."""
    from PySide6.QtWidgets import QApplication

    calls, real = [], QApplication.setFont

    def spy(*args):
        calls.append(args)
        return real(*args)

    monkeypatch.setattr(QApplication, "setFont", staticmethod(spy))
    return calls


@pytest.mark.parametrize("case", ["system_change", "option_change", "no_churn", "read_raises"])
def test_ts03_poll(case, tmp_path, base, monkeypatch):
    """TS-03, `ManualScheduler` time. [system_change] the fake goes 1.0 → 1.5: the font is the
    base font 1 ms before one poll period has passed, base × 1.5 at the period. [option_change]
    the options object replaced by one with follow False and 200 → base × 2 at the period.
    [no_churn] (zero) five periods with no change → 0 `QApplication.setFont` calls, with the
    platform read at least five times; then the fake goes to 1.5 and one period later the
    spy holds exactly 1 call and the font is base × 1.5 (the control that the
    spy sees the production call). [read_raises] `text_scale` raising `OSError` for one
    period → one record at WARNING or above, the font unchanged; with the read working
    again the next poll applies 1.5."""
    r = _Rig(tmp_path, system=1.0, options=_options())
    size, sched = base.pointSizeF(), r.scheduler
    try:
        assert _size() == pytest.approx(size)
        if case in ("system_change", "option_change"):
            if case == "system_change":
                r.platform.set_text_scale(1.5)
            else:
                r.engine.options = _options(follow=False, percent=200)
            sched.advance(POLL_MS - 1)
            assert _size() == pytest.approx(size), "applied before one poll period"
            sched.advance(1)
            want = size * (1.5 if case == "system_change" else 2.0)
            assert _size() == pytest.approx(want), (_size(), want)
        elif case == "no_churn":
            calls = _spy_set_font(monkeypatch)
            reads = len([c for c in r.platform.calls if c[0] == "text_scale"])
            sched.advance(5 * POLL_MS)
            assert calls == [], calls
            assert len([c for c in r.platform.calls if c[0] == "text_scale"]) - reads >= 5
            assert len(r.polls()) == 1, r.handles
            r.platform.set_text_scale(1.5)
            sched.advance(POLL_MS)
            assert len(calls) == 1, calls
            assert _size() == pytest.approx(size * 1.5), (_size(), size)
        else:
            log, handler = logging.getLogger("variety"), _Records()

            def boom():
                raise OSError("TS-03 [read_raises]")

            log.addHandler(handler)
            try:
                with monkeypatch.context() as patch:
                    patch.setattr(r.platform, "text_scale", boom)
                    sched.advance(POLL_MS)
            finally:
                log.removeHandler(handler)
            assert len(handler.records) == 1, [x.getMessage() for x in handler.records]
            assert _size() == pytest.approx(size)
            assert len(r.polls()) == 1, r.handles
            r.platform.set_text_scale(1.5)
            sched.advance(POLL_MS)
            assert _size() == pytest.approx(size * 1.5)
    finally:
        r.close()


def _dialog():
    """A dialog of five named children in one column; no fixed size."""
    from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QPushButton, QVBoxLayout

    dialog = QDialog()
    dialog.setObjectName("ts04_dialog")
    layout = QVBoxLayout(dialog)
    for name, cls, text in (("lbl_title", QLabel, "Text size"),
                            ("lbl_long", QLabel, "Follow the Windows text size setting"),
                            ("chk_follow", QCheckBox, "&Follow the system"),
                            ("btn_apply", QPushButton, "Apply"),
                            ("btn_close", QPushButton, "Close")):
        widget = cls(text, dialog)
        widget.setObjectName(name)
        layout.addWidget(widget)
    return dialog


def _clipped(widget):
    """The standard's `text_clipped`: the text's advance exceeds the widget's width."""
    text = widget.text().replace("&", "")
    return widget.fontMetrics().horizontalAdvance(text) > widget.width()


@pytest.mark.parametrize("case", ["relayout", "menu"])
def test_ts04_open_windows(case, tmp_path, base, watchdog):  # noqa: F811
    """TS-04, factor 1.0 → 2.25 by `apply_text_size()`, then a wait of 2 s at most for the
    facts below, each asserted after the wait. [relayout] a
    dialog shown offscreen: a child label's font is base × 2.25, the dialog's `sizeHint()`
    has grown on both axes, its size is at least `minimumSizeHint()` and no child's text is
    clipped (an open window follows inside its layout; the Shell resizes none).
    [menu] the tray `QMenu`'s `font()` is at the target and its `sizeHint()` has grown."""
    from PySide6.QtWidgets import QLabel, QWidget

    r = _Rig(tmp_path, system=1.0, options=_options())
    target = base.pointSizeF() * 2.25
    dialog = None
    try:
        if case == "menu":
            top = r.shell.tray.menu
        else:
            top = dialog = _dialog()
            dialog.show()
            assert spin(dialog.isVisible, 1.0)
        spin(timeout=0.05)
        hint = top.sizeHint()
        r.platform.set_text_scale(2.25)
        r.shell.apply_text_size()

        def settled():
            now = top.sizeHint()
            if not (now.width() > hint.width() and now.height() > hint.height()):
                return False
            if dialog is None:
                return True
            least = dialog.minimumSizeHint()
            named = [w for w in dialog.findChildren(QWidget) if w.objectName()]
            return (dialog.width() >= least.width() and dialog.height() >= least.height()
                    and not any(_clipped(w) for w in named)
                    and all(dialog.rect().contains(w.geometry()) for w in named))

        # The layout follows the font change over posted events; wait
        # for it, 2 s at most (a fixed 50 ms fails with 60,200 widgets alive)
        spin(settled, timeout=2.0)
        grown = top.sizeHint()
        assert grown.width() > hint.width() and grown.height() > hint.height(), (hint, grown)
        if case == "menu":
            assert top.font().pointSizeF() == pytest.approx(target), top.font().toString()
            return
        label = dialog.findChild(QLabel, "lbl_long")
        assert label.font().pointSizeF() == pytest.approx(target), label.font().toString()
        least = dialog.minimumSizeHint()
        assert dialog.width() >= least.width() and dialog.height() >= least.height(), (
            dialog.size(), least)
        children = [w for w in dialog.findChildren(QWidget) if w.objectName()]
        assert len(children) == 5, [w.objectName() for w in children]
        assert [w.objectName() for w in children if _clipped(w)] == []
        assert all(dialog.rect().contains(w.geometry()) for w in children)
    finally:
        if dialog is not None:
            dialog.close()
            dialog.deleteLater()
        r.close()
