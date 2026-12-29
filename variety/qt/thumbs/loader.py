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

"""`Loader`: thumbnails decoded on a `QThreadPool` (upstream `variety/ThumbsWindow.py:165-201`).

Pool. `Loader(scheduler, pool)` takes the one `QThreadPool` that `Shell` owns
(`variety/qt/shell.py`; QB-02). A loader builds no pool, never clears the
pool's queue and never waits on it: the pool serves the next window too. `Shell.close` holds
the one pool wait of `variety/qt/**`.

Carrier. A pool thread hands its result to the GUI thread through `Scheduler.call_soon`
(`variety/qt/scheduler.py`) and through no other path: `Loader.post` is the one call site.
The scheduler is the one `Shell` holds; the caller passes it to the constructor. The posted
function is `Loader._deliver`, a method of a plain Python object: it runs on the GUI thread
inside a scheduler drain, tests the stopped flag and the generation, and only then looks up
and calls the receiver. A callback still queued when its window is deleted touches no Qt
object.

Job references. A job holds its loader, its generation, an integer token
and plain data: a path and two values, or the lister. It holds no receiver. The loader keeps
`token -> [receiver, deliveries left]` in `_receivers`, written and read on the GUI thread
alone (`load`, `list`, `_deliver`, `stop`). A job outlives its window when `stop()` ran
during its decode. Through its loader the job then reaches two `QObject`s: the
`QThreadPool` (`Shell.pool`, a child of the application) and the scheduler's `_Waker`
(`variety/qt/scheduler.py`; the `QtScheduler` that `app.main` builds holds it). Each has
another holder while `Shell` and `app.main` run, so the pool thread that drops the job ends
neither (TL-01 [late_job]). The process end after a passed deadline: SD-01 [exit].

Statements a pool thread runs:
- `DecodeJob.run`: the generation test; `loader.decode(path, breadth, horizontal)` inside
  `try`; one `logger.warning` naming the file when the decode raised or gave None;
  `loader.post(generation, token, path, image)`.
- `Loader.decode`: the owner-thread test (`AssertionError` on the GUI thread); `QImageReader`
  built, `setAutoTransform(True)`, `size()`, `transformation()`, `setScaledSize(...)`,
  `read()`, `isNull()`. `QImageReader` and `QImage` are reentrant.
- `ListJob.run`: the generation test; `lister()` inside `try`; one `logger.warning` when it
  raised; `loader.post(generation, token, files)`.
- `Loader.post`: `scheduler.call_soon(...)` inside `try` (`SchedulerStopped` is swallowed: the
  engine stopped during a load); then, under `_lock`, the handle appended to `_handles` (a
  `deque`; a pool thread appends, the GUI thread pops) when the post's generation is the
  current one; when `stop()` ran between `call_soon` and the lock (stale generation), `post`
  cancels its own handle (`scheduler.cancel` is thread-safe).
- `Loader.current`: reads one `int` the GUI thread writes.
No pool thread touches a `QWidget`, a `QPixmap`, the model, `Options` or the facade.

`stop()` (GUI thread) waits for nothing. It sets the stopped flag, bumps the generation,
empties the receiver table and cancels the scheduler handles the loader holds; the flag, the
generation and the drain of `_handles` sit under `_lock`, the lock `post` takes for its
generation test and append, so no handle is appended after the drain. A job of the
loader that is still queued returns at its generation test. A job that was running ends
later and posts; `_deliver` drops that post at its stopped-and-generation test. After
`stop()` no delivery reaches a receiver.
"""

import collections
import functools
import logging
import math
import threading

from PySide6.QtCore import QRunnable, QSize
from PySide6.QtGui import QImageIOHandler, QImageReader

from variety.core.scheduler import SchedulerStopped

logger = logging.getLogger("variety")


