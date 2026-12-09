"""E-03..E-06, E-18 [quotes]: engine extraction, half [3.1a2] (TP-3.1): delegation, thread
loops, shutdown, quotes on the owner (S4 fallback, applied at S5).

Thread-loop tests run under a started `ThreadScheduler` with
`ThreadCheckingUIPort`. Collaborators that leave the engine's process
(`do_set_wp`: ImageMagick and the desktop; `trigger_download`: the download
thread) and `image_ok` in the prepare loop are replaced on the instance; the
thread rule is tested on the loop and the methods it reaches before them.
`stop()` ends every thread the engine started, its `threading.Timer`s
included (E-06).

Untracked until [3.1a2]; [3.1a1] gate runs pass `--ignore tests/core/test_engine_threads.py`.
Shared helpers in `tests/core/_engine_support.py`; `owner` fixture in `tests/core/conftest.py`.
"""

import ast
import importlib
import logging
import os
import re
import shutil
import threading
import time

import pytest

from tests._harness.threadcheck import ThreadCheckingUIPort
from tests.core._engine_support import (
    JOIN_S, TEST_JPG, VW_PY, _csv_rows, _engine_cls, _forwards, _make_engine, _require_on_class,
    _thread_violations, _wait_for,
)
from tests.harness._support import PLUGIN, pytester_env
from variety.core.scheduler import ThreadScheduler


def _image(tmp_path, name="a.jpg", folder="images"):
    d = tmp_path / folder
    d.mkdir(exist_ok=True)
    p = d / name
    shutil.copyfile(TEST_JPG, p)
    return str(p)


def _calls_engine(fn_node, name):
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == name
               and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "engine"
               for n in ast.walk(fn_node))


# E-03 named exceptions: `__init__` builds no forwarder (the window constructs the
# engine, checked below); `start` keeps its qt/app half until 6.3 and calls engine.start;
# `on_quit` keeps its dialog teardown (CSV row 127) and calls engine.on_quit (S4b F-7).
_E03_NOT_FORWARDERS = ("__init__", "start", "on_quit")


def test_e03_delegation_3_1a():
    """E-03: each CSV `core/engine` / `3.1a1` or `3.1a2` row: VarietyEngine has the method
    and the VarietyWindow body forwards to self.engine.<m>."""
    VE = _engine_cls()
    rows = sorted({r["method"] for r in _csv_rows()
                   if r["kind"] == "method" and r["destination"] == "core/engine"
                   and r["subtask"] in ("3.1a1", "3.1a2")})
    assert rows, "no core/engine 3.1a rows"
    tree = ast.parse(VW_PY.read_text(encoding="utf-8"), filename=str(VW_PY))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VarietyWindow")
    defs = {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    problems = []
    for m in rows:
        if m != "__init__" and not callable(getattr(VE, m, None)):
            problems.append((m, "missing on VarietyEngine"))
        if m in _E03_NOT_FORWARDERS:
            continue
        if m not in defs:
            problems.append((m, "no VarietyWindow forwarder"))
        elif not _forwards(defs[m], m):
            problems.append((m, "VarietyWindow body is not a forwarder"))
    for m in ("start", "on_quit"):
        if m in defs and not _calls_engine(defs[m], m):
            problems.append((m, "does not call self.engine.%s" % m))
    builds = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
              and n.func.id == "VarietyEngine"]
    if not builds:
        problems.append(("__init__", "VarietyWindow never constructs VarietyEngine"))
    elif not any(k.arg == "quote_renderer" for b in builds for k in b.keywords):
        problems.append(("__init__", "VarietyEngine built without quote_renderer= (P-1)"))
    assert problems == [], problems


def _run_loop(engine, target, stop):
    """Run engine.<target> in a worker until a UIPort call is recorded, then stop it."""
    t = threading.Thread(target=getattr(engine, target), name="e04-" + target, daemon=True)
    t.start()
    try:
        got = _wait_for(lambda: engine.ui_port.calls)
    finally:
        engine.running = False
        stop()
        t.join(JOIN_S)
    assert not t.is_alive(), "%s did not stop" % target
    return got


