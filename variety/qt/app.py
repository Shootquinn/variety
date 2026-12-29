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

"""Qt shell entry (AP-01, QSH-03).

`main(argv=None)`: the `QApplication` (the existing instance when there is one), a started
`QtScheduler`, then `sys.exit(host.run(argv, scheduler=..., make_ui=lambda: QtUIPort(...),
run_loop=..., quiet_stream=True))`. `host.run` calls `run_loop(engine, ui, platform)`;
`run_loop(engine, ui, platform, app, scheduler)` builds one `Shell(engine, ui, platform,
scheduler, app)`, the owner of every part that needs the engine (`variety/qt/shell.py`; no
engine attribute is read here), then `exec_app(app)`; `Shell.close()` runs when the
loop ends (the tray icon is hidden, the clipboard watcher closed).
The engine starts inside the event loop: `host.run` posts `engine.start` with `call_soon`, which
the GUI thread runs once `exec` spins. `UIPort.quit` ends `exec`; the host tears down.
`--help` and `--version` leave through `parse_options`'s `SystemExit` before any window.
"""

import sys

from PySide6.QtWidgets import QApplication

from variety import host
from variety.qt.scheduler import QtScheduler
from variety.qt.shell import Shell
from variety.qt.ui_port import QtUIPort


def exec_app(app):
    return app.exec()


def run_loop(engine, ui, platform, app, scheduler):
    shell = Shell(engine, ui, platform, scheduler, app)
    try:
        return exec_app(app)
    finally:
        shell.close()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    scheduler = QtScheduler()
    scheduler.start()
    try:
        code = host.run(argv, scheduler=scheduler,
                        make_ui=lambda: QtUIPort(scheduler),
                        run_loop=lambda engine, ui, p: run_loop(engine, ui, p, app, scheduler),
                        quiet_stream=True)
    finally:
        scheduler.stop(host.STOP_SCHEDULER_S)  # a no-op after host.run; covers --help/--version
    sys.exit(code)
