"""TA-10 [thread_kinds]: the three ways a function reaches a thread. `f` is a
`threading.Thread` target, `work` the first argument of a pool `start`, `Reader.run` the
`run` of a `QThread` subclass. All three are found; 0 hits. Never imported."""

import threading

from PySide6.QtCore import QThread


def f():
    return 1


def work():
    return 2


class Reader(QThread):
    def run(self):
        return 3


def begin(pool):
    threading.Thread(target=f).start()
    pool.start(work)
    Reader().start()