def test_e04_regular_change_thread(tmp_path, monkeypatch, owner):
    """E-04 [regular_change_thread]: one iteration under ThreadScheduler with
    ThreadCheckingUIPort → ≥ 1 UIPort call, 0 thread violations."""
    _require_on_class("regular_change_thread")
    ui = ThreadCheckingUIPort(owner)
    img = _image(tmp_path)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui, prepared=[img], last_change_time=0)
    engine.options.change_on_start = False
    engine.options.change_enabled = True
    engine.options.change_interval = 5
    engine.options.download_preference_ratio = 0
    engine.do_set_wp = lambda *a, **k: None
    assert _run_loop(engine, "regular_change_thread", engine.change_event.set), \
        "no UIPort call from one regular_change iteration"
    assert ui.calls, ui.calls
    assert _thread_violations() == []


def test_e04_prepare_thread(tmp_path, monkeypatch, owner):
    """E-04 [prepare_thread]: one iteration (find_images, filters too strict → notify)
    → ≥ 1 UIPort call, 0 thread violations."""
    _require_on_class("prepare_thread")
    ui = ThreadCheckingUIPort(owner)
    for i in range(25):
        _image(tmp_path, "p%02d.jpg" % i)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui,
                          folders=[str(tmp_path / "images")], filters_warning_shown=False)
    engine.options.safe_mode = False
    engine.image_ok = lambda img, fuzziness: False
    engine.trigger_download = lambda: None
    assert _run_loop(engine, "prepare_thread", engine.prepare_event.set), \
        "no UIPort call from one prepare iteration"
    assert "notify" in ui.names(), ui.names()
    assert _thread_violations() == []


def test_e04_clock_thread_method(tmp_path, monkeypatch, owner):
    """E-04 [clock_thread_method]: one minute tick → refresh_clock → ≥ 1 UIPort call,
    0 thread violations."""
    _require_on_class("clock_thread_method")
    ui = ThreadCheckingUIPort(owner)
    img = _image(tmp_path)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui, current=img, clock_event=threading.Event())
    engine.options.clock_enabled = True
    engine.do_set_wp = lambda *a, **k: None
    assert _run_loop(engine, "clock_thread_method", engine.clock_event.set), \
        "no UIPort call from one clock iteration"
    assert ui.calls, ui.calls
    assert _thread_violations() == []


_INNER_ENGINE_WORKER = """
import threading

from tests._harness.threadcheck import ThreadCheckingUIPort
from variety.core.engine import VarietyEngine
from variety.core.scheduler import ManualScheduler
from variety.Options import Options
from variety.platform import get_platform


class BadEngine(VarietyEngine):
    def worker(self):
        try:
            self.ui_port.notify("title", "from an engine worker")
        except:  # noqa: E722  bare, as upstream QuoteWriter.py:75, Util.py:131
            pass


def test_engine_worker_notify():
    s = ManualScheduler()
    engine = BadEngine(Options(), s, ThreadCheckingUIPort(s), get_platform())
    t = threading.Thread(target=engine.worker)
    t.start()
    t.join(5)
"""


def test_e05_engine_worker_ui_call_fails(pytester, monkeypatch):
    """E-05 (known-bad): a VarietyEngine subclass calling ui_port.notify from its worker
    → ThreadRuleViolation; the inner test is reported FAILED."""
    pytester_env(monkeypatch)
    monkeypatch.setenv("VARIETY_PLATFORM", "fake")
    pytester.makepyfile(test_inner=_INNER_ENGINE_WORKER)
    r = pytester.runpytest_subprocess(
        "-p", PLUGIN, "-rA", "-vv", "-W", "error::pytest.PytestUnhandledThreadExceptionWarning")
    out = r.stdout.str() + r.stderr.str()
    assert re.search(r"^FAILED test_inner\.py::test_engine_worker_notify\b.*$", out, re.M), out
    assert "swallowed by the code under test" in out, out
    assert re.search(r"\bthread: UIPort\.notify called on thread", out), out




