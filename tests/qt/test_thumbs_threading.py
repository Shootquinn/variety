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

"""TL-01: the thumbnail loader and its threads (results reach the GUI thread through the
scheduler, `variety/qt/scheduler.py:111-141`; upstream `variety/ThumbsWindow.py:165-201`).

Interface of `variety.qt.thumbs.loader` that this suite fixes:
- `Loader(scheduler, pool)`; `Loader.pool` is the `QThreadPool` it was given (`Shell` owns
  the one pool of `variety/qt/**`; each node here passes its own).
- `Loader.decode(path, breadth, horizontal)` → a `QImage` or None; it raises
  `AssertionError` on the scheduler's owner thread. A job calls it through the instance
  (`self.loader.decode`), so a row can wrap it. On a horizontal strip the image is `breadth`
  high, on a vertical one `breadth` wide, aspect kept.
- `Loader.load(files, breadth, horizontal, ratio, deliver)`: one `DecodeJob` a file, decoded
  at `breadth * ratio`; each result reaches `deliver(file, image)` on the GUI thread, inside
  a scheduler drain; `image` is None for a file that did not decode, with one WARNING on the
  `variety` logger that names the file. The caller binds the model's generation:
  `functools.partial(model.deliver, generation)`.
- `Loader.list(lister, deliver)`: one `ListJob`; `deliver(files)` on the GUI thread.
- `Loader.stop()`: sets the stopped flag, bumps the
  generation, empties the receiver table and cancels the scheduler handles the loader holds.
  It waits for nothing and leaves the pool's queue. After it returns no `deliver` is called;
  a job that was running posts later and `Loader._deliver` drops that post.
- A job holds its loader, its generation, an integer token and plain data; no receiver.
- `loader.py` holds no `Signal(` and no `invokeMethod`.

Every node joins the pool threads it started (`waitForDone`) before it ends; the module
fixture prints the thread counts before and after the file.
"""

import ast
import logging
import threading
import time
import types

import pytest

from tests.qt import _thumbs
from tests.qt._util import spin

THREADS_LINE = "TL-01 threads %s: python %d, global pool active %d"
SUFFIXES = (".jpg", ".jpeg", ".jxl", ".gif", ".png", ".tiff", ".svg", ".bmp", ".avif", ".webp")
FORMAT = {".jpg": "jpeg", ".jpeg": "jpeg", ".tiff": "tiff"}  # suffix -> Qt format name
# No image plugin of PySide6 6.12.1 reads these two suffixes of
# `Util.is_image`; such a file keeps a row with no image and one WARNING. Known-bad
# `formats_unpinned`: this tuple emptied → TL-01 [formats] fails.
NO_QT_READER = (".jxl", ".avif")
PILLOW = {".jpg": "JPEG", ".jpeg": "JPEG", ".gif": "GIF", ".png": "PNG", ".tiff": "TIFF",
          ".bmp": "BMP", ".webp": "WEBP", ".avif": "AVIF"}
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32">'
       '<rect width="64" height="32" fill="#804020"/></svg>')


@pytest.fixture(scope="module", autouse=True)
def thread_counts(request):
    """The Python thread count and the global pool's active count, before and after the
    file, printed in the session's output. The global pool's active count is 0 at both
    reads: no loader job runs on it. The Python count is printed and not compared: a pool
    thread is no Python thread, and one that logs registers a
    `_DummyThread` that can outlive the read. The join assert is in `make`. The watchdog
    `threading.Timer` of pytest-timeout (one per running node on Windows) is not counted."""
    from PySide6.QtCore import QThreadPool

    def read():
        python = sum(not isinstance(t, threading.Timer) for t in threading.enumerate())
        return python, QThreadPool.globalInstance().activeThreadCount()

    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    before = read()
    yield
    after = read()
    if reporter is not None:
        reporter.ensure_newline()
        reporter.write_line(THREADS_LINE % (("before",) + before))
        reporter.write_line(THREADS_LINE % (("after",) + after))
    assert (before[1], after[1]) == (0, 0), (before, after)


