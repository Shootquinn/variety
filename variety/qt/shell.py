"""`Shell`: the one owner of the engine-bound Qt parts (TP-7.1a QSH-01..QSH-03, QSH-06, QAL-01;
QO-1; W2-SE1 F-1, F-2, F-4).

`Shell(facade, ui_port, platform, scheduler, app)` is built on the GUI thread after the port,
once, by `variety.qt.app.run_loop`. It builds and holds `tray_icon` (a hidden
`QSystemTrayIcon`), `watcher` (the
`ClipboardWatcher` on `app.clipboard()`) and `tray` (`Tray(facade, platform, scheduler,
tray_icon, self)`), then sets `ui_port.shell` to itself. Each part takes its collaborators by
constructor; a part holds no port and reaches another part through the `Shell` (S6r, F-1).
`alerts` holds every alert box still open. `close()` closes the parts in reverse order: the
alert boxes (each closed and destroyed), the tray (`Tray.close()`: its pending handles
cancelled, the icon hidden), the watcher; a second call does nothing. After `close()` no
scheduler handle that a part posted is pending (S8 FIX-1).

`QtUIPort` forwards its 15 members here, each on the GUI thread:
- `notify(title, message, icon, important)` (TP-7.1b): `tray.hold_visible(NOTIFY_MS +
  HIDE_MARGIN_MS)`, then `tray_icon.showMessage(title, message, Information, NOTIFY_MS)`,
  `Warning` with `important` (upstream urgency LOW / NORMAL, `VarietyWindow.py:1681-1696`);
  the `icon` argument is not used (the balloon shows the tray's icon).
  `QSystemTrayIcon::showMessage` makes no call for a hidden icon (`qsystemtrayicon.cpp:391-397`
  at Qt `v6.12.1`) and the Windows plugin installs no icon without an image
  (`qwindowssystemtrayicon.cpp:266-267`), so the hold comes first: with the `icon` option
  "None" the `Tray` shows the bundled Light icon for the window and hides it after
  (mechanism (i); declared difference NT-1). This is the one `showMessage` call site (NT-06).
  Before the first `refresh_tray` the notification joins `pending`, a list of `(title,
  message, important)` of at most `PENDING_MAX` entries; a later arrival drops the oldest
  entry and logs its title at INFO (mechanism (iii)). When `tray_available()` is False it
  logs the title and message at INFO and returns; the list is not used. `tray_available`,
  `NOTIFY_MS`, `HIDE_MARGIN_MS` and `PENDING_MAX` are names of this module, read at the
  call (the seam the notification rows replace).
- `refresh_tray(state)`: `tray.refresh(state)`; the first one then shows the pending
  notifications in post order.
- `alert(title, message, important=False)`: non-blocking (alert form, ruled S1). One
  `QMessageBox` with OK, icon `Warning` when `important`, else `Information` (upstream
  `VarietyWindow.py:2068`, `:2446`), kept in `alerts` until it emits `finished`, then
  destroyed with `deleteLater()` (S6 FIX-1: a closed box stayed in
  `QApplication.allWidgets()`, 5 widgets an alert), shown with `open()`. The scheduler
  queue is never held by an alert. Declared difference AL-1: in `edit_prefs_file` the editor
  starts while the notice is still on screen.
- `quit()`: logs each pending notification's title at INFO, then ends the application's
  event loop.
- `add_sources`, `show_welcome`, `ask_privacy`, `show_preferences`: log and return (0, None,
  False, None); the dialogs land at 7.1d and 7.2.
- `options_changed`, `server_status_changed` (7.2) and `thumbs_mark_active`, `thumbs_add`,
  `thumbs_remove`, `thumbs_toggle`, `thumbs_repaint` (8.3): log and return until their part
  lands (S6r, F-2).

Members the tray entries call (S6r, F-1): `show_preferences(page=None, focus_current=False)`
(`page` a notebook page id, `"quotes_box"` or `"donate_box"`; `focus_current` for "Where is it
from?", upstream `VarietyWindow.py:342-345`), `show_about()`, `thumbs_toggle(kind)` and
`thumbs_showing(kind)` (False until 8.3).

`run_modal(dialog, *, hold_queue=False)` is the one caller of `_blocking.run_modal` (S6r, F-4;
QSH-06). A modal `exec` inside a scheduler callback holds every posted callback until the
dialog closes, so inside one (`scheduler.in_callback()` True) it raises `RuntimeError` before
the dialog shows, unless `hold_queue=True` (the two first-run dialogs, which run inside
`engine.start`). A scheduler with no `in_callback` is read as not in a callback. It returns
the dialog's code; 0 is the dismiss path for every caller.

One writer (S6r, W2-SE1 F-6): the `Tray` owns the tray icon's image and visibility. `Shell`
calls `show()`, `setIcon` and `hide()` nowhere (S8 FIX-1: `close()` calls `Tray.close()`).
"""