def _stop_and_check(engine, owner, before, caplog, monkeypatch):
    """E-06 common criterion: engine.stop() within the bound; no thread started since
    `before` alive after it; after owner.stop() no SchedulerStopped raised or logged."""
    thread_errors = []
    monkeypatch.setattr(threading, "excepthook", lambda args: thread_errors.append(args.exc_type.__name__))
    caplog.set_level(logging.DEBUG)
    t0 = time.monotonic()
    engine.stop()
    elapsed = time.monotonic() - t0
    alive = [t.name for t in threading.enumerate() if t not in before]
    owner.stop(2.0)
    time.sleep(0.2)
    assert elapsed < JOIN_S, "engine.stop() took %.1f s" % elapsed
    assert alive == [], "threads alive after engine.stop(): %s" % alive
    assert "SchedulerStopped" not in thread_errors, thread_errors
    assert not [r for r in caplog.records if "SchedulerStopped" in r.getMessage()
                or (r.exc_info and r.exc_info[0] is not None and r.exc_info[0].__name__ == "SchedulerStopped")]


def test_e06_stop_joins_threads(tmp_path, monkeypatch, owner, caplog):
    """E-06 [loops]: engine.stop() joins every thread it started, Timers included, within
    5 s; threading.enumerate() equal before start and after stop; after scheduler.stop()
    no SchedulerStopped is raised or logged. The clock is switched off after start and
    the test waits 1.2 s, so the clock loop sits in its inner wait (C-13; S6 F-10).
    The stop order is a host property (HL-01, S4 R-3)."""
    _require_on_class("start_threads", "start_clock_thread", "stop")
    ui = ThreadCheckingUIPort(owner)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui)
    engine.options.change_on_start = False
    engine.options.change_enabled = False
    engine.options.clock_enabled = True
    engine.options.internet_enabled = False
    engine.do_set_wp = lambda *a, **k: None

    before = set(threading.enumerate())
    engine.start_threads()
    engine.start_clock_thread()
    started = set(threading.enumerate()) - before
    assert started, "start_threads/start_clock_thread started no thread"
    engine.options.clock_enabled = False
    time.sleep(1.2)
    _stop_and_check(engine, owner, before, caplog, monkeypatch)


def test_e06_stop_ends_quotes_engine(tmp_path, monkeypatch, owner, caplog):
    """E-06 [quotes] (S6r): a QuotesEngine(engine) started through start() with
    quotes_enabled True and quotes_change_enabled False (its change loop blocks on
    change_event with no timeout), E-18 fake source → engine.stop() ends both loops;
    same criterion as [loops]."""
    _require_on_class("stop")
    QuotesEngine = importlib.import_module("variety.QuotesEngine").QuotesEngine
    ui = ThreadCheckingUIPort(owner)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui)
    _quote_setup(engine, tmp_path, "e06src")
    engine.options.quotes_change_enabled = False

    before = set(threading.enumerate())
    qe = QuotesEngine(engine)
    engine.quotes_engine = qe
    qe.start()
    started = set(threading.enumerate()) - before
    assert len(started) == 2, "QuotesEngine.start() started %s" % [t.name for t in started]
    assert _wait_for(lambda: engine.quote is not None), "no quote published"
    _stop_and_check(engine, owner, before, caplog, monkeypatch)


def test_e06_stop_cancels_throttled_set(tmp_path, monkeypatch, owner, caplog):
    """E-06 [throttled] (S6r): the real do_set_wp called twice within 1 s (the second arms
    the trailing Timer); body entries counted with a spy on its first callee,
    `write_filtered_wallpaper_origin` (the spy raises, so the body ends there; do_set_wp
    logs it). A second engine built in the same test runs its first do_set_wp at once
    (throttle state per instance). stop() on both → engine 1's body ran once, 0 runs in
    the 1.2 s after stop(); same criterion as [loops]."""
    _require_on_class("do_set_wp", "stop")
    ui = ThreadCheckingUIPort(owner)
    img = _image(tmp_path)
    entries = []

    class _Done(Exception):
        pass

    def _engine(tag):
        e = _make_engine(tmp_path / tag, monkeypatch, owner, ui)

        def spy(filename):
            entries.append((tag, filename))
            raise _Done(tag)

        e.write_filtered_wallpaper_origin = spy
        return e

    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    one = _engine("one")
    before = set(threading.enumerate())
    one.do_set_wp(img)
    one.do_set_wp(img)
    assert entries == [("one", img)], entries
    two = _engine("two")
    two.do_set_wp(img)
    assert entries == [("one", img), ("two", img)], "second engine's first do_set_wp deferred: %s" % entries
    two.stop()
    _stop_and_check(one, owner, before, caplog, monkeypatch)
    time.sleep(1.2)
    assert entries == [("one", img), ("two", img)], "do_set_wp ran after stop(): %s" % entries


