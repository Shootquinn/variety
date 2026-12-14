"""Qt shell entry (TP-6.3a AP-01, N2-01; gameplan 6.3; W2-SE1 F-1, F-2 b, N-2).

`main(argv=None)`: the `QApplication` (the existing instance when there is one), a started
`QtScheduler`, then `sys.exit(host.run(argv, scheduler=..., make_ui=lambda: QtUIPort(...),
run_loop=..., quiet_stream=True))`. `run_loop(engine, app)` builds the parts that need the engine
(the tray at 6.4a; nothing yet), then `exec_app(app)`. The engine starts inside the event loop:
`host.run` posts `engine.start` with `call_soon`, which the GUI thread runs once `exec` spins
(N2-01). `UIPort.quit` ends `exec`; the host tears down. `--help` and `--version` leave through
`parse_options`'s `SystemExit` before any window.
"""

import sys

from PySide6.QtWidgets import QApplication

from variety import host
from variety.qt.scheduler import QtScheduler
from variety.qt.ui_port import QtUIPort


def exec_app(app):
    return app.exec()


def run_loop(engine, app):
    return exec_app(app)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    scheduler = QtScheduler()
    scheduler.start()
    try:
        code = host.run(argv, scheduler=scheduler,
                        make_ui=lambda: QtUIPort(scheduler),
                        run_loop=lambda engine: run_loop(engine, app),
                        quiet_stream=True)
    finally:
        scheduler.stop(host.STOP_SCHEDULER_S)  # a no-op after host.run; covers --help/--version
    sys.exit(code)
