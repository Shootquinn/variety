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

"""UP-01: `variety.qt.ui_port.QtUIPort` (members run on the scheduler's owner thread).

Interface this suite fixes: `QtUIPort(scheduler)` (no engine); every member asserts
`threading.get_ident() == scheduler.owner_thread()`. The module binds no `QMessageBox` (the alert box is `Shell.alert`'s, QAL-01); the
stand-in is still set on the module, so a static box call that came back would be recorded.
"""

import threading

import pytest


class _Box:
    """`QMessageBox` stand-in: records `warning` / `information` calls; no dialog."""

    calls = []

    @classmethod
    def warning(cls, *args, **kwargs):
        cls.calls.append(("warning", args, kwargs))

    @classmethod
    def information(cls, *args, **kwargs):
        cls.calls.append(("information", args, kwargs))


@pytest.fixture
def port(monkeypatch):
    from variety.qt import ui_port as ui_port_mod
    from variety.qt.scheduler import QtScheduler

    _Box.calls = []
    monkeypatch.setattr(ui_port_mod, "QMessageBox", _Box, raising=False)
    s = QtScheduler()
    s.start()
    yield ui_port_mod.QtUIPort(s)
    s.stop(1)


def _methods(cls):
    return {n for n, v in vars(cls).items() if callable(v) and not n.startswith("_")}


def test_up01_members():
    """UP-01 [members]: public members equal the `UIPort` protocol's 15 (HM-02 rule)."""
    from variety.core.ui_port import UIPort
    from variety.qt.ui_port import QtUIPort

    want = _methods(UIPort)
    assert len(want) == 15, sorted(want)
    assert _methods(QtUIPort) == want, sorted(_methods(QtUIPort) ^ want)


def test_up01_gui_thread(port):
    """UP-01 [gui_thread] (zero): `notify` on the GUI thread raises nothing."""
    port.notify("Variety", "message")


def test_up01_worker(port):
    """UP-01 [worker] (known-bad): `alert` from a worker thread → `AssertionError` naming the
    thread rule; no dialog call."""
    caught = []

    def body():
        try:
            port.alert("Copy failed", "m", warning=True)
        except BaseException as e:  # noqa: BLE001 (the row reads the type)
            caught.append(e)

    t = threading.Thread(target=body)
    t.start()
    t.join(5)
    assert len(caught) == 1 and isinstance(caught[0], AssertionError), caught
    assert "thread" in str(caught[0]).lower(), str(caught[0])
    assert _Box.calls == [], _Box.calls


# ---- TR-10: thread checks survive `python -O` ---------------------------------------------------

def test_tr10_runtime_check_optimized():
    """TR-10 [optimized]: a `child.py` child started with `-O` (`sys.flags.optimize` 1; an
    `assert False` statement raises nothing there) builds a `QtUIPort` and a `ThumbsModel`.
    `notify` from a second thread raises `AssertionError`, and `ThumbsModel.deliver` from a
    second thread raises it: the thread rule of `variety/qt/ui_port.py:48-53` and
    `variety/qt/thumbs/model.py:108-109` is an `if` test, which `-O` keeps."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    clone = Path(__file__).resolve().parents[2]
    r = subprocess.run([sys.executable, "-O", str(clone / "tests" / "_harness" / "child.py"),
                        str(clone / "tests" / "qt" / "fixtures" / "tr10_optimized.py")],
                       capture_output=True, text=True, timeout=120, cwd=str(clone))
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out == {"optimize": 1, "assert_removed": True, "notify": "AssertionError",
                   "deliver": "AssertionError"}, (out, r.stderr[-2000:])
