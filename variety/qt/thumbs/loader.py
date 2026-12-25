"""`Loader`: thumbnails decoded on a `QThreadPool` (TP-8.3 `[8.3a2]`; plan rule 25; upstream
`variety/ThumbsWindow.py:165-201`).

Carrier. A pool thread hands its result to the GUI thread through `Scheduler.call_soon`
(`variety/qt/scheduler.py`) and through no other path: `Loader.post` is the one call site.
The scheduler is the one `Shell` holds; the caller passes it to the constructor. The posted
function is `Loader._deliver`, a method of a plain Python object: it runs on the GUI thread
inside a scheduler drain, tests the stopped flag and the generation, and only then calls the
receiver. A callback still queued when its window is deleted touches no Qt object.

Statements a pool thread runs (rule 25):
- `DecodeJob.run`: the generation test; `loader.decode(path, breadth, horizontal)` inside
  `try`; one `logger.warning` naming the file when the decode raised or gave None;
  `loader.post(generation, receiver, path, image)`.
- `Loader.decode`: the owner-thread test (`AssertionError` on the GUI thread); `QImageReader`
  built, `setAutoTransform(True)`, `size()`, `transformation()`, `setScaledSize(...)`,
  `read()`, `isNull()`. `QImageReader` and `QImage` are reentrant.
- `ListJob.run`: the generation test; `lister()` inside `try`; one `logger.warning` when it
  raised; `loader.post(generation, receiver, files)`.
- `Loader.post`: `scheduler.call_soon(...)` inside `try` (`SchedulerStopped` is swallowed: the
  engine stopped during a load); the handle appended to `_handles` (a `deque`; a pool thread
  appends, the GUI thread pops).
- `Loader.current`: reads one `int` the GUI thread writes.
No pool thread touches a `QWidget`, a `QPixmap`, the model, `Options` or the facade.

`stop()` (GUI thread) sets the stopped flag, bumps the generation, clears the pool's queue,
waits for the running jobs and cancels the loader's pending scheduler handles. After it no
delivery reaches a receiver. No job statement waits on the GUI thread.
"""

import collections
import functools
import logging
import threading

from PySide6.QtCore import QRunnable, QSize, QThreadPool
from PySide6.QtGui import QImageIOHandler, QImageReader

from variety.core.scheduler import SchedulerStopped

logger = logging.getLogger("variety")


def _scaled(size, breadth, turned, horizontal):
    """The stored image's size for a thumbnail `breadth` across the strip, aspect kept.
    `turned`: the transform swaps width and height, so the stored width is the shown
    height."""
    width, height = size.width(), size.height()
    if horizontal != turned:
        return QSize(max(1, round(width * breadth / height)), breadth)
    return QSize(breadth, max(1, round(height * breadth / width)))


def _at_ratio(deliver, ratio, path, image):
    """GUI thread: the image carries the device pixel ratio it was decoded for."""
    if image is not None:
        image.setDevicePixelRatio(ratio)
    deliver(path, image)


class DecodeJob(QRunnable):
    def __init__(self, loader, generation, receiver, path, breadth, horizontal):
        super().__init__()
        self.loader = loader
        self.generation = generation
        self.receiver = receiver
        self.path = path
        self.breadth = breadth
        self.horizontal = horizontal

    def run(self):
        if self.generation != self.loader.current():
            return
        try:
            image = self.loader.decode(self.path, self.breadth, self.horizontal)
        except Exception:
            image = None
        if image is None:
            logger.warning("Could not create thumbnail for file %s. File may be missing or "
                           "invalid.", self.path)
        self.loader.post(self.generation, self.receiver, self.path, image)


class ListJob(QRunnable):
    def __init__(self, loader, generation, receiver, lister):
        super().__init__()
        self.loader = loader
        self.generation = generation
        self.receiver = receiver
        self.lister = lister

    def run(self):
        if self.generation != self.loader.current():
            return
        try:
            files = self.lister()
        except Exception as e:
            logger.warning("Could not list thumbnail files: %s: %s", type(e).__name__, e)
            return
        self.loader.post(self.generation, self.receiver, files)


class Loader:
    def __init__(self, scheduler, pool=None):
        self.scheduler = scheduler
        self.pool = pool if pool is not None else QThreadPool()
        self._generation = 0
        self._stopped = False
        self._handles = collections.deque()

    # ---- GUI thread ---------------------------------------------------------------------------

    def load(self, files, breadth, horizontal, ratio, deliver):
        """One `DecodeJob` a file, decoded at `breadth * ratio` pixels across the strip;
        `deliver(file, image)` runs on the GUI thread, `image` None for a file that did
        not decode."""
        self._stopped = False
        pixels = max(1, int(round(breadth * ratio)))
        receiver = functools.partial(_at_ratio, deliver, ratio)
        for path in files:
            self.pool.start(DecodeJob(self, self._generation, receiver, path, pixels,
                                      horizontal))

    def list(self, lister, deliver):
        """One `ListJob`: `lister()` on a pool thread, `deliver(files)` on the GUI thread."""
        self._stopped = False
        self.pool.start(ListJob(self, self._generation, deliver, lister))

    def stop(self):
        self._stopped = True
        self._generation += 1
        self.pool.clear()
        self.pool.waitForDone()
        while self._handles:
            self.scheduler.cancel(self._handles.popleft())

    def _deliver(self, generation, receiver, *result):
        """The function a job posts. Runs inside a scheduler drain."""
        while self._handles and not self._handles[0].pending:
            self._handles.popleft()
        if self._stopped or generation != self._generation:
            return
        receiver(*result)

    # ---- pool threads -------------------------------------------------------------------------

    def current(self):
        return self._generation

    def decode(self, path, breadth, horizontal):
        """A `QImage` `breadth` pixels across the strip, or None. Pool threads only."""
        if threading.get_ident() == self.scheduler.owner_thread():
            raise AssertionError("Loader.decode called on the GUI thread")
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.width() > 0 and size.height() > 0:
            turned = bool(reader.transformation()
                          & QImageIOHandler.Transformation.TransformationRotate90)
            reader.setScaledSize(_scaled(size, breadth, turned, horizontal))
        image = reader.read()
        return None if image.isNull() else image

    def post(self, generation, receiver, *result):
        """The carrier: one `call_soon` to the GUI thread."""
        try:
            handle = self.scheduler.call_soon(self._deliver, generation, receiver, *result)
        except SchedulerStopped:
            return
        self._handles.append(handle)
