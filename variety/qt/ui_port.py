"""`QtUIPort`: the UIPort of the Qt shell (TP-6.3a UP-01; TP-7.1a QSH-02;
`variety/core/ui_port.py` `UIPort`, 15 members; W2-SE1 N-2, F-2).

`QtUIPort(scheduler)` is built without the engine. Every member raises `AssertionError` from an
`if` test unless it runs on the scheduler's owner thread (the GUI thread; Threading rule, the
`ThreadCheckingUIPort` rule at the Qt layer; no `assert` statement, which `python -O` removes,
S16r F-6).

The port holds three attributes that `variety.qt.shell.Shell` sets when it attaches: `shell`
(None until then), `tray_icon` (the Shell's `QSystemTrayIcon`) and `tray` (set by
`variety.qt.tray.Tray`). Eight members forward to the Shell and return its value: `notify`,
`refresh_tray`, `alert` (`warning` as the Shell's third argument), `add_sources`,
`show_welcome`, `ask_privacy`, `show_preferences`, `quit`. With no Shell attached each logs at
INFO and returns its default (`add_sources` 0, `ask_privacy` False, as
`HeadlessUIPort.ask_privacy`); `alert` shows no box (a box with no owner would hold the
scheduler queue); `quit` still ends the application's event loop (the host's failed-start path,
`variety/host.py` `_start`). Members owned by later parts log and return: `thumbs_*` (8.3).

`tray_available()` is the module seam over `QSystemTrayIcon.isSystemTrayAvailable()` and
`NOTIFY_MS` the balloon time; `Shell.notify` reads both through this module (TP-6.3b NT-01,
NT-02; DR-8 default).
"""

import logging
import threading

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QSystemTrayIcon

logger = logging.getLogger("variety")

NOTIFY_MS = 5000


def tray_available():
    return QSystemTrayIcon.isSystemTrayAvailable()


class QtUIPort:
    def __init__(self, scheduler):
        self._scheduler = scheduler
        self.shell = None
        self.tray_icon = None
        self.tray = None

    def _on_gui_thread(self, member):
        owner = self._scheduler.owner_thread()
        if threading.get_ident() != owner:
            raise AssertionError(
                "QtUIPort.%s called on thread %s; the thread rule requires the GUI thread %s"
                % (member, threading.get_ident(), owner))

    def _log(self, member, *args):
        self._on_gui_thread(member)
        logger.info("qt ui: %s%r", member, args)

    def _attached(self, member, *args):
        """The attached Shell after the thread check; with none, the call is logged at INFO."""
        if self.shell is None:
            self._log(member, *args)
            return None
        self._on_gui_thread(member)
        return self.shell

    def notify(self, title, message="", icon=None, important=False):
        shell = self._attached("notify", title, message)
        if shell is not None:
            shell.notify(title, message, icon, important)

    def refresh_tray(self, state):
        shell = self._attached("refresh_tray", getattr(state, "file", None))
        if shell is not None:
            shell.refresh_tray(state)

    def alert(self, title, message, *, warning=False):
        shell = self._attached("alert", title, message, warning)
        if shell is not None:
            shell.alert(title, message, warning)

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
        shell = self._attached("add_sources", source_type, list(locations))
        return 0 if shell is None else shell.add_sources(source_type, locations)

    def show_welcome(self):
        shell = self._attached("show_welcome")
        if shell is not None:
            shell.show_welcome()

    def ask_privacy(self):
        shell = self._attached("ask_privacy")
        return False if shell is None else shell.ask_privacy()

    def show_preferences(self):
        shell = self._attached("show_preferences")
        if shell is not None:
            shell.show_preferences()

    def quit(self):
        shell = self._attached("quit")
        if shell is None:
            QCoreApplication.quit()
        else:
            shell.quit()