class _FakeQuoteSource:
    """Built on IQuoteSource at call time (plugin base imports stay inside the test)."""

    @staticmethod
    def make(name, quotes):
        IQuoteSource = importlib.import_module("variety.plugins.IQuoteSource").IQuoteSource

        class Source(IQuoteSource):
            @classmethod
            def get_info(cls):
                return {"name": name, "description": "E-18 fake", "version": "0", "author": "-"}

            def needs_internet(self):
                return False

            def supports_search(self):
                return False

            def get_random(self):
                return [{"quote": q, "author": "A", "sourceName": name, "link": None} for q in quotes]

        return Source()


def _quote_setup(engine, tmp_path, name):
    """Quotes on, internet off, no tags/authors; engine.jumble holds one fake source `name`
    with quotes q1..q3 (E-06 [quotes], E-18 [quotes])."""
    Jumble = importlib.import_module("jumble.Jumble").Jumble
    engine.options.quotes_enabled = True
    engine.options.internet_enabled = False
    engine.options.quotes_tags = ""
    engine.options.quotes_authors = ""
    engine.options.quotes_disabled_sources = []
    src = _FakeQuoteSource.make(name, ["q1", "q2", "q3"])
    jumble = Jumble([])
    jumble.parent = engine
    jumble.plugins = []
    folder = str(tmp_path / "quote_plugins")
    src.jumble, src.path, src.folder = jumble, os.path.join(folder, name + ".py"), folder
    jumble.plugins.append({"plugin": src, "class": type(src), "info": type(src).get_info()})
    engine.jumble = jumble


def test_e18_quotes_on_owner(tmp_path, monkeypatch):
    """E-18 [quotes]: a QuotesEngine prepare iteration under ThreadScheduler writes
    `engine.quote` and runs `refresh_texts` on the owner thread (engine.scheduler.call_soon);
    0 violations."""
    VE = _engine_cls()
    QuotesEngine = importlib.import_module("variety.QuotesEngine").QuotesEngine

    class RecordingEngine(VE):
        def __init__(self, *a, **k):
            object.__setattr__(self, "quote_writes", [])
            object.__setattr__(self, "refresh_threads", [])
            object.__setattr__(self, "_quote_value", None)
            super().__init__(*a, **k)

        @property
        def quote(self):
            return self._quote_value

        @quote.setter
        def quote(self, value):
            self.quote_writes.append((threading.get_ident(), value))
            object.__setattr__(self, "_quote_value", value)

        def refresh_texts(self):
            self.refresh_threads.append(threading.get_ident())

    owner = ThreadScheduler(name="e18-owner")
    owner.start()
    qe = None
    t = None
    try:
        ui = ThreadCheckingUIPort(owner)
        engine = _make_engine(tmp_path, monkeypatch, owner, ui, cls=RecordingEngine)
        _quote_setup(engine, tmp_path, "e18src")

        qe = QuotesEngine(engine)
        qe.update_plugins()
        qe.prepared, qe.position, qe.cache = [], 0, {}
        qe.prepared_lock = threading.Lock()
        qe.prepare_event, qe.change_event = threading.Event(), threading.Event()
        qe.started = qe.running = True
        qe.last_change_time = time.time()
        qe.last_error_notification_time = 0
        engine.quotes_engine = qe
        engine.quote_writes.clear()

        t = threading.Thread(target=qe.prepare_thread, name="e18-quotes-prepare", daemon=True)
        t.start()
        assert _wait_for(lambda: engine.refresh_threads), "refresh_texts never ran"
        writes = [w for w in engine.quote_writes if w[1] is not None]
        assert writes, "engine.quote never written"
        assert {w[0] for w in writes} == {owner.owner_thread()}, writes
        assert set(engine.refresh_threads) == {owner.owner_thread()}
    finally:
        if qe is not None:
            qe.running = False
            qe.prepare_event.set()
        if t is not None:
            t.join(JOIN_S)
        owner.stop(2.0)
    assert t is not None and not t.is_alive()
    assert _thread_violations() == []