import functools
import logging

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

from variety.qt import _blocking
from variety.qt.clipboard import ClipboardWatcher
from variety.qt.tray import Tray

logger = logging.getLogger("variety")

NOTIFY_MS = 5000  # the balloon time passed to `showMessage`
HIDE_MARGIN_MS = 1000  # the icon stays this long after the balloon time
PENDING_MAX = 8  # notifications kept before the first tray refresh


def tray_available():
    return QSystemTrayIcon.isSystemTrayAvailable()


class Shell:
    def __init__(self, facade, ui_port, platform, scheduler, app):
        self.facade = facade
        self.ui_port = ui_port
        self.platform = platform
        self.scheduler = scheduler
        self.app = app
        self.alerts = []
        self.pending = []
        self._refreshed = False
        self._closed = False
        self.tray_icon = QSystemTrayIcon()
        self.watcher = ClipboardWatcher(facade, app.clipboard(), scheduler)
        self.tray = Tray(facade, platform, scheduler, self.tray_icon, self)
        ui_port.shell = self

    def close(self):
        if self._closed:
            return
        self._closed = True
        for box in list(self.alerts):
            box.close()  # emits `finished`: `_alert_finished` destroys it
            box.deleteLater()  # also a box that emitted nothing
        del self.alerts[:]
        self.tray.close()
        self.watcher.close()

    def run_modal(self, dialog, *, hold_queue=False):
        in_callback = getattr(self.scheduler, "in_callback", None)
        if not hold_queue and in_callback is not None and in_callback():
            raise RuntimeError(
                "Shell.run_modal called inside a scheduler callback: a modal dialog there "
                "holds every posted callback until it closes (pass hold_queue=True to accept "
                "that)")
        return _blocking.run_modal(dialog)

    # ---- members `QtUIPort` forwards to -------------------------------------------------------

    def notify(self, title, message="", icon=None, important=False):
        if not tray_available():
            logger.info("notification (no system tray): %s: %s", title, message)
            return
        if not self._refreshed:
            if len(self.pending) >= PENDING_MAX:
                dropped = self.pending.pop(0)
                logger.info("notification dropped (%d pending before the first tray "
                            "refresh): %s", PENDING_MAX, dropped[0])
            self.pending.append((title, message, important))
            return
        self._show(title, message, important)

    def _show(self, title, message, important):
        self.tray.hold_visible(NOTIFY_MS + HIDE_MARGIN_MS)
        kind = (QSystemTrayIcon.MessageIcon.Warning if important
                else QSystemTrayIcon.MessageIcon.Information)
        self.tray_icon.showMessage(title, message, kind, NOTIFY_MS)

    def refresh_tray(self, state):
        self.tray.refresh(state)
        if not self._refreshed:
            self._refreshed = True
            waiting = list(self.pending)
            del self.pending[:]
            for title, message, important in waiting:
                self._show(title, message, important)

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

    def thumbs_mark_active(self, file, position=None):
        logger.info("qt shell: thumbs_mark_active%r", (file, position))

    def thumbs_add(self, kind, file, at_front=False):
        logger.info("qt shell: thumbs_add%r", (kind, file, at_front))

    def thumbs_remove(self, file):
        logger.info("qt shell: thumbs_remove%r", (file,))

    def thumbs_toggle(self, kind):
        logger.info("qt shell: thumbs_toggle%r", (kind,))

    def thumbs_showing(self, kind):
        return False

    def thumbs_repaint(self):
        logger.info("qt shell: thumbs_repaint()")

    def options_changed(self):
        logger.info("qt shell: options_changed()")

    def server_status_changed(self):
        logger.info("qt shell: server_status_changed()")

    def add_sources(self, source_type, locations):
        logger.info("qt shell: add_sources%r", (source_type, list(locations)))
        return 0

    def show_welcome(self):
        logger.info("qt shell: show_welcome()")

    def ask_privacy(self):
        logger.info("qt shell: ask_privacy()")
        return False

    def show_preferences(self, page=None, focus_current=False):
        logger.info("qt shell: show_preferences%r", (page, focus_current))

    def show_about(self):
        logger.info("qt shell: show_about()")

    def quit(self):
        for title, _message, _important in self.pending:
            logger.info("notification not shown (quit before the first tray refresh): %s",
                        title)
        del self.pending[:]
        logger.info("qt shell: quit()")
        QCoreApplication.quit()
