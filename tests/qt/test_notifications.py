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

"""NT-01..NT-06: notifications of the Qt shell (upstream `VarietyWindow.py:1681-1696` at
`07dab4c`; notifications on by default; behaviors (i) and (iii) below).

Interface this suite fixes. `QtUIPort.notify` forwards to `Shell.notify(title, message, icon, important)`
(`variety/qt/shell.py`). `tray_available()` (`QSystemTrayIcon.isSystemTrayAvailable()`),
`NOTIFY_MS` (5000), `HIDE_MARGIN_MS` (1000) and `PENDING_MAX` (8) are module names of
`variety.qt.shell`, read at the call; every row here replaces `tray_available`. The port and
its module hold none of them and the port has no `tray_icon`. `Shell.notify`
reaches `Shell.tray_icon.showMessage(title, message, <MessageIcon>, NOTIFY_MS)`
(`Information`, or `Warning` with `important=True`) only with the icon visible and holding an
image (`qsystemtrayicon.cpp:391-397`, `qwindowssystemtrayicon.cpp:266-267` at Qt `v6.12.1`):
- (i) icon option "None" (`TrayState.icon` None, the tray icon hidden): `notify` calls
  `Tray.hold_visible(NOTIFY_MS + HIDE_MARGIN_MS)`, then `showMessage`. `hold_visible(ms)` sets
  the bundled Light icon when the tray icon has none, calls `icon.show()` and posts
  `scheduler.call_later(ms, <release>)`; the release calls `Tray.icon.hide()`, looked up at
  the call, when the user's choice is still None. A second notification inside the window
  cancels the pending release and posts a new one; a `refresh_tray` that turns the icon on
  cancels it. One writer: a `refresh_tray(icon=None)` inside the window does not hide;
  the release does.
- (iii) before the first `Shell.refresh_tray`: `notify` appends `(title, message, important)`
  to `Shell.pending` (a list, at most `PENDING_MAX` entries; a later arrival drops the oldest
  entry and logs its title at INFO) and calls neither `show()` nor `showMessage`. The first
  `refresh_tray` flushes the list in post order through the same path. `Shell.quit()` with
  entries pending logs each title at INFO.
- `tray_available()` False: `notify` logs the title at INFO and returns; `pending` stays
  empty.
Every row takes its rig from `tests/qt/_builder.py` and replaces `showMessage` on the Shell's
tray icon with a spy that records `isVisible()` and `icon().isNull()` at the call;
`show`, `hide` and `isVisible` are the real ones (offscreen `show()` sets `isVisible()`
True). No native toast (the platform is offscreen, `tests/qt/conftest.py`).
"""

import ast
import logging
import time
from pathlib import Path

import pytest

from tests.qt._util import spin

CLONE = Path(__file__).resolve().parents[2]
QT_PKG = CLONE / "variety" / "qt"
NATIVE = ("winotify", "ctypes", "winrt")
NOTIFY_TEST_MS, MARGIN_TEST_MS = 150, 50  # NT-04, NT-05: the 6 s window as 200 ms
WINDOW_S = (NOTIFY_TEST_MS + MARGIN_TEST_MS) / 1000.0


class _Spy:
    """`showMessage` stand-in: records the arguments and, at the call, the icon's
    `isVisible()` and `icon().isNull()`."""

    def __init__(self, icon=None, fail=False):
        self.calls = []
        self.visible = []
        self.null = []
        self.icon = icon
        self.fail = fail

    def __call__(self, *args, **kwargs):
        if self.fail:
            raise AssertionError("showMessage called: %r %r" % (args, kwargs))
        self.calls.append((args, kwargs))
        self.visible.append(None if self.icon is None else self.icon.isVisible())
        self.null.append(None if self.icon is None else self.icon.icon().isNull())

    def shown(self, count):
        """True when each of `count` calls found the icon visible with an image."""
        return self.visible == [True] * count and self.null == [False] * count


class _Records(logging.Handler):
    """INFO records of the `variety` logger while attached."""

    def __init__(self):
        super().__init__(level=logging.INFO)
        self.records = []

    def emit(self, record):
        self.records.append(record)

    def info(self, text):
        return [r.getMessage() for r in self.records
                if r.levelno == logging.INFO and text in r.getMessage()]


@pytest.fixture
def records():
    """INFO records of the `variety` logger. The level is set with `setLevel`, which clears the
    logger's `isEnabledFor` cache; an attribute patch leaves the answer an earlier test cached
    (`b86b6ae`)."""
    log = logging.getLogger("variety")
    handler = _Records()
    level = log.level
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    yield handler
    log.setLevel(level)
    log.removeHandler(handler)


