"""NT-01..NT-03: `QtUIPort.notify` (TP-6.3b; DR-8 default; Design Notes DR-8; upstream
`VarietyWindow.py:1681-1696` at `07dab4c`; probe 6e; Manager §4 item 16).

Interface this suite fixes (DECLARED, red stage S11; 7.1a2: the icon and the `notify` body are
the `Shell`'s, the port forwards, the rig is the one of `tests/qt/_builder.py`): the port holds
`tray_icon`, the Shell's hidden `QSystemTrayIcon` (the 6.4a tray reuses it);
`variety.qt.ui_port.tray_available()` returns
`QSystemTrayIcon.isSystemTrayAvailable()` and is the seam NT-01 and NT-02 replace. `notify`
calls `tray_icon.showMessage(title, message, <MessageIcon>, 5000)`: `Information`, or `Warning`
with `important=True`. When `tray_available()` is False, or the tray icon is hidden, it logs the
title at INFO and returns (S14 FIX-1: `QSystemTrayIcon::showMessage` does nothing unless the
icon is visible, `qsystemtrayicon.cpp:391-397` at Qt `v6.12.1`); NT-01 patches `isVisible` True.
Every row replaces `showMessage` on the instance with a spy: no native toast (the platform is
offscreen in any case, `tests/qt/conftest.py`).
"""

import ast
import logging
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
QT_PKG = CLONE / "variety" / "qt"
NATIVE = ("winotify", "ctypes", "winrt")


class _Spy:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, *args, **kwargs):
        if self.fail:
            raise AssertionError("showMessage called: %r %r" % (args, kwargs))
        self.calls.append((args, kwargs))


@pytest.fixture
def port_spy(tmp_path, monkeypatch):
    """(port, spy, ui_port module) of the builder's rig, with `showMessage` replaced on the
    Shell's tray icon (the port's `tray_icon`)."""
    from tests.qt import _builder
    from variety.qt import ui_port as ui_port_mod

    r = _builder.build(tmp_path / "profile")
    spy = _Spy()
    monkeypatch.setattr(r.port.tray_icon, "showMessage", spy)
    yield r.port, spy, ui_port_mod
    r.close()


@pytest.mark.parametrize("case", ["plain", "important"])
def test_nt01_notify(case, port_spy, monkeypatch):
    """NT-01 [plain] `notify("t", "m")` → one call `("t", "m", Information, 5000)`;
    [important] `important=True` → `Warning`."""
    from PySide6.QtWidgets import QSystemTrayIcon

    port, spy, ui_port_mod = port_spy
    monkeypatch.setattr(ui_port_mod, "tray_available", lambda: True)
    monkeypatch.setattr(port.tray_icon, "isVisible", lambda: True)
    port.notify("t", "m", important=(case == "important"))
    kind = (QSystemTrayIcon.MessageIcon.Warning if case == "important"
            else QSystemTrayIcon.MessageIcon.Information)
    assert spy.calls == [(("t", "m", kind, 5000), {})], spy.calls


@pytest.mark.parametrize("case", ["no_tray", "hidden"])
def test_nt02_no_tray(case, port_spy, monkeypatch):
    """NT-02 [no_tray] `tray_available()` False; [hidden] (S14 FIX-1) tray available, icon hidden
    (the port's state after construction) → INFO line with the title, spy not called (it fails
    on any call), no raise. Prints the real offscreen value (P-7 record; probe 6e: False)."""
    from PySide6.QtWidgets import QSystemTrayIcon

    port, _spy, ui_port_mod = port_spy
    print("NT-02 offscreen isSystemTrayAvailable() = %r"
          % QSystemTrayIcon.isSystemTrayAvailable())
    failing = _Spy(fail=True)
    monkeypatch.setattr(port.tray_icon, "showMessage", failing)
    monkeypatch.setattr(ui_port_mod, "tray_available", lambda: case == "hidden")
    if case == "hidden":
        assert not port.tray_icon.isVisible()
    records = []

    class _H(logging.Handler):
        def emit(self, record):
            records.append(record)

    log = logging.getLogger("variety")
    h = _H(level=logging.INFO)
    log.addHandler(h)
    level = log.level
    log.setLevel(logging.INFO)  # `setLevel` clears the `isEnabledFor` cache of the logger
    try:
        port.notify("Title-NT02", "m")
    finally:
        log.setLevel(level)
        log.removeHandler(h)
    assert failing.calls == []
    assert any(r.levelno == logging.INFO and "Title-NT02" in r.getMessage() for r in records), \
        [r.getMessage() for r in records]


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