@pytest.fixture
def make():
    """`make(horizontal=True)` → a namespace with a started `QtScheduler`, a `QThreadPool`
    of the node, a `Loader` on both and a `ThumbsModel`. At the end each loader is stopped,
    its pool joined and each scheduler stopped."""
    made = []

    def build(horizontal=True):
        from PySide6.QtCore import QThreadPool

        from variety.qt.scheduler import QtScheduler
        from variety.qt.thumbs.loader import Loader
        from variety.qt.thumbs.model import ThumbsModel

        scheduler = QtScheduler()
        scheduler.start()
        pool = QThreadPool()
        parts = types.SimpleNamespace(scheduler=scheduler, pool=pool,
                                      loader=Loader(scheduler, pool),
                                      model=ThumbsModel(horizontal=horizontal))
        made.append(parts)
        return parts

    yield build
    for parts in made:
        parts.loader.stop()
        joined = parts.pool.waitForDone(10000)
        active = parts.pool.activeThreadCount()
        parts.scheduler.stop(1)
        assert joined and active == 0, (joined, active)


def _reached(job):
    """Every object a job reaches. From
    `vars(job)` the walk follows `functools.partial` members; `__self__`; the items of a
    `dict` (values), `list`, `tuple`, `set`, `frozenset` and `collections.deque`; the cell
    contents of a function's `__closure__`; and `vars(value)` of any object that has a
    `__dict__` and is no `QObject`, module or class. A `QObject` is recorded and its
    attributes are not entered. Identity list."""
    import collections
    import functools

    from PySide6.QtCore import QObject

    seen, todo = [], list(vars(job).values())
    while todo:
        value = todo.pop()
        if any(value is s for s in seen):
            continue
        seen.append(value)
        if isinstance(value, QObject):
            continue
        if isinstance(value, functools.partial):
            todo += [value.func] + list(value.args) + list(value.keywords.values())
        owner = getattr(value, "__self__", None)
        if owner is not None:
            todo.append(owner)
        if isinstance(value, dict):
            todo += list(value.values())
        elif isinstance(value, (list, tuple, set, frozenset, collections.deque)):
            todo += list(value)
        for cell in getattr(value, "__closure__", None) or ():
            try:
                todo.append(cell.cell_contents)
            except ValueError:  # an empty cell
                pass
        if hasattr(value, "__dict__") and not isinstance(value, (types.ModuleType, type)):
            todo += list(vars(value).values())
    return seen


def _slow(loader, delay, threads=None):
    """Wrap `loader.decode`: record the thread, then wait `delay(path)` seconds."""
    decode = loader.decode

    def wrapped(path, breadth, horizontal):
        if threads is not None:
            threads.append(threading.get_ident())
        time.sleep(delay(path))
        return decode(path, breadth, horizontal)

    loader.decode = wrapped


def _pixmaps(model):
    from PySide6.QtCore import Qt

    return [model.data(model.index(row, 0), Qt.ItemDataRole.DecorationRole)
            for row in range(model.rowCount())]


def _format_fixtures(folder):
    """One file per suffix of `SUFFIXES` that this venv can write: {suffix: path}."""
    from PIL import Image, features

    out = {}
    for suffix, name in PILLOW.items():
        if suffix == ".webp" and not features.check("webp"):
            continue
        if suffix == ".avif" and not features.check("avif"):
            continue
        path = folder / ("format" + suffix)
        Image.new("RGB", (64, 32), (128, 64, 32)).save(str(path), name)
        out[suffix] = str(path)
    svg = folder / "format.svg"
    svg.write_text(SVG, encoding="utf-8")
    out[".svg"] = str(svg)
    return out


@pytest.mark.parametrize("case", ["zero", "known_bad", "deliver_off_thread", "order", "cancel",
                                  "late_job", "carrier", "bad_file", "scaled", "formats",
                                  "stopped"])
