"""TA-10 [thread_kinds], Discovery (vi) and (vii) (review S23r F8-75): thread entries the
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