def _scaled(width, height, breadth, turned, horizontal):
    """The stored image's size for a thumbnail `breadth` across the strip, aspect kept.
    `width`, `height`: the stored size, two integers (a pool thread runs this function, and
    the thread audit flags a method call on a parameter). `turned`: the transform swaps width
    and height, so the stored width is the shown height."""
    if horizontal != turned:
        return QSize(max(1, round(width * breadth / height)), breadth)
    return QSize(breadth, max(1, round(height * breadth / width)))


def _at_ratio(deliver, ratio, path, image):
    """GUI thread: the image carries the device pixel ratio it was decoded for."""
    if image is not None:
        image.setDevicePixelRatio(ratio)
    deliver(path, image)


class DecodeJob(QRunnable):
    def __init__(self, loader, generation, token, path, breadth, horizontal):
        super().__init__()
        self.loader = loader
        self.generation = generation
        self.token = token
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
        self.loader.post(self.generation, self.token, self.path, image)


class ListJob(QRunnable):
    def __init__(self, loader, generation, token, lister):
        super().__init__()
        self.loader = loader
        self.generation = generation
        self.token = token
        self.lister = lister

    def run(self):
        if self.generation != self.loader.current():
            return
        try:
            files = self.lister()
        except Exception as e:
            logger.warning("Could not list thumbnail files: %s: %s", type(e).__name__, e)
            return
        self.loader.post(self.generation, self.token, files)


class Loader:
    def __init__(self, scheduler, pool):
        self.scheduler = scheduler
        self.pool = pool
        self._generation = 0
        self._stopped = False
        self._handles = collections.deque()
        self._lock = threading.Lock()  # `_handles`, with `_stopped` and `_generation` in stop
        self._receivers = {}  # token -> [receiver, deliveries left]; GUI thread only
        self._token = 0

    # ---- GUI thread ---------------------------------------------------------------------------

    def _register(self, receiver, deliveries):
        self._token += 1
        self._receivers[self._token] = [receiver, deliveries]
        return self._token

    def load(self, files, breadth, horizontal, ratio, deliver):
        """One `DecodeJob` a file, decoded at `ceil(breadth * ratio)` pixels across the
        strip, so the pixmap covers every device pixel of the row's breadth;
        `deliver(file, image)` runs on the GUI thread, `image` None for a file
        that did not decode."""
        self._stopped = False
        files = list(files)
        if not files:
            return
        pixels = max(1, math.ceil(breadth * ratio))
        token = self._register(functools.partial(_at_ratio, deliver, ratio), len(files))
        for path in files:
            self.pool.start(DecodeJob(self, self._generation, token, path, pixels, horizontal))

    def list(self, lister, deliver):
        """One `ListJob`: `lister()` on a pool thread, `deliver(files)` on the GUI thread.
        `lister` holds plain data alone: a job keeps it."""
        self._stopped = False
        self.pool.start(ListJob(self, self._generation, self._register(deliver, 1), lister))

    def stop(self):
        with self._lock:
            self._stopped = True
            self._generation += 1
            held = list(self._handles)
            self._handles.clear()
        self._receivers.clear()
        for handle in held:
            self.scheduler.cancel(handle)

    def _deliver(self, generation, token, *result):
        """The function a job posts. Runs inside a scheduler drain."""
        with self._lock:
            while self._handles and not self._handles[0].pending:
                self._handles.popleft()
        if self._stopped or generation != self._generation:
            return
        entry = self._receivers[token]
        entry[1] -= 1
        if entry[1] <= 0:
            del self._receivers[token]
        entry[0](*result)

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
            reader.setScaledSize(_scaled(size.width(), size.height(), breadth, turned,
                                         horizontal))
        image = reader.read()
        return None if image.isNull() else image

    def post(self, generation, token, *result):
        """The carrier: one `call_soon` to the GUI thread."""
        try:
            handle = self.scheduler.call_soon(self._deliver, generation, token, *result)
        except SchedulerStopped:
            return
        with self._lock:
            if generation == self._generation:
                self._handles.append(handle)
                return
        self.scheduler.cancel(handle)  # stop() ran after call_soon: the post is stale