def test_tl01_loader(case, make, tmp_path, caplog, capfd):
    """TL-01. [zero] 12 files through the pool: every `decode` on a thread other
    than the GUI thread, every `deliver` on it, 12 rows with a pixmap (condition wait);
    one `list` job: the lister off the GUI thread, its `deliver(files)` on it; no record
    at WARNING or above and no traceback on stderr. [known_bad] `decode` on the
    GUI thread → `AssertionError`. [deliver_off_thread] `model.deliver` from a pool
    thread → `AssertionError`, recorded on that thread and raised again here; the row
    has no pixmap. [order] 40 files, the first five decoded last: each row's pixmap has
    its own file's color. [cancel] `stop()` during a load of 40 on two threads, with at
    least one posted delivery pending: every handle the loader held at `stop()` is
    cancelled; after the node's `pool.waitForDone(10000)` and a drain fewer than 40
    deliveries, none after `stop()` returned, no pending handle of the loader. Known-bad
    `stop_no_cancel`. [late_job] a recorder on
    `pool.start` keeps the jobs of two `load` calls and one `list`; `_reached` walks every
    object a job reaches: before `stop()` the `QObject`s reached
    include the two receiver objects (`Owner`, the model); after `stop()` returned, with
    every job object alive, they are the `QThreadPool` and the scheduler's `_Waker` and no
    other (known-bad `receiver_kept`); with the
    decode held on an event that a `threading.Timer` sets after 1.0 s, `stop()` returns
    in under 0.5 s with `pool.activeThreadCount()` 1; after the release,
    `pool.waitForDone(10000)` and a drain: 0 receiver calls and 0 records at WARNING or
    above. Known-bads `stop_waits`, `late_delivered`, `job_holds_receiver`.
    [carrier] each of 12 deliveries runs with `scheduler.in_callback()` True, and
    `loader.py` holds no `Signal` call and no `invokeMethod`, and calls `call_soon`.
    [bad_file] a text file named `.jpg`: `deliver(file, None)`, one WARNING that names
    it, the row keeps size 0. [scaled] a 400 x 200 file at breadth 120: 240 x 120 on a
    horizontal strip, 120 x 60 on a vertical one, 480 x 240 at ratio 2.0. [formats] the
    suffixes `Util.is_image` accepts that have no Qt reader are the accepted members of
    `NO_QT_READER`, in order; a fixture file of each of the 8 other suffixes
    decodes to height 120; `x.jxl` (bytes of no image) and, when Pillow writes one, the
    `.avif` fixture deliver None with one WARNING each that names the file.
    [stopped] a scheduler stopped before the load: the jobs end, no delivery, no record
    at ERROR, no traceback on stderr."""
    from PySide6.QtCore import QCoreApplication, QRunnable, QThreadPool
    from PySide6.QtGui import QImageReader

    parts = make()
    scheduler, loader, model = parts.scheduler, parts.loader, parts.model
    gui = threading.get_ident()
    assert scheduler.owner_thread() == gui

    if case == "known_bad":
        file = _thumbs.images(tmp_path, 1)[0]
        with pytest.raises(AssertionError):
            loader.decode(file, 120, True)
        return

    if case == "deliver_off_thread":
        file = _thumbs.images(tmp_path, 1)[0]
        generation = model.set_files([file])
        image, raised = QImageReader(file).read(), []

        class Job(QRunnable):
            def run(self):
                try:
                    model.deliver(generation, file, image)
                except BaseException as e:  # recorded on the pool thread, raised below
                    raised.append((threading.get_ident(), e))

        pool = QThreadPool()
        pool.start(Job())
        assert pool.waitForDone(10000)
        assert len(raised) == 1 and raised[0][0] != gui, raised
        with pytest.raises(AssertionError):
            raise raised[0][1]
        assert _pixmaps(model)[0].isNull()
        return

    if case in ("zero", "carrier", "order"):
        count = 40 if case == "order" else 12
        files = _thumbs.images(tmp_path, count)
        decode_threads, deliver_threads, in_drain = [], [], []
        late = set(files[:5]) if case == "order" else set()
        _slow(loader, lambda path: 0.05 if path in late else 0, decode_threads)
        generation = model.set_files(files)

        def deliver(file, image):
            deliver_threads.append(threading.get_ident())
            in_drain.append(scheduler.in_callback())
            model.deliver(generation, file, image)

        with caplog.at_level(logging.DEBUG):
            loader.load(files, 120, True, 1.0, deliver)
            assert spin(lambda: not any(p.isNull() for p in _pixmaps(model)), timeout=10.0)
        assert loader.pool.waitForDone(10000)
        assert len(decode_threads) == count and gui not in decode_threads
        assert deliver_threads == [gui] * count
        if case == "zero":
            listed, list_threads = [], []

            def lister():
                list_threads.append(threading.get_ident())
                return list(reversed(files))

            loader.list(lister, lambda found: listed.append((threading.get_ident(), found)))
            assert spin(lambda: bool(listed), timeout=10.0)
            assert listed == [(gui, list(reversed(files)))]
            assert len(list_threads) == 1 and list_threads[0] != gui
            assert [r.getMessage() for r in caplog.records
                    if r.levelno >= logging.WARNING] == []
            assert "Traceback" not in capfd.readouterr().err
        elif case == "carrier":
            assert in_drain == [True] * count
            import variety.qt.thumbs.loader as loader_module

            tree = ast.parse(open(loader_module.__file__, encoding="utf-8").read())
            called = [getattr(n.func, "attr", getattr(n.func, "id", None))
                      for n in ast.walk(tree) if isinstance(n, ast.Call)]
            assert "Signal" not in called and "invokeMethod" not in called, called
            assert "call_soon" in called
        else:
            colors = [_thumbs.center(p) for p in _pixmaps(model)]
            assert colors == [_thumbs.color(i) for i in range(count)]
        return

    if case == "cancel":
        files = _thumbs.images(tmp_path, 40)
        loader.pool.setMaxThreadCount(2)
        _slow(loader, lambda path: 0.02)
        delivered = []
        generation = model.set_files(files)

        def deliver(file, image):
            delivered.append(file)
            model.deliver(generation, file, image)

        loader.load(files, 120, True, 1.0, deliver)
        assert spin(lambda: len(delivered) >= 1, timeout=10.0)
        # no event pass from here to `stop()`: the posts of the running jobs stay pending
        end = time.monotonic() + 5.0
        while not _thumbs.owned(scheduler, loader) and time.monotonic() < end:
            time.sleep(0.005)
        held = _thumbs.owned(scheduler, loader)
        assert held, "no delivery was pending at stop()"
        loader.stop()
        at_stop = len(delivered)
        assert parts.pool.waitForDone(10000)
        # read after the join, before any event pass: a post whose
        # `call_soon` ran before `stop()` and whose append came after it cancels its own
        # handle on the pool thread (`Loader.post`), so the read waits for every post
        assert [h for h in held if h._state != h._CANCELLED] == []
        _thumbs.settle(scheduler)
        assert _thumbs.owned(scheduler, loader) == []
        assert len(delivered) == at_stop and at_stop < 40, (at_stop, len(delivered))
        assert sum(not p.isNull() for p in _pixmaps(model)) == at_stop
        return

    if case == "late_job":
        import functools

        from PySide6.QtCore import QObject

        class Owner(QObject):  # stands for the window: a `QObject` with the list receiver
            def start(self, found):
                calls.append(("list", found))

        files = _thumbs.images(tmp_path, 1)
        started, release, calls, jobs = threading.Event(), threading.Event(), [], []
        decode, start, owner = loader.decode, parts.pool.start, Owner()

        def held_decode(path, breadth, horizontal):
            started.set()
            release.wait(10.0)
            return decode(path, breadth, horizontal)

        def lister():
            return list(files)

        def deliver(generation, file, image):
            calls.append(("decode", file))
            model.deliver(generation, file, image)

        loader.decode = held_decode
        parts.pool.setMaxThreadCount(1)  # two jobs stay queued behind the held decode
        generation = model.set_files(files)
        with caplog.at_level(logging.DEBUG), pytest.MonkeyPatch.context() as patch:
            patch.setattr(parts.pool, "start", lambda job: (jobs.append(job), start(job))[1],
                          raising=False)
            # the receivers the window passes: a partial over the model's bound `deliver`
            # and a bound method of a `QObject`
            loader.load(files, 120, True, 1.0, functools.partial(deliver, generation))
            loader.load(files, 120, True, 1.0, functools.partial(model.deliver, generation))
            loader.list(lister, owner.start)
            assert len(jobs) == 3, jobs

            def reached():  # the type names of the `QObject`s the three jobs reach
                return {type(found).__name__ for job in jobs for found in _reached(job)
                        if isinstance(found, QObject)}

            before = reached()  # the walk's own control: the receivers are in the table
            assert started.wait(10.0)
            threading.Timer(1.0, release.set).start()
            begin = time.monotonic()
            loader.stop()
            took = time.monotonic() - begin
            active = parts.pool.activeThreadCount()
            after = reached()  # one job runs, two are queued: every job object is alive
            assert release.wait(10.0) and parts.pool.waitForDone(10000)
            _thumbs.settle(scheduler)
            _thumbs.settle(scheduler)
        assert {"Owner", type(model).__name__} <= before, before
        assert after == {"QThreadPool", "_Waker"}, after  # known-bad `receiver_kept`
        assert (took < 0.5, active) == (True, 1), (took, active)
        assert calls == [], calls
        assert _pixmaps(model)[0].isNull()
        assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == []
        assert "Traceback" not in capfd.readouterr().err
        return

    if case == "bad_file":
        bad = tmp_path / "bad.jpg"
        bad.write_text("not an image", encoding="utf-8")
        delivered = []
        generation = model.set_files([str(bad)])

        def deliver(file, image):
            delivered.append((file, image))
            model.deliver(generation, file, image)

        with caplog.at_level(logging.DEBUG, logger="variety"):
            loader.load([str(bad)], 120, True, 1.0, deliver)
            assert spin(lambda: bool(delivered), timeout=10.0)
        assert delivered == [(str(bad), None)]
        warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
        assert len(warnings) == 1 and "bad.jpg" in warnings[0], warnings
        assert model.data(model.index(0, 0), model.SizeRole) == 0 and model.rowCount() == 1
        return

    if case == "scaled":
        file = _thumbs.images(tmp_path, 1, size=(400, 200))[0]
        sizes = {}
        for name, horizontal, ratio in (("h1", True, 1.0), ("v1", False, 1.0),
                                        ("h2", True, 2.0)):
            got = []
            loader.load([file], 120, horizontal, ratio,
                        lambda _file, image, got=got: got.append(image))
            assert spin(lambda got=got: bool(got), timeout=10.0), name
            sizes[name] = (got[0].width(), got[0].height())
        assert sizes == {"h1": (240, 120), "v1": (120, 60), "h2": (480, 240)}, sizes
        # a stored 400 x 200 JPEG with EXIF orientation 6 shows as 200 x 400 (the
        # scaled size is set on the stored image, before the transform)
        from PIL import Image

        turned, exif = tmp_path / "turned.jpg", Image.Exif()
        exif[0x0112] = 6
        Image.new("RGB", (400, 200), (128, 64, 32)).save(str(turned), "JPEG", exif=exif)
        for name, horizontal, want in (("h", True, (60, 120)), ("v", False, (120, 240))):
            got = []
            loader.load([str(turned)], 120, horizontal, 1.0,
                        lambda _file, image, got=got: got.append(image))
            assert spin(lambda got=got: bool(got), timeout=10.0), name
            assert (got[0].width(), got[0].height()) == want, (name, want)
        return

    if case == "formats":
        from variety.Util import Util

        # `is_image` opens a `.gif` (`Util.py:382`); the fixture file stands for that suffix
        accepted = [suffix for suffix in SUFFIXES
                    if suffix == ".gif" or Util.is_image("x" + suffix)]
        assert set(SUFFIXES) - set(accepted) <= {".webp", ".avif"}, accepted
        readers = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
        missing = [s for s in accepted if FORMAT.get(s, s[1:]) not in readers]
        # this Qt build reads neither suffix
        assert missing == [s for s in accepted if s in NO_QT_READER], (missing, sorted(readers))
        fixtures = _format_fixtures(tmp_path)
        unread = {s: p for s, p in fixtures.items() if s in NO_QT_READER}
        bad = tmp_path / "x.jxl"
        bad.write_bytes(b"no image")
        unread[".jxl"] = str(bad)
        read = {s: p for s, p in fixtures.items() if s not in NO_QT_READER}
        assert sorted(read) == sorted(s for s in SUFFIXES if s not in NO_QT_READER), sorted(read)
        got = {}
        with caplog.at_level(logging.WARNING, logger="variety"):
            del caplog.records[:]
            loader.load(list(read.values()) + list(unread.values()), 120, True, 1.0,
                        lambda file, image: got.__setitem__(file, image))
            assert spin(lambda: len(got) == len(read) + len(unread), timeout=10.0), sorted(got)
            assert loader.pool.waitForDone(10000)
            warned = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
        failed = [suffix for suffix, path in read.items()
                  if got[path] is None or got[path].height() != 120]
        assert failed == [], failed
        assert [suffix for suffix, path in unread.items() if got[path] is not None] == []
        names = {suffix: sum(path in line or path.replace("\\", "/") in line
                             or repr(path)[1:-1] in line for line in warned)
                 for suffix, path in unread.items()}
        assert len(warned) == len(unread) and set(names.values()) == {1}, (warned, names)
        return

    assert case == "stopped"
    files = _thumbs.images(tmp_path, 3)
    delivered = []
    scheduler.stop(1)
    with caplog.at_level(logging.DEBUG):
        loader.load(files, 120, True, 1.0, lambda file, image: delivered.append(file))
        assert loader.pool.waitForDone(10000)
    QCoreApplication.processEvents()
    assert delivered == []
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR] == []
    assert "Traceback" not in capfd.readouterr().err


