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

"""QAL-01: the alert form (`variety/qt/ui_port.py` `alert`; callers
`variety/core/commands.py` `edit_prefs_file`, `variety/core/engine.py:1558-1562`).

Interface this suite fixes: `Shell.alert(title, message,
important=False)` builds one `QMessageBox` (window title, text, OK only; icon `Warning` when
`important`, else `Information`), appends it to `Shell.alerts`, calls `open()` and returns None.
The box leaves `Shell.alerts` when it emits `finished`. `QtUIPort.alert(title, message,
warning=...)` forwards to it. Boxes are shown under the offscreen platform only; every row
arms the watchdog.
"""

import pytest

from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    import variety.qt.shell  # noqa: F401 (the row's subject; absent at `f0fece5`)

    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _boxes():
    from PySide6.QtWidgets import QApplication, QMessageBox

    return [w for w in QApplication.topLevelWidgets()
            if isinstance(w, QMessageBox) and w.isVisible()]


def test_qal01_returns(rig):
    """QAL-01 [returns]: `Shell.alert("t", "m")` returns None with one visible `QMessageBox`:
    title "t", text "m", OK only, `Information`; `important=True` → `Warning`;
    `Shell.close()` closes the open boxes and empties `Shell.alerts`."""
    from PySide6.QtWidgets import QMessageBox

    shell = rig.shell
    assert shell.alert("t", "m") is None
    boxes = _boxes()
    assert len(boxes) == 1 and shell.alerts == boxes, (boxes, shell.alerts)
    box = boxes[0]
    assert (box.windowTitle(), box.text()) == ("t", "m"), (box.windowTitle(), box.text())
    assert box.standardButtons() == QMessageBox.StandardButton.Ok, box.standardButtons()
    assert box.icon() == QMessageBox.Icon.Information, box.icon()
    assert shell.alert("t2", "m2", True) is None
    assert len(shell.alerts) == 2 and shell.alerts[0] is box, shell.alerts
    second = shell.alerts[1]
    assert second.isVisible() and second.icon() == QMessageBox.Icon.Warning, second.icon()
    assert second.standardButtons() == QMessageBox.StandardButton.Ok, second.standardButtons()
    shell.close()  # the Shell owns every alert box
    assert _boxes() == [], _boxes()
    assert shell.alerts == [], shell.alerts


def test_qal01_queue_runs(rig):
    """QAL-01 [queue_runs]: a scheduler callback A calls `port.alert(...)` and posts B → A
    returns, then B runs while the box is open. Known-bad control: A2 runs a `QMessageBox` by
    modal `exec` (closed by a 150 ms timer) → B2 runs after A2 returns, with the box closed."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox

    shell, port, scheduler = rig.shell, rig.port, rig.scheduler
    order = []

    def a():
        order.append("A-enter")
        port.alert("t", "m", warning=True)
        scheduler.call_soon(lambda: order.append(("B", [b.isVisible() for b in shell.alerts])))
        order.append("A-exit")

    scheduler.call_soon(a)
    assert spin(lambda: len(order) == 3), order
    assert order == ["A-enter", "A-exit", ("B", [True])], order
    assert shell.alerts[0].icon() == QMessageBox.Icon.Warning, shell.alerts[0].icon()

    modal = QMessageBox(QMessageBox.Icon.Information, "t", "m", QMessageBox.StandardButton.Ok)
    control = []

    def a2():
        control.append("A-enter")
        scheduler.call_soon(lambda: control.append(("B", modal.isVisible())))
        QTimer.singleShot(150, modal.accept)
        modal.exec()
        control.append("A-exit")

    scheduler.call_soon(a2)
    assert spin(lambda: len(control) == 3), control
    assert control == ["A-enter", "A-exit", ("B", False)], control


def test_qal01_two(rig):
    """QAL-01 [two]: two alerts → two visible boxes; OK on the first leaves the second open;
    the window close of the second empties `Shell.alerts`."""
    from PySide6.QtWidgets import QMessageBox

    shell = rig.shell
    shell.alert("one", "1")
    shell.alert("two", "2")
    assert [b.windowTitle() for b in shell.alerts] == ["one", "two"], shell.alerts
    first, second = shell.alerts
    assert first is not second and _boxes() and len(_boxes()) == 2, _boxes()
    first.button(QMessageBox.StandardButton.Ok).click()
    assert spin(lambda: shell.alerts == [second]), shell.alerts
    assert second.isVisible() and not first.isVisible()
    second.close()
    assert spin(lambda: shell.alerts == []), shell.alerts
    assert _boxes() == [], _boxes()


def _widget_census():
    """(count of `QApplication.allWidgets()`, count of `QMessageBox` among them) once the
    deferred deletes have run."""
    import gc

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication, QMessageBox

    spin(timeout=0.05)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    widgets = QApplication.allWidgets()
    return len(widgets), len([w for w in widgets if isinstance(w, QMessageBox)])


def test_qal01_cycles(rig):
    """QAL-01 [cycles]: 20 alerts, each closed by OK, then 3 left open and
    `Shell.close()`. Once the deferred deletes have run, `QApplication.allWidgets()` holds no
    `QMessageBox` and as many widgets as before the first alert. Known-bad: boxes that are
    never deleted leave 20 boxes and 100 widgets after the 20 alerts."""
    from PySide6.QtWidgets import QMessageBox

    shell = rig.shell
    before = _widget_census()
    assert before[1] == 0, before
    for n in range(20):
        shell.alert("t%d" % n, "m")
        box = shell.alerts[-1]
        box.button(QMessageBox.StandardButton.Ok).click()
        del box
        assert spin(lambda: shell.alerts == []), shell.alerts
    after_ok = _widget_census()
    assert after_ok == before, (before, after_ok)
    for n in range(3):
        shell.alert("open%d" % n, "m")
    assert len(_boxes()) == 3, _boxes()
    shell.close()
    after_close = _widget_census()
    assert after_close == before, (before, after_close)
