"""`QtUIPort`: the UIPort of the Qt shell (TP-6.3a UP-01, AL-01; `variety/core/ui_port.py`
`UIPort`, 15 members; W2-SE1 N-2).

`QtUIPort(scheduler)` is built without the engine. Every member asserts that it runs on the
scheduler's owner thread (the GUI thread; Threading rule, the `ThreadCheckingUIPort` rule at the
Qt layer). `alert` shows `QMessageBox.warning` (`warning=True`, upstream `VarietyWindow.py:2068`)
or `QMessageBox.information` (`:2446`) with OK; `QMessageBox` is a module name here so AL-01 can
replace it. `quit` ends the application's event loop. Members owned by later parts log and
return: `notify` (6.3b), `refresh_tray` (6.4a), `thumbs_*` (8.3), `show_preferences` (7.2),
`show_welcome` and `ask_privacy` (7.1; False, as `HeadlessUIPort.ask_privacy`).
"""

import logging
import threading

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMessageBox

logger = logging.getLogger("variety")


class QtUIPort:
    def __init__(self, scheduler):
        self._scheduler = scheduler

    def _on_gui_thread(self, member):
        owner = self._scheduler.owner_thread()
        assert threading.get_ident() == owner, (
            "QtUIPort.%s called on thread %s; the thread rule requires the GUI thread %s"
            % (member, threading.get_ident(), owner))

    def _log(self, member, *args):
        self._on_gui_thread(member)
        logger.info("qt ui: %s%r", member, args)

    def notify(self, title, message="", icon=None, important=False):
        self._log("notify", title, message)

    def refresh_tray(self, state):
        self._log("refresh_tray", getattr(state, "file", None))

    def alert(self, title, message, *, warning=False):
        self._on_gui_thread("alert")
        if warning:
            QMessageBox.warning(None, title, message)  # default button: OK
        else:
            QMessageBox.information(None, title, message)  # default button: OK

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
        QCoreApplication.quit()