def test_tl01_post_after_stop():
    """TL-01 [post_after_stop]. `stop()` runs on the GUI thread while a pool thread is inside
    `Loader.post`, between `scheduler.call_soon` and the handle's append to `_handles`.
    A fake scheduler (a `ManualScheduler` subclass, no Qt event loop) blocks `call_soon`
    on a second thread until `stop()` has returned; the posted handle is then created and
    `post` ends. After the thread joins, the scheduler holds no pending handle of the
    loader and `_handles` holds no pending handle. Deterministic: the order is fixed by
    two events, no sleep. Known-bad: at `5c3774c` `post` appends the handle after
    `stop()` drained `_handles`, the handle stays pending (the intermittent
    `test_tl01_loader[cancel]` failure at `:328`)."""
    from variety.core.scheduler import ManualScheduler
    from variety.qt.thumbs.loader import Loader

    entered, stopped, raised = threading.Event(), threading.Event(), []

    class Gate(ManualScheduler):
        def call_soon(self, fn, *args):
            entered.set()
            if not stopped.wait(10.0):
                raise AssertionError("stop() did not run within 10 s")
            return super().call_soon(fn, *args)

    scheduler = Gate()
    loader = Loader(scheduler, None)
    generation = loader.current()

    def pool_thread():
        try:
            loader.post(generation, 1, "x.jpg", None)
        except BaseException as e:  # recorded on the thread, raised below
            raised.append(e)

    thread = threading.Thread(target=pool_thread)
    thread.start()
    assert entered.wait(10.0), "post did not reach call_soon"
    loader.stop()
    stopped.set()
    thread.join(10.0)
    assert not thread.is_alive() and raised == [], raised
    assert _thumbs.owned(scheduler, loader) == []
    assert [h for h in loader._handles if h.pending] == []
    assert scheduler.run_pending() == 0
