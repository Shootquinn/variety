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

"""TR-10 [optimized] child. Run as `python -O tests/_harness/child.py
<this file>`: offscreen, no window. Builds a `QtUIPort` and a `ThumbsModel` on the GUI thread,
then calls `QtUIPort.notify` and `ThumbsModel.deliver` from a second thread. Prints one JSON
line: `optimize` (`sys.flags.optimize`), `assert_removed` (an
`assert False` statement raised nothing), `notify` and `deliver` (the type name of what each
call raised on the second thread, or "none")."""

import json
import sys
import threading

from PySide6.QtWidgets import QApplication

from variety.qt.scheduler import QtScheduler
from variety.qt.thumbs.model import ThumbsModel
from variety.qt.ui_port import QtUIPort

app = QApplication.instance() or QApplication([])
scheduler = QtScheduler()
scheduler.start()
port = QtUIPort(scheduler)
model = ThumbsModel()
generation = model.set_files(["a.png"])

try:
    assert False, "an assert statement runs: the child was not started with -O"
    assert_removed = True
except AssertionError:
    assert_removed = False

raised = {}


def call(name, fn, *args):
    try:
        fn(*args)
        raised[name] = "none"
    except BaseException as e:  # noqa: BLE001 (the row reads the type)
        raised[name] = type(e).__name__


def body():
    call("notify", port.notify, "Variety", "message")
    call("deliver", model.deliver, generation, "a.png", None)


thread = threading.Thread(target=body)
thread.start()
thread.join(10)
scheduler.stop(1)
print(json.dumps({"optimize": sys.flags.optimize, "assert_removed": assert_removed, **raised}))