@pytest.fixture
def rig_spy(tmp_path, monkeypatch):
    """(rig, spy, `variety.qt.shell`): the builder's rig, `tray_available()` True,
    `showMessage` replaced on the Shell's tray icon by a spy that reads the real `isVisible()`
    and `icon()`."""
    import variety.qt.shell as shell_mod

    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    spy = _Spy(r.shell.tray_icon)
    monkeypatch.setattr(r.shell.tray_icon, "showMessage", spy)
    monkeypatch.setattr(shell_mod, "tray_available", lambda: True)
    yield r, spy, shell_mod
    r.close()


@pytest.fixture
def port_spy(rig_spy):
    """(port, spy, `variety.qt.shell`) of `rig_spy`."""
    r, spy, shell_mod = rig_spy
    return r.port, spy, shell_mod


def _state(**fields):
    from variety.core.ui_port import TrayState

    return TrayState(**fields)


def _short_window(monkeypatch, shell_mod):
    """The notification window as 150 ms + 50 ms."""
    monkeypatch.setattr(shell_mod, "NOTIFY_MS", NOTIFY_TEST_MS)
    monkeypatch.setattr(shell_mod, "HIDE_MARGIN_MS", MARGIN_TEST_MS)


def _count_hides(monkeypatch, icon):
    """Replace `icon.hide` with a wrapper that records the time of each call."""
    hides, real = [], icon.hide

    def hide():
        hides.append(time.monotonic())
        real()

    monkeypatch.setattr(icon, "hide", hide)
    return hides


@pytest.mark.parametrize("case", ["plain", "important"])
def test_nt01_notify(case, port_spy):
    """NT-01: after `refresh_tray(TrayState(icon="Light"))`, [plain]
    `notify("t", "m")` → one call `("t", "m", Information, 5000)` with `isVisible()` True and
    `icon().isNull()` False at the call; [important] `important=True` → `Warning`.
    `isVisible` is not patched."""
    from PySide6.QtWidgets import QSystemTrayIcon

    port, spy, shell_mod = port_spy
    assert not hasattr(port, "tray_icon"), "the port holds no part"
    assert shell_mod.NOTIFY_MS == 5000 and shell_mod.HIDE_MARGIN_MS == 1000
    port.refresh_tray(_state(icon="Light"))
    port.notify("t", "m", important=(case == "important"))
    kind = (QSystemTrayIcon.MessageIcon.Warning if case == "important"
            else QSystemTrayIcon.MessageIcon.Information)
    assert spy.calls == [(("t", "m", kind, 5000), {})], spy.calls
    assert spy.shown(1), (spy.visible, spy.null)


@pytest.mark.parametrize("case", ["no_tray", "hidden"])
def test_nt02_no_tray(case, rig_spy, monkeypatch, records):
    """NT-02 [no_tray] `tray_available()` False → INFO line with the title, spy not called (it
    fails on any call), no raise; prints the real offscreen value (False). [hidden] (behavior (i)) after
    `refresh_tray(TrayState(icon=None))` the icon is hidden; `notify("t", "m")` → one spy call
    with `isVisible()` True and a non-null icon at the call (the bundled Light icon)."""
    from PySide6.QtWidgets import QSystemTrayIcon

    r, spy, shell_mod = rig_spy
    icon = r.shell.tray_icon
    if case == "no_tray":
        print("NT-02 offscreen isSystemTrayAvailable() = %r"
              % QSystemTrayIcon.isSystemTrayAvailable())
        failing = _Spy(fail=True)
        monkeypatch.setattr(icon, "showMessage", failing)
        monkeypatch.setattr(shell_mod, "tray_available", lambda: False)
        r.port.refresh_tray(_state(icon="Light"))
        r.port.notify("Title-NT02", "m")
        assert failing.calls == []
        assert records.info("Title-NT02"), [x.getMessage() for x in records.records]
        return
    r.port.refresh_tray(_state(icon=None))
    assert not icon.isVisible()
    r.port.notify("t", "m")
    assert spy.calls == [(("t", "m", QSystemTrayIcon.MessageIcon.Information, 5000), {})], \
        spy.calls
    assert spy.shown(1), (spy.visible, spy.null)
    assert not icon.icon().isNull()


# ---- NT-04: the transient icon (mechanism (i)) ------------------------------------------------

