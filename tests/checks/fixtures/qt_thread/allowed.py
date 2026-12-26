"""TA-10 [allowed]: a worker that reads a `QImageReader` local, calls `size()` and `read()`
on it, logs through a module-level logger and ends with the one allowed hand-off. 0 hits.
Never imported."""

import logging

from PySide6.QtCore import QRunnable
from PySide6.QtGui import QImageReader

from variety.core.scheduler import SchedulerStopped

logger = logging.getLogger("variety")


class Job(QRunnable):
    def __init__(self, scheduler, receiver, path):
        super().__init__()
        self.scheduler = scheduler
        self.receiver = receiver
        self.path = path

    def run(self):
        reader = QImageReader(self.path)
        size = reader.size()
        image = reader.read()
        logger.warning("%s x %s, null %s", size.width(), size.height(), image.isNull())
        try:
            self.scheduler.call_soon(self.receiver, self.path, image)
        except SchedulerStopped:
            return
