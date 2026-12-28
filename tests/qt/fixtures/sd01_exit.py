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

"""SD-01 [exit] child: thumbnail jobs end before the process exits. Run as
`python tests/_harness/child.py tests/qt/fixtures/sd01_exit.py <profile> <record> [hard]`:
offscreen, no window on the desktop.

`variety.qt.shell.THUMBS_STOP_MS` is 200. `Loader.decode` and the downloads lister
(`variety.core.thumbs.list_downloads`) are each wrapped: set a started event, sleep
`HOLD_S`, append `<name> <time.monotonic()>` to `<record>` (`decode_end`, `list_end`), then
the real call. The rig is `tests.qt._builder.build`. A History window starts one `DecodeJob`;
a Recent Downloads window then replaces it and starts one `ListJob`; both jobs are inside
their sleep (read by a pump on the two events) when `shell.close()` runs. The deadline
passes. The child appends `close <seconds>`, stops the scheduler, appends
`exit <time.monotonic()>` and leaves through `sys.exit(3)`. With `hard` it leaves through
`os._exit(3)`: the red check, no job reaches its end stamp.

Exit code 3 on the path under test; 4 with a `stop <reason>` line when a job did not start.
"""

import os
import sys
import threading
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

import variety.core.thumbs as core_thumbs
import variety.qt.shell as shell_mod
import variety.qt.thumbs.loader as loader_mod
from tests.qt import _builder, _thumbs

HOLD_S = 2.0
profile, record = Path(sys.argv[1]), Path(sys.argv[2])
hard = sys.argv[3:4] == ["hard"]
lock = threading.Lock()
decode_started, list_started = threading.Event(), threading.Event()
decode, lister = loader_mod.Loader.decode, core_thumbs.list_downloads


def stamp(name, value):
    with lock:
        with open(record, "a", encoding="utf-8") as f:
            f.write("%s %r\n" % (name, value))


def held_decode(self, path, breadth, horizontal):
    decode_started.set()
    time.sleep(HOLD_S)
    stamp("decode_end", time.monotonic())
    return decode(self, path, breadth, horizontal)


def held_lister(folder):
    list_started.set()
    time.sleep(HOLD_S)
    stamp("list_end", time.monotonic())
    return lister(folder)


loader_mod.Loader.decode = held_decode
core_thumbs.list_downloads = held_lister
shell_mod.THUMBS_STOP_MS = 200

app = QApplication.instance() or QApplication([])
rig = _builder.build(profile)
(profile / "Downloaded").mkdir(parents=True, exist_ok=True)
_thumbs.equip(rig.engine, rig.profile, used=_thumbs.images(profile / "walls", 1))
rig.shell.thumbs_toggle("history")
if not _thumbs.pump(rig.scheduler, decode_started.is_set, timeout=10.0):
    stamp("stop", "no DecodeJob started")
    sys.exit(4)
rig.shell.thumbs_toggle("downloads")
if not _thumbs.pump(rig.scheduler, list_started.is_set, timeout=10.0):
    stamp("stop", "no ListJob started")
    sys.exit(4)
begin = time.monotonic()
rig.shell.close()
stamp("close", time.monotonic() - begin)
rig.scheduler.stop(1)
stamp("exit", time.monotonic())
if hard:
    os._exit(3)
sys.exit(3)