@pytest.mark.parametrize("case", ["rehide", "restart", "turned_on", "refresh_none"])
def test_nt04_transient_icon(case, rig_spy, monkeypatch):
    """NT-04, window 150 ms + 50 ms, icon option "None"; every call finds the icon visible with
    an image. [rehide] one notification → one spy call; one `hide()`, no earlier than the
    window; then `isVisible()` False. [restart] a second notification 30 ms after the first →
    two calls; one `hide()`, no earlier than one window after the second, none in the two
    windows that follow. [turned_on] `refresh_tray(icon="Light")` inside the window → visible
    after the window; no `hide()` runs. [refresh_none] `refresh_tray(icon=None)` one third into the window → no `hide()` then, visible until the
    window ends; one `hide()`, no earlier than the window; hidden after."""
    r, spy, shell_mod = rig_spy
    _short_window(monkeypatch, shell_mod)
    icon, port = r.shell.tray_icon, r.port
    port.refresh_tray(_state(icon=None))
    assert not icon.isVisible()
    hides = _count_hides(monkeypatch, icon)
    posted = time.monotonic()
    port.notify("first", "m")
    assert [c[0][:2] for c in spy.calls] == [("first", "m")], spy.calls
    assert spy.calls[0][0][3] == NOTIFY_TEST_MS, spy.calls
    assert spy.shown(1) and icon.isVisible(), (spy.visible, spy.null)
    if case == "rehide":
        assert spin(lambda: hides, timeout=2), "no hide() within 2 s"
        assert hides[0] - posted >= WINDOW_S - 0.001, hides[0] - posted
        assert not icon.isVisible()
        spin(timeout=2 * WINDOW_S)
        assert len(hides) == 1, hides
    elif case == "restart":
        spin(timeout=0.030)
        assert hides == [], hides
        posted = time.monotonic()
        port.notify("second", "m")
        assert [c[0][0] for c in spy.calls] == ["first", "second"], spy.calls
        assert spy.shown(2), (spy.visible, spy.null)
        assert spin(lambda: hides, timeout=2), "no hide() within 2 s"
        assert hides[0] - posted >= WINDOW_S - 0.001, hides[0] - posted
        assert not icon.isVisible()
        spin(timeout=2 * WINDOW_S)
        assert len(hides) == 1, hides
    elif case == "turned_on":
        spin(timeout=0.020)
        port.refresh_tray(_state(icon="Light"))
        assert icon.isVisible()
        spin(timeout=3 * WINDOW_S)
        assert hides == [], hides
        assert icon.isVisible()
    else:
        spin(timeout=WINDOW_S / 3)
        port.refresh_tray(_state(icon=None))
        assert hides == [] and icon.isVisible(), hides
        assert spin(lambda: hides, timeout=2), "no hide() within 2 s"
        assert hides[0] - posted >= WINDOW_S - 0.001, hides[0] - posted
        assert not icon.isVisible()
        spin(timeout=2 * WINDOW_S)
        assert len(hides) == 1, hides


# ---- NT-05: the pending list (mechanism (iii)) ------------------------------------------------

