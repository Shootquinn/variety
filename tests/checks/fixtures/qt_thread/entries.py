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

"""TA-10 [thread_kinds], Discovery (vi) and (vii): thread entries the
audit cannot resolve to a worker function. Seven entry names are a hit each by the matched
word; a pool `start` whose argument is no function, method, lambda or call of a `QRunnable`
or `QThread` subclass of the tree is a hit `start`. The last line, a call of `Job`, is none.
`Job.run` is the one worker found. Never imported."""

import _thread
import functools
import threading

from PySide6 import QtConcurrent
from PySide6.QtCore import QRunnable


class Job(QRunnable):
    def run(self):
        return 1


def work(widget=None):
    return 2


def make_job():
    return Job()


def begin(pool, executor, worker, thread, widget):
    pool.tryStart(work)  # hit: tryStart
    QRunnable.create(work)  # hit: QRunnable.create
    executor.submit(work)  # hit: submit
    threading.Timer(1.0, work).start()  # hit: Timer
    worker.moveToThread(thread)  # hit: moveToThread
    _thread.start_new_thread(work, ())  # hit: start_new_thread
    QtConcurrent.run(work)  # hit: QtConcurrent
    pool.start(functools.partial(work, widget))  # hit: pool.start
    pool.start(make_job())  # hit: pool.start
    pool.start(Job())
