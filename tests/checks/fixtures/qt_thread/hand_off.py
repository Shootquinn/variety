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

"""TA-10 [hand_off]: five workers. A signal `emit`, `QMetaObject.invokeMethod`, a `QTimer`
and a `call_soon` outside a `try` that catches `SchedulerStopped` are one hit each; the same
`call_soon` inside such a `try` is none (audit rule (d)). Never imported."""

from PySide6.QtCore import QMetaObject, QRunnable, QTimer

from variety.core.scheduler import SchedulerStopped


class Emits(QRunnable):
    def __init__(self, done):
        super().__init__()
        self.done = done

    def run(self):
        self.done.emit(1)  # hit: emit


class Invokes(QRunnable):
    def __init__(self, target):
        super().__init__()
        self.target = target

    def run(self):
        QMetaObject.invokeMethod(self.target, "refresh")  # hit: invokeMethod


class Timed(QRunnable):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def run(self):
        QTimer.singleShot(0, self.callback)  # hit: QTimer


class PostsBare(QRunnable):
    def __init__(self, scheduler, receiver):
        super().__init__()
        self.scheduler = scheduler
        self.receiver = receiver

    def run(self):
        self.scheduler.call_soon(self.receiver, 1)  # hit: call_soon


class PostsGuarded(QRunnable):
    def __init__(self, scheduler, receiver):
        super().__init__()
        self.scheduler = scheduler
        self.receiver = receiver

    def run(self):
        try:
            self.scheduler.call_soon(self.receiver, 1)
        except SchedulerStopped:
            return