@pytest.mark.parametrize("case", ["queued", "queued_none", "bound", "no_tray", "quit"])
def test_nt05_pending(case, rig_spy, monkeypatch, records):
    """NT-05, before the first `refresh_tray`; every call finds the icon visible with an image.
    [queued] two notifications → no spy call, no `show()`; after `refresh_tray(icon="Light")`
    → two calls in post order. [queued_none] the same with `icon=None` → two calls; the icon
    is hidden after the window. [bound] 10 notifications → the last 8 shown in order; one INFO
    line per dropped title at the 9th and 10th arrival, none for the other eight. [no_tray]
    (zero) `tray_available()` False → INFO at once, `pending` empty. [quit] `Shell.quit()`
    with 2 pending → one INFO line per title at the quit, spy not called."""
    from PySide6.QtWidgets import QSystemTrayIcon

    r, spy, shell_mod = rig_spy
    _short_window(monkeypatch, shell_mod)
    shell, port, icon = r.shell, r.port, r.shell.tray_icon
    info = QSystemTrayIcon.MessageIcon.Information
    warn = QSystemTrayIcon.MessageIcon.Warning
    if case == "no_tray":
        monkeypatch.setattr(shell_mod, "tray_available", lambda: False)
        port.notify("Title-NT05", "m")
        assert spy.calls == [], spy.calls
        assert records.info("Title-NT05"), [x.getMessage() for x in records.records]
        port.refresh_tray(_state(icon="Light"))
        assert spy.calls == [], spy.calls
        assert shell.pending == [], shell.pending
        return
    if case == "bound":
        for i in range(8):
            port.notify("Title-%d" % i, "m%d" % i)
        del records.records[:]
        for i in (8, 9):
            port.notify("Title-%d" % i, "m%d" % i)
        assert spy.calls == [] and not icon.isVisible(), spy.calls
        dropped = [records.info("Title-%d" % i) for i in (0, 1)]
        assert all(len(lines) == 1 for lines in dropped), \
            (dropped, [x.getMessage() for x in records.records])
        assert not any(records.info("Title-%d" % i) for i in range(2, 8))
        assert len(shell.pending) == 8 and shell_mod.PENDING_MAX == 8, shell.pending
        port.refresh_tray(_state(icon="Light"))
        assert [c[0][:2] for c in spy.calls] == [("Title-%d" % i, "m%d" % i)
                                                 for i in range(2, 10)], spy.calls
        assert spy.shown(8), (spy.visible, spy.null)
        assert shell.pending == [], shell.pending
        return
    port.notify("Title-A", "1")
    port.notify("Title-B", "2", important=True)
    assert spy.calls == [], spy.calls
    assert not icon.isVisible()  # no `show()` before the first refresh
    if case == "quit":
        class _Quit:
            calls = []

            @classmethod
            def quit(cls):
                cls.calls.append("quit")

        monkeypatch.setattr(shell_mod, "QCoreApplication", _Quit)
        del records.records[:]
        port.quit()
        assert _Quit.calls == ["quit"], _Quit.calls
        assert spy.calls == [], spy.calls
        assert len(records.info("Title-A")) == 1 and len(records.info("Title-B")) == 1, \
            [x.getMessage() for x in records.records]
        return
    port.refresh_tray(_state(icon="Light" if case == "queued" else None))
    assert spy.calls == [(("Title-A", "1", info, NOTIFY_TEST_MS), {}),
                         (("Title-B", "2", warn, NOTIFY_TEST_MS), {})], spy.calls
    assert spy.shown(2), (spy.visible, spy.null)
    assert shell.pending == [], shell.pending
    if case == "queued":
        spin(timeout=3 * WINDOW_S)
        assert icon.isVisible()
    else:
        assert spin(lambda: not icon.isVisible(), timeout=2), "icon still visible after 2 s"
    port.notify("Title-C", "3")  # after the first refresh nothing is queued
    assert [c[0][0] for c in spy.calls] == ["Title-A", "Title-B", "Title-C"], spy.calls
    assert spy.shown(3) and shell.pending == [], (spy.visible, spy.null, shell.pending)


# ---- NT-06, NT-03: AST rows -------------------------------------------------------------------

def _show_message_calls(paths, root):
    """`(file, line)` per `.showMessage(` call, `file` relative to `root`."""
    hits = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "showMessage"):
                hits.append((path.relative_to(root).as_posix(), node.lineno))
    return sorted(hits)


def test_nt06_one_call_site(tmp_path):
    """NT-06: control first, a planted module with one `.showMessage(` call → that call, at
    the planted line. Then `variety/qt/**`: exactly one `.showMessage(` call, in `shell.py`."""
    files = sorted(QT_PKG.rglob("*.py"))
    assert files, "no modules under %s" % QT_PKG
    real = _show_message_calls(files, QT_PKG)
    planted = tmp_path / "planted.py"
    planted.write_text("def f(icon):\n    icon.showMessage('t', 'm')\n", encoding="utf-8")
    assert _show_message_calls([planted], tmp_path) == [("planted.py", 2)]
    assert [file for file, _line in real] == ["shell.py"], real


def _native_imports(paths):
    """`<file>:<line>: <module>` for each import of a native-notification binding."""
    hits = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                if top in NATIVE or top.startswith("win32"):
                    hits.append("%s:%d: %s" % (path.name, node.lineno, name))
    return hits


def test_nt03_no_native_notification(tmp_path):
    """NT-03 (invariant): no `winotify`, `ctypes`, `winrt` or `win32*` import under
    `variety/qt/`; control: a planted `import ctypes` → 1 hit."""
    files = sorted(QT_PKG.rglob("*.py"))
    assert files, "no modules under %s" % QT_PKG
    assert _native_imports(files) == [], _native_imports(files)
    planted = tmp_path / "planted.py"
    planted.write_text("import ctypes\n", encoding="utf-8")
    assert _native_imports([planted]) == ["planted.py:1: ctypes"]
