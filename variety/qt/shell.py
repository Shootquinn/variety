"""`Shell`: the one owner of the engine-bound Qt parts (TP-7.1a QSH-01..QSH-03, QAL-01; QO-1;
W2-SE1 F-2).

`Shell(facade, ui_port, platform, scheduler, app)` is built on the GUI thread after the port,
once, by `variety.qt.app.run_loop`. It builds and holds `tray_icon` (a hidden
`QSystemTrayIcon`, also set as `ui_port.tray_icon`), `watcher` (the `ClipboardWatcher` on
`app.clipboard()`) and `tray` (the `Tray`, which attaches itself as `ui_port.tray`), then sets
`ui_port.shell` to itself. `alerts` holds every alert box still open. `close()` closes the
parts in reverse order: the alert boxes (each closed and destroyed), the tray icon (hidden),
the watcher; a second call does nothing.

`QtUIPort` forwards 8 members here, each on the GUI thread:
- `notify(title, message, icon, important)`: `tray_icon.showMessage(title, message,
  Information, NOTIFY_MS)`, `Warning` with `important` (upstream urgency LOW / NORMAL,
  `VarietyWindow.py:1681-1696`); the `icon` argument is not used (the balloon shows the tray's
  icon). When `ui_port.tray_available()` is False, or the icon is hidden, it logs the title and
  message at INFO and returns (S14 FIX-1: `QSystemTrayIcon::showMessage` makes no call for a
  hidden icon, `qsystemtrayicon.cpp:391-397` at Qt `v6.12.1`). `tray_available` and
  `NOTIFY_MS` are read through `variety.qt.ui_port`, the seam the notification rows replace.
- `refresh_tray(state)`: `tray.refresh(state)`.
- `alert(title, message, important=False)`: non-blocking (alert form, ruled S1). One
  `QMessageBox` with OK, icon `Warning` when `important`, else `Information` (upstream
  `VarietyWindow.py:2068`, `:2446`), kept in `alerts` until it emits `finished`, then
  destroyed with `deleteLater()` (S6 FIX-1: a closed box stayed in
  `QApplication.allWidgets()`, 5 widgets an alert), shown with `open()`. The scheduler
  queue is never held by an alert. Declared difference AL-1: in
  `edit_prefs_file` the editor starts while the notice is still on screen.
- `quit()`: ends the application's event loop.
- `add_sources`, `show_welcome`, `ask_privacy`, `show_preferences`: log and return (0, None,
  False, None); the dialogs land at 7.1d and 7.2.
"""

import functools
import logging

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

from variety.qt import ui_port as ui_port_mod
from variety.qt.clipboard import ClipboardWatcher
from variety.qt.tray import Tray

logger = logging.getLogger("variety")


class Shell:
    def __init__(self, facade, ui_port, platform, scheduler, app):
        self.facade = facade
        self.ui_port = ui_port
        self.platform = platform
        self.scheduler = scheduler
        self.app = app
        self.alerts = []
        self._closed = False
        self.tray_icon = QSystemTrayIcon()
        ui_port.tray_icon = self.tray_icon
        self.watcher = ClipboardWatcher(facade, app.clipboard(), scheduler)
        self.tray = Tray(facade, ui_port, platform)
        ui_port.shell = self

    def close(self):
        if self._closed:
            return
        self._closed = True
        for box in list(self.alerts):
            box.close()  # emits `finished`: `_alert_finished` destroys it
            box.deleteLater()  # also a box that emitted nothing
        del self.alerts[:]
        self.tray_icon.hide()
        self.watcher.close()

    # ---- members `QtUIPort` forwards to -------------------------------------------------------

    def notify(self, title, message="", icon=None, important=False):
        if not ui_port_mod.tray_available():
            logger.info("notification (no system tray): %s: %s", title, message)
            return
        if not self.tray_icon.isVisible():
            logger.info("notification (tray icon hidden): %s: %s", title, message)
            return
        kind = (QSystemTrayIcon.MessageIcon.Warning if important
                else QSystemTrayIcon.MessageIcon.Information)
        self.tray_icon.showMessage(title, message, kind, ui_port_mod.NOTIFY_MS)

    def refresh_tray(self, state):
        self.tray.refresh(state)

    def alert(self, title, message, important=False):
        icon = QMessageBox.Icon.Warning if important else QMessageBox.Icon.Information
        box = QMessageBox(icon, title, message, QMessageBox.StandardButton.Ok)
        box.finished.connect(functools.partial(self._alert_finished, box))
        self.alerts.append(box)
        box.open()

    def _alert_finished(self, box, _code=None):
        if box in self.alerts:
            self.alerts.remove(box)
            box.deleteLater()

    def add_sources(self, source_type, locations):
        logger.info("qt shell: add_sources%r", (source_type, list(locations)))
        return 0

    def show_welcome(self):
        logger.info("qt shell: show_welcome()")

    def ask_privacy(self):
        logger.info("qt shell: ask_privacy()")
        return False

    def show_preferences(self):
        logger.info("qt shell: show_preferences()")

    def quit(self):
        logger.info("qt shell: quit()")
        QCoreApplication.quit()
