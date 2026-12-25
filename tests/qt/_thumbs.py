"""Shared pieces of the thumbnail rows (TP-8.3; red stage S12).

8.3a block (model, loader, port members):
- `color(i)`: the fill color of fixture image `i`, distinct for `i` < 42.
- `images(folder, count, size=(64, 32), prefix="img")` → the paths of `count` PNG files, image
  `i` filled with `color(i)`; a solid color survives a scaled decode, so a pixmap's center
  pixel names its file.
- `center(pixmap)` → the `(r, g, b)` of the pixmap's center pixel.
- `equip(engine, profile, used=(), downloads=None)`: the facade attributes and members the
  thumbnail parts read, set on a `FakeEngine` (an instance attribute comes before the
  recorder): `used`, `real_download_folder`, `config_folder`, `get_source(file)` (from
  `engine.sources`, {file: source}), `determine_favorites_operation(file)` (from
  `engine.favs`, {file: operation}; default `"copy"`), `get_folder_of_source(source)`
  (`source[2]`). Every other member stays a recorder.
- `window(shell)`: the thumbnail window of the `Shell`, `shell._windows.get("thumbs")`.
- `pending(scheduler)`: the pending handles of a scheduler, in run order.
- `owned(scheduler, owner)`: the pending handles whose callback is a bound method of `owner`.
- `settle(scheduler)`: returns when a `call_soon` posted now has run: every handle due before
  it has run or was dropped. On a `ManualScheduler` it runs the pending handles.
- `pump(scheduler, pred, timeout=5.0)`: runs scheduler callbacks and Qt events until `pred()`.
- `wait_loaded(scheduler, win)`: the window's pool is done and every delivery has run.
- `calls(engine, name)`: the recorded calls of one facade member.
- `write_ui_conf(profile, position, size, limit)`: the three thumbnail keys of `ui.conf`
  (review S13 F8-39: TP-01 [repaint] of `[8.3a3]` uses it).

8.3b block (window, menu, capture): `SPEC`, `spec()`, `expected(spec, file, origin=None)`,
`walk(menu)`, `compare(want, got)`, `actions(menu)`, `action(menu, id)`, `checked(menu, id)`,
`origin_label(name)`, `STARS`, `pointer(win, kind, fraction)`, `KINDS`, `TITLES`. A menu
entry's `objectName()` is its spec id.
"""

import json
import os
import time
from pathlib import Path

from tests.qt._util import spin

KINDS = ("history", "downloads", "selector")
TITLES = {"history": "Variety History", "downloads": "Variety Recent Downloads",
          "selector": "Variety Images", None: "Variety Images"}


def color(i):
    return ((6 * i) % 256, (255 - 6 * i) % 256, (40 * i) % 256)


def images(folder, count, size=(64, 32), prefix="img"):
    from PySide6.QtGui import QColor, QImage

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(count):
        image = QImage(size[0], size[1], QImage.Format.Format_RGB32)
        image.fill(QColor(*color(i)))
        path = folder / ("%s%03d.png" % (prefix, i))
        assert image.save(str(path)), path
        out.append(str(path))
    return out


def center(pixmap):
    image = pixmap.toImage()
    c = image.pixelColor(image.width() // 2, image.height() // 2)
    return c.red(), c.green(), c.blue()


def equip(engine, profile, used=(), downloads=None):
    profile = Path(profile)
    engine.used = list(used)
    engine.config_folder = str(profile)
    engine.real_download_folder = str(downloads if downloads is not None
                                      else profile / "Downloaded")
    engine.sources = {}
    engine.favs = {}

    def record(name, value):
        def call(*args, **kwargs):
            engine.calls.append((name, args, kwargs))
            return value(*args, **kwargs)
        return call

    engine.get_source = record("get_source", lambda file=None: engine.sources.get(file))
    engine.determine_favorites_operation = record(
        "determine_favorites_operation", lambda file=None: engine.favs.get(file, "copy"))
    engine.get_folder_of_source = record("get_folder_of_source", lambda source: source[2])
    return engine


def window(shell):
    return shell._windows.get("thumbs")


def pending(scheduler):
    with scheduler._cond:
        return sorted(h for h in scheduler._heap if h._state == h._PENDING)


def owned(scheduler, owner):
    return [h for h in pending(scheduler) if getattr(h.fn, "__self__", None) is owner]


def settle(scheduler):
    if hasattr(scheduler, "run_pending"):
        scheduler.run_pending()
        return
    done = []
    scheduler.call_soon(done.append, True)
    assert spin(lambda: bool(done), timeout=5.0), "the scheduler did not run a call_soon"


def pump(scheduler, pred, timeout=5.0):
    from PySide6.QtCore import QCoreApplication

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if hasattr(scheduler, "run_pending"):
            scheduler.run_pending()
        QCoreApplication.processEvents()
        if pred():
            return True
        time.sleep(0.002)
    return pred()


def wait_loaded(scheduler, win):
    assert win.loader.pool.waitForDone(10000), "the thumbnail pool did not finish"
    settle(scheduler)


def calls(engine, name):
    return [(args, kwargs) for n, args, kwargs in engine.calls if n == name]


def write_ui_conf(profile, position="bottom", size=120, limit=200):
    Path(profile).mkdir(parents=True, exist_ok=True)
    (Path(profile) / "ui.conf").write_text(
        "thumbs_position = %s\nthumbs_size = %s\nthumbs_limit = %s\n" % (position, size, limit),
        encoding="utf-8")


def pointer(win, kind, fraction=0.5):
    """Send `enter`, `move` or `leave` to the view's viewport, the pointer at `fraction` of
    the strip's length and at the middle across it."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QEnterEvent, QMouseEvent
    from PySide6.QtWidgets import QApplication

    viewport = win.view.viewport()
    horizontal = win.position in ("bottom", "top")
    local = (QPointF(viewport.width() * fraction, viewport.height() / 2) if horizontal
             else QPointF(viewport.width() / 2, viewport.height() * fraction))
    scene = QPointF(viewport.mapToGlobal(local.toPoint()))
    if kind == "enter":
        event = QEnterEvent(local, scene, scene)
    elif kind == "move":
        event = QMouseEvent(QEvent.Type.MouseMove, local, scene, Qt.MouseButton.NoButton,
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    else:
        event = QEvent(QEvent.Type.Leave)
    QApplication.sendEvent(viewport, event)
