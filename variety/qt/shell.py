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
- `show_welcome()` (TP-7.1d; upstream `VarietyWindow.py:2414-2424`): the Welcome dialog,
  modal through `run_modal(dialog, hold_queue=True)`, destroyed after; returns None.
- `ask_privacy()` (`VarietyWindow.py:2426-2443`): the Privacy Notice dialog the same way;
  returns the `internet_enabled` state when the dialog was accepted. `reject_button`, the
  window's close button and code 0 (the application quit with the dialog open) raise
  `PrivacyRejected`, which passes through `engine.start` to the host's start handler: the
  process exits 1 and `.firstrun` is not written (upstream `sys.exit(1)`, `:2433-2435`).
- `show_preferences(page=None, focus_current=False)` (TP-7.2a PSP-01; upstream
  `VarietyWindow.py:229-243` at `07dab4c`): the Preferences dialog through
  `_open_once("preferences", ...)`, non-modal. A request while the dialog is hidden calls
  its `reload()` first; a request while it is visible raises it with its controls as they
  are. `page` selects that notebook page. `focus_current` (`[7.2b2]`; upstream
  `VarietyWindow.py:2019-2027` at `07dab4c`): with `facade.get_source()` None, one
  `facade.show_notification("Current wallpaper is not in the image sources")` and no
  dialog; else the dialog's `focus_source(source)` after the show.
- `preferences(create=True)` (review S14 FIX-65; W2-SE2 F-1): the Preferences dialog, the
  `preferences` window of `_windows`. The first call builds it unshown, linked to
  `open_url`; this is the one call of `PreferencesDialog(` (QB-02), and the test builder and
  `capture_screens.py` take the dialog here. With `create=False` and no dialog: None.
- `server_status_changed()`: the open Preferences dialog shows the status message again
  (`update_status()`); with no dialog nothing is done.
- `add_sources(source_type, locations) -> int` (`[7.2b2]`): the Preferences dialog's
  `add_sources`, the dialog built unshown when there is none.
- `options_changed()` (`[7.2b1]`, OC-01): the Preferences dialog, when one is built, shows
  the engine's `change_enabled` (`PreferencesDialog.options_changed`); no apply is posted.
- `thumbs_toggle(kind)`, `thumbs_showing(kind)`, `thumbs_add`, `thumbs_remove`,
  `thumbs_mark_active`, `thumbs_repaint` (TP-8.3 `[8.3a3]`): one thumbnail window,
  `_windows["thumbs"]`, built here with the Shell's scheduler (the carrier's owner). A show
  destroys the window before it; a toggle ends with `facade.update_indicator`; a mark set
  with no window applies at the next show. A dropped window is stopped and hidden at once
  and deleted from a posted call. From `[8.3b1]`: a left click on a row calls
  `facade.move_to_history_position(row)` for the history kind, else
  `facade.set_wallpaper(file)`; the window's close is `thumbs_hide(force=True)`.
  `thumbs_hide(force=False)` leaves a pinned window (Preferences close).
  `thumbs_preview(rows, first=None)` shows the images of those sources table rows as kind
  None, unpinned, after a forced hide (upstream `PreferencesVarietyDialog.py:841-887`).
  `show_preferences(file=)` focuses the source of that file, and the preview shows the
  file first (upstream `focus_in_preferences(widget, file)`). From `[8.3b2]`: the
  window's context menu is `variety.qt.thumbs.menu.build_menu(window, shell, file)`;
  `thumbs_set_option(field, value)` writes one `ui.conf` value and repaints.
- `close()` calls `shutdown()`, `hide()` and `deleteLater()` on each window of `_windows`
  (SD-1): a load is stopped before its window is deleted.

Pool owner (TP-8.3 `[8.3] fix`; review S17r; W2-SE1 F-1). `pool` is the one `QThreadPool` of
`variety/qt/**` (QB-02), built here as a child of the application with
`setMaxThreadCount(THUMBS_THREADS)` and passed by constructor to each `ThumbsWindow` and its
`Loader`. `_thumbs_drop` stops a window's loader and returns; it waits for no job.

