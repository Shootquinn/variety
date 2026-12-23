"""`QtUIPort`: the UIPort of the Qt shell (TP-6.3a UP-01, AL-01; `variety/core/ui_port.py`
`UIPort`, 15 members; W2-SE1 N-2).

`QtUIPort(scheduler)` is built without the engine. Every member raises `AssertionError` from an
`if` test unless it runs on the scheduler's owner thread (the GUI thread; Threading rule, the
`ThreadCheckingUIPort` rule at the Qt layer; no `assert` statement, which `python -O` removes,
S16r F-6). `alert` shows `QMessageBox.warning` (`warning=True`, upstream `VarietyWindow.py:2068`)
or `QMessageBox.information` (`:2446`) with OK; `QMessageBox` is a module name here so AL-01 can
replace it. `quit` ends the application's event loop. `refresh_tray` passes the state to
`tray.refresh` once `variety.qt.tray.Tray` has attached itself as `tray` (6.4a); before that it
logs. Members owned by later parts log and return: `thumbs_*` (8.3), `show_preferences` (7.2),
`show_welcome` and `ask_privacy` (7.1; False, as `HeadlessUIPort.ask_privacy`).

Notifications (TP-6.3b NT-01, NT-02; DR-8 default; upstream `VarietyWindow.py:1681-1696`): the
port holds `tray_icon`, a hidden `QSystemTrayIcon` (the 6.4a tray reuses it). `notify` calls
`tray_icon.showMessage(title, message, Information, 5000)`, `Warning` with `important=True`
(upstream urgency LOW / NORMAL); the `icon` argument is not used (the balloon shows the tray's
icon). When `tray_available()` is False, or the icon is hidden, it logs the title and message at
INFO and returns (S14 FIX-1: `QSystemTrayIcon::showMessage` makes no call for a hidden icon,
`qsystemtrayicon.cpp:391-397` at Qt `v6.12.1`). `tray_available()` is the module seam over
`QSystemTrayIcon.isSystemTrayAvailable()`.
"""

import logging
import threading

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

logger = logging.getLogger("variety")

NOTIFY_MS = 5000


def tray_available():
    return QSystemTrayIcon.isSystemTrayAvailable()


class QtUIPort:
    def __init__(self, scheduler):
        self._scheduler = scheduler
        self.tray_icon = QSystemTrayIcon()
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

    def notify(self, title, message="", icon=None, important=False):
        self._on_gui_thread("notify")
        if not tray_available():
            logger.info("notification (no system tray): %s: %s", title, message)
            return
        if not self.tray_icon.isVisible():
            logger.info("notification (tray icon hidden): %s: %s", title, message)
            return
        kind = (QSystemTrayIcon.MessageIcon.Warning if important
                else QSystemTrayIcon.MessageIcon.Information)
        self.tray_icon.showMessage(title, message, kind, NOTIFY_MS)

    def refresh_tray(self, state):
        if self.tray is None:
            self._log("refresh_tray", getattr(state, "file", None))
            return
        self._on_gui_thread("refresh_tray")
        self.tray.refresh(state)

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
