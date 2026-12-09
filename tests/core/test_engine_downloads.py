"""E-09..E-14: engine extraction, half 3.1b (TP-3.1): downloads, history, favorites ops,
`move_or_copy_file`.

Thread tests run under a started `ThreadScheduler` with `ThreadCheckingUIPort`;
the engine methods run on a worker, so a UIPort call the engine makes without
`self.scheduler` is a `thread` violation. Downloaders are fakes (no network).
Each case first asserts its methods on the `VarietyEngine` class (S4b F-6
pattern; the F-1 no-ops sit on the instance).
Shared helpers in `tests/core/_engine_support.py`; `owner` fixture in `tests/core/conftest.py` (S6 F-13).
"""

import ast
import inspect
import os
import shutil
import textwrap
import threading

from tests._harness.threadcheck import ThreadCheckingUIPort
from tests.core._engine_support import (
    JOIN_S, TEST_JPG, VW_PY, _csv_rows, _engine_cls, _forwards, _make_engine, _require_on_class,
    _thread_violations, _wait_for,
)


def _image(tmp_path, name="a.jpg", folder="images"):
    d = tmp_path / folder
    d.mkdir(exist_ok=True)
    p = d / name
    shutil.copyfile(TEST_JPG, p)
    return str(p)


def _on_worker(fn, *args):
    """Run fn(*args) on a fresh worker thread; re-raise its exception here."""
    out = {}

    def run():
        try:
            out["value"] = fn(*args)
        except BaseException as e:  # noqa: BLE001  re-raised on the test thread
            out["error"] = e

    t = threading.Thread(target=run, name="e3_1b-worker", daemon=True)
    t.start()
    t.join(JOIN_S)
    assert not t.is_alive(), "worker did not finish"
    if "error" in out:
        raise out["error"]
    return out.get("value")


class _FakeDownloader:
    """Downloader double: `download_one` returns `file` once, then None."""

    def __init__(self, file, target_folder):
        self.file = file
        self.target_folder = target_folder
        self.state = {}
        self.saved = 0

    def download_one(self):
        f, self.file = self.file, None
        return f

    def is_refresher(self):
        return False

    def save_state(self):
        self.saved += 1


def test_e09_delegation_3_1b():
    """E-09: each CSV `core/engine` / `3.1b` row: VarietyEngine has the method and the
    VarietyWindow body forwards to self.engine.<m>."""
    VE = _engine_cls()
    rows = sorted({r["method"] for r in _csv_rows()
                   if r["kind"] == "method" and r["destination"] == "core/engine"
                   and r["subtask"] == "3.1b"})
    assert rows, "no core/engine 3.1b rows"
    tree = ast.parse(VW_PY.read_text(encoding="utf-8"), filename=str(VW_PY))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VarietyWindow")
    defs = {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    problems = []
    for m in rows:
        if not callable(getattr(VE, m, None)):
            problems.append((m, "missing on VarietyEngine"))
        if m not in defs:
            problems.append((m, "no VarietyWindow forwarder"))
        elif not _forwards(defs[m], m):
            problems.append((m, "VarietyWindow body is not a forwarder"))
    assert problems == [], problems


def test_e10_download_path_thumbs_add_on_owner(tmp_path, monkeypatch, owner):
    """E-10: a fake downloader's file → register_downloaded_file →
    UIPort.thumbs_add("downloads", file) on the owner (W2-SE N-1)."""
    _require_on_class("download_one_from", "register_downloaded_file", "refresh_thumbs_downloads")
    ui = ThreadCheckingUIPort(owner)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui)
    engine.options.quota_enabled = False
    file = _image(tmp_path, "dl.jpg", folder="downloaded")
    dl = _FakeDownloader(file, str(tmp_path / "downloaded"))
    _on_worker(engine.download_one_from, dl)
    assert _wait_for(lambda: "thumbs_add" in ui.names()), ui.names()
    adds = [c for c in ui.calls if c[0] == "thumbs_add"]
    assert adds[0][1][:2] == ("downloads", file), adds
    assert dl.state.get("last_download_success"), dl.state
    assert _thread_violations() == []


