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

"""The host order shared by every shell.

`run(argv, *, scheduler, make_ui, run_loop, quiet_stream=False) -> int`. The shell
(`variety/headless.py`, `variety/qt/app.py`) builds and starts its scheduler, then calls `run`.
Order:
`parse_options(argv)` → `get_platform()` → `known_folders()` →
`set_profile_path(options.profile, default=folders["config"], profiles=folders["profiles"])` →
the profile directory → `set_current(scheduler)` (never `scheduler.start()`) →
`acquire_instance(profile)`:
- None → `ipc_send(profile, argv)`, with argv `["--preferences"]` when it is empty or holds
  only `--profile` (upstream `gtk_main.py:260-261`); its reply printed, return 0.
  `OSError` (refused, no reply, SID lookup) → one stderr line, return 2.
  `NoInstance` → `acquire_instance` once more; a lock → the host runs as primary (upstream: a
  second Variety with no first one starts); None again → stderr `no running instance`, return 2.
  A forwarding run sets up no logging.
- a lock → logging (stream handler at INFO, DEBUG with `-vv`, WARNING when `quiet_stream` and
  no `-v` (the Qt shell); `<profile>/variety.log`, mode "w"; both handlers
  removed and closed at teardown) → `ui = make_ui()` →
  `VarietyEngine(None, scheduler, ui, platform,
  quote_renderer=QuoteWriter.make_renderer(platform))` → the `headless:` identity log lines →
  `scheduler.call_soon(<engine start>)` → `ipc_serve(profile, make_ipc_handler(engine))` (an
  exception is logged at WARNING; the host runs without IPC) → `run_loop(engine, ui, platform)` →
  `server.close()` → `engine.stop()`.
Then on every path after `set_current(scheduler)`: `scheduler.stop(5)` → `set_current(None)` →
`lock.release()` → the log handlers. The teardown is a `finally` chain: a raise in one step
still runs the rest.

This module owns the process globals that engine code takes by constructor. Importing
it has no side effect. The log lines keep the `headless:` prefix of `1e747dd`; tests read it.
"""

import logging
import os
import sys

from variety.core.engine import VarietyEngine
from variety.core.scheduler import current, set_current
from variety.Options import Options
from variety.QuoteWriter import QuoteWriter
from variety.platform import get_platform
from variety.platform.base import NoInstance, profile_key
from variety.profile import get_profile_path, set_profile_path
from variety.VarietyOptionParser import parse_options

logger = logging.getLogger("variety")

STOP_SCHEDULER_S = 5


def _set_up_logging(verbose, profile, quiet_stream=False):
    """Stream handler (INFO; the headless host keeps INFO on the stream, where tests read it;
    WARNING when `quiet_stream` and `verbose == 0`) and
    `<profile>/variety.log` (upstream `gtk_main.py:187-192`). Returns the handlers added."""
    formatter = logging.Formatter("%(levelname)s: %(asctime)s: %(funcName)s() '%(message)s'")
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    if quiet_stream and verbose == 0:
        handler.setLevel(logging.WARNING)
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose >= 2 else logging.INFO)
    try:
        file_handler = logging.FileHandler(os.path.join(profile, "variety.log"), "w",
                                           encoding="utf-8")
    except OSError:
        logger.exception("Could not create file logger")
        return [handler]
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return [handler, file_handler]


def _close_log(handlers):
    """Remove and close the handlers `_set_up_logging` added."""
    for h in handlers or ():
        logger.removeHandler(h)
        h.close()


def _forwarded_argv(argv, options):
    """Upstream `gtk_main.py:260-261`: no arguments, or `--profile` alone → `--preferences`."""
    if not argv or (options.profile and len(argv) <= 2):
        return ["--preferences"]
    return argv


def make_ipc_handler(engine):
    """The IPC request handler: logs the argv at INFO, `engine.query(argv)` for the
    reply, then `engine.dispatch(argv, False)` on the scheduler; reply `r or ""`. A SystemExit
    (`--help`, `--version`) → ""; any other exception is logged → ""."""
    def handler(argv):
        logger.info("host: ipc request %r", argv)
        try:
            reply = engine.query(argv)
            engine.scheduler.call_soon(engine.dispatch, list(argv), False)
        except SystemExit:
            return ""
        except Exception:
            logger.exception("host: ipc request %r failed", argv)
            return ""
        return reply or ""
    return handler


def run(argv, *, scheduler, make_ui, run_loop, quiet_stream=False):
    argv = list(argv)
    options, _args = parse_options(argv)
    platform = get_platform()
    # Options reads its folder defaults through this platform
    previous_provider = Options.folders_provider
    Options.folders_provider = platform.known_folders
    try:
        return _run_host(argv, options, platform, scheduler, make_ui, run_loop, quiet_stream)
    finally:
        Options.folders_provider = previous_provider


def _run_host(argv, options, platform, scheduler, make_ui, run_loop, quiet_stream):
    folders = platform.known_folders()
    set_profile_path(options.profile, default=folders["config"], profiles=folders["profiles"])
    profile = get_profile_path(expanded=True)
    os.makedirs(profile, exist_ok=True)

    set_current(scheduler)
    lock = None
    log_handlers = None
    try:
        lock = platform.acquire_instance(profile)
        if lock is None:
            try:
                reply = platform.ipc_send(profile, _forwarded_argv(argv, options))
            except NoInstance:
                lock = platform.acquire_instance(profile)
                if lock is None:
                    print("no running instance", file=sys.stderr)
                    return 2
            except OSError as e:
                print("cannot reach the running instance: %s" % " ".join(str(e).split()),
                      file=sys.stderr)
                return 2
            else:
                if reply:
                    print(reply)
                return 0
        log_handlers = _set_up_logging(options.verbose, profile, quiet_stream)
        logger.info("headless: profile %s", get_profile_path())
        return _run_primary(argv, platform, profile, scheduler, make_ui, run_loop)
    finally:
        try:
            scheduler.stop(STOP_SCHEDULER_S)
        finally:
            try:
                set_current(None)
            finally:
                try:
                    if lock is not None:
                        lock.release()
                finally:
                    _close_log(log_handlers)


def _run_primary(argv, platform, profile, scheduler, make_ui, run_loop):
    ui = make_ui()
    engine = VarietyEngine(None, scheduler, ui, platform,
                           quote_renderer=QuoteWriter.make_renderer(platform))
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
            ui.quit()
            return
        logger.info("headless: profile_key(engine.config_folder) == profile_key(get_profile_path()) %s",
                    profile_key(engine.config_folder) == profile_key(get_profile_path()))

    scheduler.call_soon(_start)
    server = None
    try:
        try:
            server = platform.ipc_serve(profile, make_ipc_handler(engine))
        except Exception as e:
            logger.warning("host: ipc_serve failed, running without IPC: %s: %s",
                           type(e).__name__, e)
        run_loop(engine, ui, platform)
    finally:
        try:
            if server is not None:
                server.close()
        finally:
            alive = engine.stop()
            if alive:
                logger.warning("headless: threads still alive after engine.stop(): %s", alive)
    logger.info("headless: stopped")
    return 1 if failed else 0
