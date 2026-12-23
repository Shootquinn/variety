"""Headless shell: the engine with no UI (TP-5.1b; TP-3.3 HL-01..HL-02; SE F-1; W2-SE F-1, F-5,
N-6; W2-SE1 F-4, F-5, N-5). Moved from `variety/core/headless.py` at `[5.1b]`; the host order
is `variety.host.run`.

`py -m variety.headless [--profile <path>] [variety options...]`

`main(argv=None)` builds and starts a `ThreadScheduler` (the shell starts its scheduler;
`host.run` never does, S6), then `sys.exit(host.run(argv, scheduler=..., make_ui=...,
run_loop=...))` with `make_ui` → `HeadlessUIPort(quit_event)` and `run_loop(engine, ui,
platform)` → `wait_loop(engine, quit_event)`. `--quit` (or Ctrl-C) → `engine.on_quit` on the owner →
`UIPort.quit` sets the Event → the wait returns → the host tears down.
`Util.start_force_exit_thread(15)` in `on_quit` stays (upstream).

Importing the module has no side effect; the entry runs under `__main__` (S14 C-53).
"""

import logging
import sys
import threading

from variety import host
from variety.core.scheduler import ThreadScheduler

logger = logging.getLogger("variety")

POLL_S = 0.5
INTERRUPT_WAIT_S = 15


class HeadlessUIPort:
    """UIPort with no UI: each call is logged; the first-run dialogs answer as declined;
    `quit` ends the host's wait."""

    def __init__(self, quit_event):
        self._quit_event = quit_event

    def _log(self, member, *args):
        logger.info("headless ui: %s%r", member, args)

    def notify(self, title, message="", icon=None, important=False):
        self._log("notify", title, message)

    def refresh_tray(self, state):
        self._log("refresh_tray", state.file)

    def alert(self, title, message, *, warning=False):
        self._log("alert", title, message, warning)

    def thumbs_mark_active(self, file, position=None):
        self._log("thumbs_mark_active", file, position)

    def thumbs_add(self, kind, file, *, at_front=False):
        self._log("thumbs_add", kind, file, at_front)

    def thumbs_remove(self, file):
        self._log("thumbs_remove", file)

    def thumbs_toggle(self, kind):
        self._log("thumbs_toggle", kind)

    def thumbs_repaint(self):
        self._log("thumbs_repaint")

    def options_changed(self):
        self._log("options_changed")

    def server_status_changed(self):
        self._log("server_status_changed")

    def add_sources(self, source_type, locations):
        self._log("add_sources", source_type, list(locations))
        return 0

    def show_welcome(self):
        self._log("show_welcome")

    def ask_privacy(self):
        self._log("ask_privacy")
        return False

    def show_preferences(self):
        self._log("show_preferences")

    def quit(self):
        self._log("quit")
        self._quit_event.set()


def wait_loop(engine, quit_event, poll=POLL_S):
    """Wait for `quit_event`. A `KeyboardInterrupt` schedules `engine.on_quit` on the owner once,
    then waits up to `INTERRUPT_WAIT_S` for the quit to land (as at `1e747dd`)."""
    try:
        while not quit_event.wait(poll):
            pass
    except KeyboardInterrupt:
        engine.scheduler.call_soon(engine.on_quit)
        quit_event.wait(INTERRUPT_WAIT_S)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    scheduler = ThreadScheduler()
    scheduler.start()
    quit_event = threading.Event()
    try:
        code = host.run(argv, scheduler=scheduler,
                        make_ui=lambda: HeadlessUIPort(quit_event),
                        run_loop=lambda engine, ui, platform: wait_loop(engine, quit_event))
    finally:
        scheduler.stop(host.STOP_SCHEDULER_S)  # a no-op after host.run; covers --help/--version
    sys.exit(code)


if __name__ == "__main__":
    main()
