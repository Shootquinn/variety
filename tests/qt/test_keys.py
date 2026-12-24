"""KB-01: key events on the dialogs of capture step `7_1` (TP-7.1d; AT-1; standing row Keys;
probe 7l: `QTest.keyClick` moves the focus of a dialog shown offscreen). Harness rules 16,
18: every dialog is shown under the offscreen platform with the watchdog armed; none is run
by `exec`.

`tab_failures(dialog)` (DECLARED, red stage S10e2; 7.2 and 7.3 call it per page). The set is
every visible, enabled child of `dialog` whose `focusPolicy()` holds `TabFocus`. The
expected order is the focus chain (`nextInFocusChain()`, the order `focus_index` numbers)
from the widget that holds the focus once the dialog is shown and active. One line per
defect: no focus widget at the start; a Tab that does not land on the next widget of the
chain; the walk not back at the first widget after one Tab per widget; the same for
Shift+Tab against the reversed chain.
"""

import pytest

from tests.qt import _dialogs
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _label(widget):
    return widget.objectName() or "%s %r" % (_dialogs.qt_class(widget),
                                              getattr(widget, "text", lambda: "")())


def _show(dialog):
    dialog.show()
    dialog.activateWindow()
    spin(timeout=0.05)


def focus_chain(dialog):
    """The widgets of the row's set in focus-chain order, the focus widget first."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget

    members = [w for w in dialog.findChildren(QWidget)
               if w.isVisibleTo(dialog) and w.isEnabled()
               and w.focusPolicy() & Qt.FocusPolicy.TabFocus]
    start = dialog.focusWidget()
    if start not in members:
        return members, None
    chain, widget = [start], start.nextInFocusChain()
    while widget is not start and len(chain) <= len(members):
        if widget in members:
            chain.append(widget)
        widget = widget.nextInFocusChain()
    return chain, start


def tab_failures(dialog):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    chain, start = focus_chain(dialog)
    if start is None:
        return ["no focus widget in the set of %d at the start" % len(chain)]
    out = []
    for label, modifier, order in (
            ("Tab", Qt.KeyboardModifier.NoModifier, chain[1:] + chain[:1]),
            ("Shift+Tab", Qt.KeyboardModifier.ShiftModifier, chain[::-1])):
        start.setFocus()
        spin(timeout=0.02)
        for want in order:
            QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Tab, modifier)
            spin(timeout=0.02)
            got = dialog.focusWidget()
            if got is not want:
                out.append("%s: focus on %s, expected %s" % (
                    label, "nothing" if got is None else _label(got), _label(want)))
                break
    return out


def test_kb01_small(rig):
    """KB-01 [small] (RED-B). Control first, a fixture dialog shown offscreen with a line
    edit, a `QPlainTextEdit` and two buttons: Tab stops in the text box (it takes the key)
    and the row names it; with `setTabChangesFocus(True)` the walk passes, four widgets in
    the chain. Then each of the six dialogs: at least one widget in the set and no line;
    Space on the focused `internet_enabled` of Privacy Notice unchecks it and a second Space
    checks it; Esc hides About."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (QCheckBox, QDialog, QLineEdit, QPlainTextEdit, QPushButton,
                                   QVBoxLayout)

    fixture = QDialog()
    layout = QVBoxLayout(fixture)
    for cls, name in ((QLineEdit, "edit"), (QPlainTextEdit, "text"), (QPushButton, "one"),
                      (QPushButton, "two")):
        widget = cls(fixture)
        widget.setObjectName(name)
        layout.addWidget(widget)
    _show(fixture)
    assert fixture.isActiveWindow(), "the offscreen dialog is not the active window"
    assert len(focus_chain(fixture)[0]) == 4, focus_chain(fixture)
    assert tab_failures(fixture) == ["Tab: focus on text, expected one",
                                     "Shift+Tab: focus on text, expected edit"]
    fixture.findChild(QPlainTextEdit, "text").setTabChangesFocus(True)
    assert tab_failures(fixture) == []
    fixture.close()
    fixture.deleteLater()

    failures, sizes = {}, {}
    for name in _dialogs.DIALOGS:
        dialog = _dialogs.make(name, rig)
        try:
            _show(dialog)
            sizes[name] = len(focus_chain(dialog)[0])
            failures[name] = tab_failures(dialog)
            if name == "privacy":
                check = _dialogs.child(dialog, "internet_enabled", QCheckBox)
                check.setFocus()
                spin(timeout=0.02)
                states = [check.isChecked()]
                for _ in range(2):
                    QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Space)
                    spin(timeout=0.02)
                    states.append(check.isChecked())
                assert states == [True, False, True], states
            if name == "about":
                QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Escape)
                assert spin(lambda: not dialog.isVisible()), "Esc left About visible"
        finally:
            dialog.close()
            dialog.deleteLater()
    assert failures == {name: [] for name in _dialogs.DIALOGS}, failures
    assert all(size >= 1 for size in sizes.values()), sizes
