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

"""`QtUIPort`: the UIPort of the Qt shell (UP-01; QSH-02;
`variety/core/ui_port.py` `UIPort`, 15 members).

`QtUIPort(scheduler)` is built without the engine. Every member raises `AssertionError` from an
`if` test unless it runs on the scheduler's owner thread (the GUI thread; Threading rule, the
`ThreadCheckingUIPort` rule at the Qt layer; no `assert` statement, which `python -O` removes).

The port holds `shell`, None until `variety.qt.shell.Shell` attaches, and no other part.
All 15 members forward to the Shell and
return its value:
`alert` passes `warning` as the Shell's third argument and `thumbs_add` passes `at_front` as
its third. With no Shell attached each logs at INFO and returns its default (`add_sources` 0,
`ask_privacy` False, as `HeadlessUIPort.ask_privacy`); `alert` shows no box (a box with no
owner would hold the scheduler queue); `quit` still ends the application's event loop (the
host's failed-start path, `variety/host.py` `_start`). `tray_available` and `NOTIFY_MS` are
names of `variety/qt/shell.py`.
"""

import logging
import threading

from PySide6.QtCore import QCoreApplication

logger = logging.getLogger("variety")


class QtUIPort:
    def __init__(self, scheduler):
        self._scheduler = scheduler
        self.shell = None

    def _on_gui_thread(self, member):
        owner = self._scheduler.owner_thread()
        if threading.get_ident() != owner:
            raise AssertionError(
                "QtUIPort.%s called on thread %s; the thread rule requires the GUI thread %s"
                % (member, threading.get_ident(), owner))

    def _attached(self, member, *args):
        """The attached Shell after the thread check; with none, the call is logged at INFO."""
        self._on_gui_thread(member)
        if self.shell is None:
            logger.info("qt ui: %s%r", member, args)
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
        shell = self._attached("thumbs_mark_active", file, position)
        if shell is not None:
            shell.thumbs_mark_active(file, position)

    def thumbs_add(self, kind, file, *, at_front=False):
        shell = self._attached("thumbs_add", kind, file, at_front)
        if shell is not None:
            shell.thumbs_add(kind, file, at_front)

    def thumbs_remove(self, file):
        shell = self._attached("thumbs_remove", file)
        if shell is not None:
            shell.thumbs_remove(file)

    def thumbs_toggle(self, kind):
        shell = self._attached("thumbs_toggle", kind)
        if shell is not None:
            shell.thumbs_toggle(kind)

    def thumbs_repaint(self):
        shell = self._attached("thumbs_repaint")
        if shell is not None:
            shell.thumbs_repaint()

    def options_changed(self):
        shell = self._attached("options_changed")
        if shell is not None:
            shell.options_changed()

    def server_status_changed(self):
        shell = self._attached("server_status_changed")
        if shell is not None:
            shell.server_status_changed()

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
