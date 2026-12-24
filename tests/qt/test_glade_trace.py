"""GT-02: the Glade trace of the six small dialogs (TP-7.1d; NR-4; standard A2, A7; W2-SE1
F-10 d; helper `tests/_harness/glade_trace.py`, TP-7.1c GT-01).

Per dialog, on a built, unshown dialog (`tests/qt/_dialogs.py` `make`):
- the expected set is `_dialogs.entries(name)`: the manifest entries of the dialog's `.ui`
  file and the hand rows whose `source` names that file;
- the widget list is `_dialogs.walk(top)`: the top-level and every child widget, shown or
  hidden, by `objectName` and Qt class. `scripts/qt/capture_screens.py` `sidecar_widgets`
  lists the visible children alone, without the top-level, so it is not the list of this
  row (ER-7 §1d).
[forward]: `missing` and `wrong_class` empty. [reverse]: `extra` empty.
"""

import pytest

from tests.qt import _dialogs
from tests.qt._util import watchdog  # noqa: F401 (fixture)


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _trace(name, top):
    from tests._harness import glade_trace

    return glade_trace.trace(_dialogs.entries(name), _dialogs.walk(top), _dialogs.waivers())


def _control():
    """A hand-built `welcome_dialog`: one manifest widget shown, one hidden, one widget with
    no Glade origin, one Qt-internal name."""
    from PySide6.QtWidgets import QDialog, QLabel, QPushButton

    top = QDialog()
    top.setObjectName("welcome_dialog")
    for cls, name, hidden in ((QPushButton, "continue_button", False), (QLabel, "title", True),
                              (QLabel, "added_by_hand", False), (QLabel, "qt_internal", False),
                              (QPushButton, "message", False)):
        widget = cls(top)
        widget.setObjectName(name)
        widget.setHidden(hidden)
    try:
        return _trace("welcome", top)
    finally:
        top.deleteLater()


@pytest.mark.parametrize("case", ["forward", "reverse"])
@pytest.mark.parametrize("name", list(_dialogs.DIALOGS))
def test_gt02_trace(name, case, rig):
    """GT-02 (RED-B). Control first, the hand-built dialog: `missing` names the four
    manifest widgets it lacks, `extra` names `added_by_hand` alone (a hidden widget counts
    as present, a `qt_` name as no element) and `wrong_class` names `message`, a
    `GtkLabel` built as a `QPushButton`. Then the dialog: [forward] 0 missing, 0 wrong
    class; [reverse] 0 extra."""
    missing, extra, wrong = _control()
    assert missing == ["dialog-action_area1", "image1", "message2", "message3"], missing
    assert extra == ["added_by_hand"], extra
    assert wrong == [("message", "GtkLabel", "QPushButton")], wrong
    top = _dialogs.make(name, rig)
    try:
        assert top.objectName() == _dialogs.DIALOGS[name][2], top.objectName()
        missing, extra, wrong = _trace(name, top)
        if case == "forward":
            assert (missing, wrong) == ([], []), (name, missing, wrong)
        else:
            assert extra == [], (name, extra)
    finally:
        top.deleteLater()