Close order. `close()`: the text-size poll and the font; the alert boxes; `tray.close()`
(the icon leaves before any wait); `pool.clear()`; `pool.waitForDone(THUMBS_STOP_MS)`, the
one pool wait of `variety/qt/**`; when it returns False, one WARNING with
`pool.activeThreadCount()`; then `shutdown()`, `hide()` and `deleteLater()` on each window,
so the cancel inside `Loader.stop()` takes the handles the jobs posted during the wait; the
retired windows; `watcher.close()`; when the wait returned True, `pool.deleteLater()`.
After a passed deadline the pool stays a child of the application: `~QThreadPool` waits
with no deadline (`qthreadpool.cpp:481-487` at Qt `v6.12.1`), and it then runs when the
application object goes, after `host.run` closed the IPC server, stopped the engine and
released the instance lock. The release of the `Shell` object runs no pool destructor. A
job that ends after the deadline posts to a stopped scheduler (`Loader.post` swallows
`SchedulerStopped`) or to a stopped loader (`Loader._deliver` drops it).

Members the tray entries call (S6r, F-1): `show_preferences(page=None, focus_current=False)`
(`page` a notebook page id, `"quotes_box"` or `"donate_box"`; `focus_current` for "Where is it
from?", upstream `VarietyWindow.py:342-345`), `show_about()`, `thumbs_toggle(kind)` and
`thumbs_showing(kind)` (False until 8.3).

Window route (TP-7.1d; ruled S6r; W2-SE1 F-3, F-4). `_windows` maps a name to its top-level
window. `_open_once(name, factory)` builds the window at the first request and shows,
raises and activates it at every request (upstream `VarietyWindow.py:185-200`).
`show_about()` is `_open_once("about", ...)`, non-modal. A top-level window class is
constructed in this module only (QB-02) and has no parent. Every dialog's
`link_activated` is connected to `open_url`, which calls `Platform.open_url` and logs an
`OSError` or `ValueError` at WARNING. `close()` hides and destroys every window of
`_windows` (`deleteLater()`) and empties the map; `hide()` runs no close handler, so
nothing is applied or written and no engine member is called. The pending apply and the
load guard of the Preferences dialog are canceled first (`Binder.close()`).

`run_modal(dialog, *, hold_queue=False)` is the one caller of `_blocking.run_modal` (S6r, F-4;
QSH-06). A modal `exec` inside a scheduler callback holds every posted callback until the
dialog closes, so inside one (`scheduler.in_callback()` True) it raises `RuntimeError` before
the dialog shows, unless `hold_queue=True` (the two first-run dialogs, which run inside
`engine.start`). A scheduler with no `in_callback` is read as not in a callback. It returns
the dialog's code; 0 is the dismiss path for every caller.

Text size (TP-7.1e TS-01..TS-04; [Q-20]; seam ruling TS-1). Qt 6.12.1 does not apply the
Windows "Text size" setting (probe 7f), so the `Shell` sets the application font. It records
the base font (`QApplication.font()`) once at construction. `text_factor()` is the one copy
of the rule: `facade.options` None, or its `text_size_system` True → `platform.text_scale()`;
else `text_size_percent / 100`; the two are never multiplied. `apply_text_size()` calls
`QApplication.setFont` with the base family at base point size × factor when the factor
differs from the one last applied; this is the one application `setFont` site (QB-05). It
runs at the end of `__init__`, on a poll every `TEXT_SIZE_POLL_MS` through
`scheduler.call_later` (one handle pending at a time; no Qt signal names a text-size change)
and on a direct call (`bindings.save`, 7.2b). A read that raises logs one WARNING, leaves the
font and posts the next poll. An open window follows inside its layout; the `Shell` resizes
none (probe 7j). `close()` cancels the poll and sets the base font again (W2-SE1 F-12: the
application font is process state).

One writer (S6r, W2-SE1 F-6): the `Tray` owns the tray icon's image and visibility. `Shell`
calls `show()`, `setIcon` and `hide()` nowhere (S8 FIX-1: `close()` calls `Tray.close()`).
"""

import functools
import logging

from PySide6.QtCore import QCoreApplication, QThreadPool
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QSystemTrayIcon

from variety.core import thumbs as core_thumbs
from variety.Options import Options
from variety.qt import _blocking
from variety.qt.clipboard import ClipboardWatcher
from variety.qt.dialogs import about, privacy, welcome
from variety.qt.preferences.dialog import PreferencesDialog
from variety.qt.thumbs import menu as thumbs_menu
from variety.qt.thumbs.window import ThumbsWindow
from variety.qt.tray import Tray
from variety.Util import _

logger = logging.getLogger("variety")

NOTIFY_MS = 5000  # the balloon time passed to `showMessage`
HIDE_MARGIN_MS = 1000  # the icon stays this long after the balloon time
PENDING_MAX = 8  # notifications kept before the first tray refresh
TEXT_SIZE_POLL_MS = 2000  # the period of the text-size poll
THUMBS_KINDS = ("history", "downloads", "selector")
THUMBS_THREADS = 4  # decode threads of the one pool (upstream decodes on one thread)
THUMBS_STOP_MS = 5000  # `close()` waits this long for running jobs (`host.STOP_SCHEDULER_S`)


def tray_available():
    return QSystemTrayIcon.isSystemTrayAvailable()


class PrivacyRejected(Exception):
    """The Privacy Notice was rejected or closed: the start ends, exit code 1."""


class Shell:
    def __init__(self, facade, ui_port, platform, scheduler, app):
        self.facade = facade
        self.ui_port = ui_port
        self.platform = platform
        self.scheduler = scheduler
        self.app = app
        self.alerts = []
        self.pending = []
        self._windows = {}
        self._refreshed = False
        self._closed = False
        self._base_font = QFont(QApplication.font())
        self._text_applied = 1.0
        self._text_poll = None
        self._thumbs_mark = (None, None)
        self._retired = []
        self._retire = None
        self.pool = QThreadPool(app)
        self.pool.setMaxThreadCount(THUMBS_THREADS)
        self.tray_icon = QSystemTrayIcon()
        self.watcher = ClipboardWatcher(facade, app.clipboard(), scheduler)
        self.tray = Tray(facade, platform, scheduler, self.tray_icon, self)
        ui_port.shell = self
        self._poll_text_size()

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._text_poll is not None:
            self.scheduler.cancel(self._text_poll)
            self._text_poll = None
        if self._text_applied != 1.0:
            QApplication.setFont(self._base_font)
            self._text_applied = 1.0
        for box in list(self.alerts):
            box.close()  # emits `finished`: `_alert_finished` destroys it
            box.deleteLater()  # also a box that emitted nothing
        del self.alerts[:]
        self.tray.close()
        self.pool.clear()
        done = self.pool.waitForDone(THUMBS_STOP_MS)
        if not done:
            logger.warning("qt shell: %d thumbnail job(s) still running after %d ms; the "
                           "close goes on", self.pool.activeThreadCount(), THUMBS_STOP_MS)
        for window in self._windows.values():
            window.shutdown()
            window.hide()
            window.deleteLater()
        self._windows.clear()
        if self._retire is not None:
            self.scheduler.cancel(self._retire)
        self._delete_retired()
        self.watcher.close()
        if done:
            self.pool.deleteLater()

    def run_modal(self, dialog, *, hold_queue=False):
        in_callback = getattr(self.scheduler, "in_callback", None)
        if not hold_queue and in_callback is not None and in_callback():
            raise RuntimeError(
                "Shell.run_modal called inside a scheduler callback: a modal dialog there "
                "holds every posted callback until it closes (pass hold_queue=True to accept "
                "that)")
        return _blocking.run_modal(dialog)

    # ---- windows and dialogs ------------------------------------------------------------------

    def _open_once(self, name, factory):
        window = self._windows.get(name)
        if window is None:
            window = self._windows[name] = factory()
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def _linked(self, dialog):
        dialog.link_activated.connect(self.open_url)
        return dialog

    def open_url(self, url):
        try:
            self.platform.open_url(url)
        except (OSError, ValueError) as e:
            logger.warning("qt shell: could not open %s: %s: %s", url, type(e).__name__, e)

    def show_about(self):
        self._open_once("about", lambda: self._linked(about.AboutDialog()))

    def show_welcome(self):
        dialog = self._linked(welcome.WelcomeDialog())
        try:
            self.run_modal(dialog, hold_queue=True)
        finally:
            dialog.deleteLater()

    def ask_privacy(self):
        dialog = self._linked(privacy.PrivacyNoticeDialog())
        try:
            code = self.run_modal(dialog, hold_queue=True)
            enabled = dialog.internet_enabled.isChecked()
        finally:
            dialog.deleteLater()
        if code != QDialog.DialogCode.Accepted:
            raise PrivacyRejected("the Privacy Notice was rejected")
        return enabled

    # ---- text size ----------------------------------------------------------------------------

    def text_factor(self):
        options = self.facade.options
        if options is None or options.text_size_system:
            return self.platform.text_scale()
        return options.text_size_percent / 100.0

    def apply_text_size(self):
        factor = self.text_factor()
        base = self._base_font.pointSizeF()
        if factor == self._text_applied or base <= 0:  # a pixel-size base font is left alone
            return
        font = QFont(self._base_font)
        font.setPointSizeF(base * factor)
        QApplication.setFont(font)
        self._text_applied = factor

    def _poll_text_size(self):
        self._text_poll = None
        if self._closed:
            return
        try:
            self.apply_text_size()
        except Exception:
            logger.warning("text size: the read failed; the font stays", exc_info=True)
        self._text_poll = self.scheduler.call_later(TEXT_SIZE_POLL_MS, self._poll_text_size)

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

    # ---- the thumbnail window (TP-8.3) --------------------------------------------------------

    def thumbs_mark_active(self, file, position=None):
        self._thumbs_mark = (file, position)
        window = self._windows.get("thumbs")
        if window is not None:
            window.model.mark(file=file, position=position)

    def thumbs_add(self, kind, file, at_front=False):
        window = self._windows.get("thumbs")
        if window is None:
            return
        action = core_thumbs.add_action(kind, at_front, window.kind, window.model.files(),
                                        window.folders, file)
        if action == "reload":
            self._thumbs_show("history").start(self.facade.used or [])
        elif action is not None:
            window.add(file)

    def thumbs_remove(self, file):
        window = self._windows.get("thumbs")
        if window is not None:
            window.remove(file)

    def thumbs_toggle(self, kind):
        if kind not in THUMBS_KINDS:
            raise ValueError("unknown thumbs kind: %r" % (kind,))
        if self.thumbs_showing(kind):
            self._thumbs_drop()
        elif kind == "history":
            self._thumbs_show(kind).start(self.facade.used or [])
        elif kind == "downloads":
            folder = self.facade.real_download_folder
            self._thumbs_show(kind).list(functools.partial(core_thumbs.list_downloads, folder))
        else:
            images, folders, order = self._selector_sources()
            self._thumbs_show(kind, folders).list(
                functools.partial(core_thumbs.list_sources, images, folders, order))
        self.facade.update_indicator(auto_changed=False)

    def thumbs_showing(self, kind):
        window = self._windows.get("thumbs")
        return window is not None and window.kind == kind

    def thumbs_repaint(self):
        window = self._windows.get("thumbs")
        if window is None or not window.all_files:
            return
        if window.kind in ("history", "downloads") or window.folders is not None:
            pinned = window.pinned
            new = self._thumbs_show(window.kind, window.folders)
            new.pinned = pinned
            new.start(window.all_files)

    def thumbs_set_option(self, field, value):
        """A pick in the context menu: one `ui.conf` value (`position`, `breadth` or
        `limit`) is written and the window repainted (upstream `set_position`, `set_size`,
        `set_limit`, `ThumbsManager.py:284-303`)."""
        options = core_thumbs.load_options(self.facade.config_folder)
        setattr(options, field, value)
        core_thumbs.save_options(self.facade.config_folder, options)
        self.thumbs_repaint()

    def thumbs_hide(self, force=True):
        """Hide the thumbnail window; with `force` False a pinned window stays (upstream
        `ThumbsManager.hide`, `:442-462`)."""
        window = self._windows.get("thumbs")
        if window is None or (window.pinned and not force):
            return
        self._thumbs_drop()
        self.facade.update_indicator(auto_changed=False)

    def thumbs_preview(self, rows, first=None):
        """The unpinned window of kind None over the images of the sources table rows `rows`
        (upstream `show_thumbs`, `PreferencesVarietyDialog.py:841-887`). The show starts with
        a forced hide (`:846`), so it replaces a pinned window. `first`, when given, is the
        first file (`:871-878`)."""
        if not rows:
            return
        self.thumbs_hide(force=True)
        images, folders, order = self._sources_of(rows)
        self._thumbs_show(None, folders).list(
            functools.partial(core_thumbs.list_sources, images, folders, order, first))

    def _thumbs_show(self, kind, folders=None):
        """A new window of `kind` with the `ui.conf` values of this moment; the window
        before it is destroyed (upstream `ThumbsManager.py:343-357`)."""
        self._thumbs_drop()
        options = core_thumbs.load_options(self.facade.config_folder)
        window = self._windows["thumbs"] = ThumbsWindow(self.scheduler, self.pool, kind, options,
                                                        folders)
        window.on_click = functools.partial(self._thumbs_clicked, window)
        window.on_close = functools.partial(self._thumbs_closed, window)
        window.menu_builder = functools.partial(thumbs_menu.build_menu, window, self)
        file, position = self._thumbs_mark
        window.model.mark(file=file, position=position)
        return window

    def _thumbs_clicked(self, window, row, file):
        """Upstream `on_click`, `ThumbsManager.py:316-321`."""
        if window.kind == "history":
            self.facade.move_to_history_position(row)
        else:
            self.facade.set_wallpaper(file)

    def _thumbs_closed(self, window):
        """The window's close hides with force (upstream `_on_close`, `:389-392`)."""
        if self._windows.get("thumbs") is window:
            self.thumbs_hide(force=True)

    def _thumbs_drop(self):
        """Stop, hide and retire the thumbnail window. The deletion is posted: a hide can
        come from an event of the window itself (upstream `ThumbsManager.py:454-460`). No
        job is waited for: a running decode ends on the pool and its post is dropped."""
        window = self._windows.pop("thumbs", None)
        if window is None:
            return
        window.shutdown()
        window.hide()
        self._retired.append(window)
        if self._retire is None:
            self._retire = self.scheduler.call_soon(self._delete_retired)

    def _delete_retired(self):
        self._retire = None
        for window in self._retired:
            window.deleteLater()
        del self._retired[:]

    def _selector_sources(self):
        """The image rows and the folders of the enabled rows of the sources table, and the
        order of the folder images (upstream `VarietyWindow.py:812-822`;
        `PreferencesVarietyDialog.py:841-870`)."""
        part = self.preferences().sources
        return self._sources_of([row for row, source in enumerate(part.model.rows) if source[0]])

    def _sources_of(self, rows):
        """`(images, folders, order)` for the rows `rows` of the sources table."""
        part = self.preferences().sources
        images, folders = [], []
        for row in rows:
            source = part.source(row)
            if source[1] == Options.SourceType.IMAGE:
                images.append(source[2])
            else:
                folder = self.facade.get_folder_of_source(source)
                if folder:
                    folders.append(folder)
        return images, folders, core_thumbs.source_order(part.model.rows[row][1] for row in rows)

    def options_changed(self):
        preferences = self.preferences(create=False)
        if preferences is not None:
            preferences.options_changed()

    def server_status_changed(self):
        preferences = self.preferences(create=False)
        if preferences is not None:
            preferences.update_status()

    def preferences(self, create=True):
        preferences = self._windows.get("preferences")
        if preferences is None and create:
            preferences = self._windows["preferences"] = self._linked(PreferencesDialog(self))
        return preferences

    def add_sources(self, source_type, locations):
        return self.preferences().add_sources(source_type, list(locations))

    def show_preferences(self, page=None, focus_current=False, file=None):
        source = None
        if focus_current or file is not None:
            source = self.facade.get_source() if file is None else self.facade.get_source(file)
            if source is None:
                self.facade.show_notification(_("Current wallpaper is not in the image sources"))
                return
        preferences = self.preferences(create=False)
        if preferences is not None and not preferences.isVisible():
            preferences.reload()
        preferences = self._open_once("preferences", self.preferences)
        if page is not None:
            preferences.select_page(page)
        if source is not None:
            preferences.focus_source(source, file)

    def quit(self):
        for title, _message, _important in self.pending:
            logger.info("notification not shown (quit before the first tray refresh): %s",
                        title)
        del self.pending[:]
        logger.info("qt shell: quit()")
        QCoreApplication.quit()