def test_e11_download_thread_rule(tmp_path, monkeypatch, owner):
    """E-11: one download_thread iteration under ThreadScheduler with ThreadCheckingUIPort
    → ≥ 1 UIPort call, 0 thread violations."""
    _require_on_class("download_thread", "_available_downloaders", "download_one_from")
    ui = ThreadCheckingUIPort(owner)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui)
    engine.options.internet_enabled = True
    engine.options.quota_enabled = False
    file = _image(tmp_path, "dl.jpg", folder="downloaded")
    engine.downloaders = [_FakeDownloader(file, str(tmp_path / "downloaded"))]
    t = threading.Thread(target=engine.download_thread, name="e11-download", daemon=True)
    t.start()
    try:
        got = _wait_for(lambda: ui.calls)
    finally:
        engine.running = False
        engine.dl_event.set()
        t.join(JOIN_S)
    assert not t.is_alive(), "download_thread did not stop"
    assert got, "no UIPort call from one download iteration"
    assert _thread_violations() == []


def test_e12_favorites_ops_refresh_on_owner(tmp_path, monkeypatch, owner):
    """E-12: copy_to_favorites and move_to_favorites called on a worker → the UI refresh
    reaches UIPort on the owner through the scheduler: copy → refresh_tray; move → a
    thumbs_mark_active call whose first argument is the new favorites path (S6 F-11: the
    refresh set_wp_throttled makes); 0 thread violations."""
    _require_on_class("copy_to_favorites", "move_to_favorites", "move_or_copy_file",
                      "is_in_favorites", "report_image_favorited")
    ui = ThreadCheckingUIPort(owner)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui)
    copied = _image(tmp_path, "c.jpg")
    _on_worker(engine.copy_to_favorites, copied)
    assert os.path.exists(os.path.join(engine.options.favorites_folder, "c.jpg"))
    assert _wait_for(lambda: "refresh_tray" in ui.names()), ui.names()

    moved = _image(tmp_path, "m.jpg")
    engine.current = moved
    engine.do_set_wp = lambda *a, **k: None
    _on_worker(engine.move_to_favorites, moved)
    new_file = os.path.join(engine.options.favorites_folder, "m.jpg")
    assert os.path.exists(new_file) and not os.path.exists(moved)
    assert engine.current == new_file
    assert _wait_for(lambda: [c for c in ui.calls
                              if c[0] == "thumbs_mark_active" and c[1][:1] == (new_file,)]), ui.calls
    assert _thread_violations() == []


def test_e13_history_round_trip(tmp_path, monkeypatch, scheduler, ui):
    """E-13: save_history then load_history → same `used` and `position`."""
    _require_on_class("save_history", "load_history")
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui)
    engine.get_desktop_wallpaper = lambda: None  # Platform.get_wallpaper row, 3.2
    used = [_image(tmp_path, "h%d.jpg" % i) for i in range(3)]
    engine.used, engine.position = list(used), 1
    engine.save_history()
    engine.used, engine.position = [], 0
    engine.load_history()
    scheduler.run_pending()
    assert (engine.used, engine.position) == (used, 1)


def test_e14_copy_failure_alerts(tmp_path, monkeypatch, owner):
    """E-14: move_or_copy_file failing, called on a worker under ThreadScheduler → returns
    False; UIPort.alert once (warning=True) on the owner; 0 thread violations (S6 F-12);
    the engine method names no Gtk (SE F-9)."""
    _require_on_class("move_or_copy_file")
    VE = _engine_cls()
    ui = ThreadCheckingUIPort(owner)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui)
    missing = str(tmp_path / "missing.jpg")
    to = str(tmp_path / "to")
    os.makedirs(to)
    ok = _on_worker(engine.move_or_copy_file, missing, to, "favorites", shutil.copy)
    assert ok is False
    assert _wait_for(lambda: "alert" in ui.names()), ui.calls
    alerts = [c for c in ui.calls if c[0] == "alert"]
    assert len(alerts) == 1, ui.calls
    assert alerts[0][2].get("warning") is True, alerts
    assert _thread_violations() == []
    src = textwrap.dedent(inspect.getsource(VE.move_or_copy_file))
    assert "Gtk" not in {n.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Name)}
