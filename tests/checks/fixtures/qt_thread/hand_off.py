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
