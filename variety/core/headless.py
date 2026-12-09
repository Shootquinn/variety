"""Headless host: the engine with no UI (TP-3.3 HL-01..HL-02; SE F-1; W2-SE F-1, F-5, N-6;
W2-SE1 F-4, F-5, N-5).

`py -m variety.core.headless [--profile <path>] [variety options...]`

Order: `set_profile_path(p)` → `set_current(s)` (a `ThreadScheduler`) →
`VarietyEngine(None, s, ui, get_platform())` with a logging UIPort and no quote renderer →
`engine.start(argv)` on the owner thread. `--quit` (or Ctrl-C) → `engine.on_quit` on the
owner → `UIPort.quit` ends the wait → `engine.stop()` → `scheduler.stop()`. The host logs the
platform and scheduler classes and three identity lines (`current() is engine.scheduler`,
`engine.platform is get_platform()`, `profile_key(engine.config_folder) ==
profile_key(--profile)`). `Util.start_force_exit_thread(15)` in `on_quit` stays (upstream).

This is a host: it owns the process globals (W2-F1) that engine code takes by constructor.
Importing the module has no side effect; the entry runs under `__main__` (S14 C-53).
"""

import logging
import os
import sys
import threading

from variety.core.engine import VarietyEngine
from variety.core.scheduler import ThreadScheduler, current, set_current
from variety.platform import get_platform
from variety.platform.base import profile_key
from variety.profile import DEFAULT_PROFILE_PATH, get_profile_path, set_profile_path
from variety.Util import Util
from variety.VarietyOptionParser import parse_options

logger = logging.getLogger("variety")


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


def _set_up_logging(verbose):
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s: %(asctime)s: %(funcName)s() '%(message)s'"))
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose >= 2 else logging.INFO)


def _profile_arg(profile):
    """`--profile` as `set_profile_path` reads it: an absolute path gets forward slashes
    (a name without "/" is a profile name under ~/.config/variety-profiles)."""
    if profile and (os.path.isabs(profile) or os.sep in profile):
        return os.path.abspath(profile).replace(os.sep, "/")
    return profile


def main(argv):
    options, _args = parse_options(argv)
    requested = options.profile or DEFAULT_PROFILE_PATH
    set_profile_path(_profile_arg(options.profile))
    Util.makedirs(get_profile_path())
    _set_up_logging(options.verbose)
    logger.info("headless: profile %s", get_profile_path())

    scheduler = ThreadScheduler()
    set_current(scheduler)
    scheduler.start()
    quit_event = threading.Event()
    engine = VarietyEngine(None, scheduler, HeadlessUIPort(quit_event), get_platform())
    logger.info("headless: platform %s", type(engine.platform).__name__)
    logger.info("headless: scheduler %s", type(engine.scheduler).__name__)
    logger.info("headless: current() is engine.scheduler %s", current() is engine.scheduler)
    logger.info("headless: engine.platform is get_platform() %s",
                engine.platform is get_platform())

    failed = []

    def _start():
        try:
            engine.start(argv)
        except Exception:
            logger.exception("headless: engine.start raised")
            failed.append("start")
            quit_event.set()
            return
        logger.info("headless: profile_key(engine.config_folder) == profile_key(--profile) %s",
                    profile_key(engine.config_folder) == profile_key(requested))

    scheduler.call_soon(_start)
    try:
        while not quit_event.wait(0.5):
            pass
    except KeyboardInterrupt:
        scheduler.call_soon(engine.on_quit)
        quit_event.wait(15)

    alive = engine.stop()
    if alive:
        logger.warning("headless: threads still alive after engine.stop(): %s", alive)
    scheduler.stop(5)
    set_current(None)
    logger.info("headless: stopped")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
