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

"""E-01, E-02, E-07, E-08, E-16, E-17, E-18 [partition, any_thread] and the signature check:
engine extraction, state and constructor rows.

`variety/core/engine.py` holds `VarietyEngine(options, scheduler, ui_port,
platform, *, quote_renderer=None)`, which implements `EngineFacade`.
VarietyWindow keeps one-line forwarders. The engine takes its Scheduler and
Platform by constructor only (E-16).

Engine attribute names these tests rely on: `options`, `scheduler`,
`ui_port`, `platform`, `quote_renderer`.

E-03, E-04, E-05, E-06 and E-18 [quotes] are in `tests/core/test_engine_threads.py`.
Shared helpers in `tests/core/_engine_support.py`.
"""

import ast
import dataclasses
import importlib
import inspect
import threading
import typing
from pathlib import Path

import pytest

import variety.profile as _profile_module
from tests._harness import violations
from tests.core._engine_support import (
    CORE, ENGINE_PY, JOIN_S, _core_modules, _engine_cls, _landed_facade, _make_engine, _options,
    _params, _rel, _thread_violations,
)
from variety.platform import get_platform

# Frozen TrayState fields, in order.
TRAY_STATE_FIELDS = [
    "file", "auto_changed", "deleteable", "favs_op", "has_source", "origin_label",
    "origin_enabled", "author_label", "can_prev", "can_fast_forward", "has_downloaders",
    "has_downloads", "has_image_url", "change_enabled", "quotes_visible", "quote_has_author",
    "quote_source_name", "quote_can_prev", "quotes_change_enabled", "quote_in_favorites",
    "quote_favorites_exist", "no_effects_visible", "no_effects_active", "icon",
]

# EngineFacade members any thread may use.
ANY_THREAD_EXPECTED = {
    "banned", "config_folder", "current", "jumble", "options", "quote",
    "real_download_folder", "running", "server_options", "used",
    "size_ok", "show_notification", "get_source", "get_folder_of_source",
    "determine_favorites_operation", "get_actual_copyto_folder", "get_display_modes",
}

# E-16: process-global accessors core code must not call (scheduler.py defines them).
GLOBAL_CALLS = {"current", "current_scheduler", "set_current", "get_platform"}
# E-16: the `Util` platform delegates are process-global
# reads too (`Util.py:517-529`, `:722-723`); the scan set adds `variety/Options.py`.
UTIL_DELEGATES = {"get_primary_display_size", "get_multimonitor_display_size",
                  "get_xdg_pictures_folder"}
OPTIONS_PY = CORE.parent / "Options.py"
QUOTE_WRITER_PY = CORE.parent / "QuoteWriter.py"
# `QuoteWriter.write_quote`, the seam of the GTK window,
# left with the window, and `E16_KEPT` with it: the scan reads all of `variety/QuoteWriter.py`.


def e16_scope(options_py=OPTIONS_PY):
    """E-16 scan set: `variety/core/**` minus `scheduler.py`, plus `variety/Options.py` (or the
    given copy of it) and `variety/QuoteWriter.py`."""
    return _core_modules(exclude=("scheduler.py",)) + [Path(options_py), QUOTE_WRITER_PY]


def _rel_any(path):
    try:
        return _rel(path)
    except ValueError:
        return Path(path).as_posix()


# --------------------------------------------------------------- AST checkers


def scan_no_window(paths):
    """E-07: hits of `VarietyWindow` / `get_instance` (names, attributes, imports)."""
    hits = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id in ("VarietyWindow", "get_instance"):
                hits.append((_rel(path), node.lineno, node.id))
            elif isinstance(node, ast.Attribute) and node.attr in ("VarietyWindow", "get_instance"):
                hits.append((_rel(path), node.lineno, node.attr))
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                names = [a.name for a in node.names]
                if mod.endswith("VarietyWindow") or "VarietyWindow" in names:
                    hits.append((_rel(path), node.lineno, "import " + mod))
            elif isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.endswith("VarietyWindow"):
                        hits.append((_rel(path), node.lineno, "import " + a.name))
    return hits


def scan_process_globals(paths):
    """E-16: calls of `current`/`current_scheduler`/`set_current`/`get_platform`, any use
    of `on_owner`, imports of those names under any alias (`... import get_platform as gp`),
    and `global` statements; calls `Util.<delegate>()` of the three `Util` platform
    delegates."""
    hits = []
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
        rel = _rel_any(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                f = node.func
                name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
                if name in GLOBAL_CALLS:
                    hits.append((rel, node.lineno, name + "()"))
                elif (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                      and f.value.id == "Util" and f.attr in UTIL_DELEGATES):
                    hits.append((rel, node.lineno, "Util.%s()" % f.attr))
            elif isinstance(node, ast.Name) and node.id == "on_owner":
                hits.append((rel, node.lineno, "on_owner"))
            elif isinstance(node, ast.Attribute) and node.attr == "on_owner":
                hits.append((rel, node.lineno, "on_owner"))
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    if a.name in GLOBAL_CALLS | {"on_owner"}:
                        hits.append((rel, node.lineno, "import " + a.name))
            elif isinstance(node, ast.Global):
                hits.append((rel, node.lineno, "global " + ", ".join(node.names)))
    return hits


def _engine_scanned(paths):
    assert ENGINE_PY in paths, "variety/core/engine.py missing: the checker's scope has no engine"


# ================================================================ state and constructor rows


def test_e01_constructor_signature():
    """E-01: VarietyEngine(options, scheduler, ui_port, platform, *, quote_renderer=None)."""
    params = list(inspect.signature(_engine_cls()).parameters.values())
    pos = [p.name for p in params if p.kind == p.POSITIONAL_OR_KEYWORD]
    kwonly = [(p.name, p.default) for p in params if p.kind == p.KEYWORD_ONLY]
    other = [(p.name, p.kind.name) for p in params
             if p.kind not in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
    assert pos == ["options", "scheduler", "ui_port", "platform"]
    assert kwonly == [("quote_renderer", None)]
    assert other == []


def test_e02_landed_facade_members_exist(tmp_path, monkeypatch, scheduler, ui):
    """E-02: every landed EngineFacade member exists on VarietyEngine (attributes after
    construction alone, methods on the class)."""
    VE = _engine_cls()
    attrs, methods = _landed_facade()
    engine = VE(_options(tmp_path, monkeypatch), scheduler, ui, get_platform())
    missing_attrs = [a for a in attrs if not hasattr(engine, a)]
    missing_methods = [m for m in methods if not callable(getattr(VE, m, None))]
    assert missing_attrs == [], "attributes not set by the constructor: %s" % missing_attrs
    assert missing_methods == [], "methods missing on VarietyEngine: %s" % missing_methods


def test_sig1_signatures_equal_facade():
    """Landed member signatures equal EngineFacade's (names, kinds, defaults);
    TrayState fields equal `TRAY_STATE_FIELDS`."""
    VE = _engine_cls()
    facade = importlib.import_module("variety.core.facade").EngineFacade
    _attrs, methods = _landed_facade()
    diffs = []
    for m in methods:
        want, got = _params(getattr(facade, m)), _params(getattr(VE, m))
        if want != got:
            diffs.append((m, want, got))
    assert diffs == [], "signature differences (member, facade, engine): %s" % diffs
    TrayState = importlib.import_module("variety.core.ui_port").TrayState
    assert dataclasses.is_dataclass(TrayState)
    assert TrayState.__dataclass_params__.frozen
    assert [f.name for f in dataclasses.fields(TrayState)] == TRAY_STATE_FIELDS


def test_e07_no_global_window():
    """E-07: no `VarietyWindow` or `get_instance` anywhere under variety/core; engine.py scanned."""
    paths = _core_modules()
    _engine_scanned(paths)
    assert scan_no_window(paths) == []


def test_e16_no_process_globals_zero():
    """E-16 [zero]: no current()/current_scheduler()/set_current()/get_platform() call, no
    `Util` platform delegate call and no on_owner in variety/core except scheduler.py (the
    headless host lives in variety/host.py, outside core) and in variety/Options.py;
    engine.py and Options.py scanned. The set holds `variety/QuoteWriter.py`; the scan has
    no kept hit."""
    paths = e16_scope()
    _engine_scanned(paths)
    assert OPTIONS_PY in paths and QUOTE_WRITER_PY in paths
    assert scan_process_globals(paths) == []


def test_e16_planted_global_flagged():
    """E-16 [planted] (known-bad): a planted core module with an aliased `current` import
    and `current_scheduler().call_soon(f)`, an aliased `get_platform` import and a function
    with `global _x` → each flagged by E-16's checker."""
    bad = CORE / "_bad_global.py"
    assert not bad.exists(), "%s left over from an earlier run" % bad
    try:
        bad.write_text(
            "from variety.core.scheduler import current as current_scheduler\n"
            "from variety.platform import get_platform as gp\n"
            "\n"
            "\n"
            "def f():\n"
            "    current_scheduler().call_soon(f)\n"
            "\n"
            "\n"
            "def g():\n"
            "    global _x\n"
            "    _x = gp\n",
            encoding="utf-8")
        paths = _core_modules(exclude=("scheduler.py",))
        hits = scan_process_globals(paths)
    finally:
        bad.unlink(missing_ok=True)
    assert not bad.exists()
    _engine_scanned(paths)
    assert ("variety/core/_bad_global.py", 6, "current_scheduler()") in hits, hits
    assert ("variety/core/_bad_global.py", 1, "import current") in hits, hits
    assert ("variety/core/_bad_global.py", 2, "import get_platform") in hits, hits
    assert ("variety/core/_bad_global.py", 10, "global _x") in hits, hits


@pytest.mark.parametrize("case", ["planted_delegate", "planted_options"])
def test_e16_01_scope(case, tmp_path):
    """E-16 scope (known-bad): [planted_delegate] a planted
    core module calling `Util.get_primary_display_size()` → flagged; [planted_options] a
    scratch copy of `variety/Options.py` with one `get_platform()` call inserted, passed as the
    scope's Options file → the inserted line flagged, naming the copy."""
    if case == "planted_delegate":
        bad = CORE / "_bad_delegate.py"
        assert not bad.exists(), "%s left over from an earlier run" % bad
        try:
            bad.write_text("from variety.Util import Util\n"
                           "\n"
                           "\n"
                           "def f():\n"
                           "    return Util.get_primary_display_size()\n", encoding="utf-8")
            hits = scan_process_globals(e16_scope())
        finally:
            bad.unlink(missing_ok=True)
        assert not bad.exists()
        assert ("variety/core/_bad_delegate.py", 5, "Util.get_primary_display_size()") in hits, \
            hits
    else:
        lines = OPTIONS_PY.read_text(encoding="utf-8").splitlines()
        lines.append("_e16_planted = get_platform()")
        scratch = tmp_path / "Options.py"
        scratch.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths = e16_scope(options_py=scratch)
        assert scratch in paths, paths
        hits = scan_process_globals(paths)
        named = [h for h in hits if h[0] == scratch.as_posix() and h[1] == len(lines)
                 and h[2] == "get_platform()"]
        assert named, hits


def test_e17_adapter_one_scheduler_one_platform(tmp_path):
    """E-17: make_engine_subject() → engine.platform is get_platform(); engine.scheduler
    forwards to current(), so call_soon lands in the sync_timers log."""
    _subject = importlib.import_module("tests.characterization._subject")
    VE = _engine_cls()
    _subject.begin_test(tmp_path)
    try:
        s = _subject.make_engine_subject()
        assert isinstance(s, VE), type(s).__mro__
        assert s.platform is get_platform()
        log = _subject.sync_timers(run=True)  # after construction: forwarding is resolved per call
        ran = []

        def f(x):
            ran.append(x)

        s.scheduler.call_soon(f, 1)
        assert [(e.kind, e.func, e.args) for e in log.scheduled] == [("call_soon", f, (1,))]
        assert ran == [1]
    finally:
        _subject.undo_patches()


def test_e18_partition():
    """E-18 [partition]: facade.ANY_THREAD == the 17 names of `ANY_THREAD_EXPECTED`, all
    EngineFacade members."""
    facade = importlib.import_module("variety.core.facade")
    members = set(typing.get_protocol_members(facade.EngineFacade))
    any_thread = set(facade.ANY_THREAD)
    assert any_thread == ANY_THREAD_EXPECTED
    assert any_thread <= members


def _facade_fake():
    facade = importlib.import_module("variety.core.facade").EngineFacade
    attrs = set(facade.__annotations__)
    ns = {m: (lambda self, *a, **k: None)
          for m in typing.get_protocol_members(facade) if m not in attrs}
    obj = type("_FacadeFake", (), ns)()
    for a in attrs:
        setattr(obj, a, None)
    return obj, attrs


def test_e18_any_thread(scheduler):
    """E-18 [any_thread]: thread_checked(fake, scheduler, any_thread=ANY_THREAD): every
    any-thread member used from a worker → 0 violations; an owner-only member from the
    same worker → 1."""
    facade = importlib.import_module("variety.core.facade")
    from tests._harness.threadcheck import thread_checked
    fake, attrs = _facade_fake()
    proxy = thread_checked(fake, scheduler, any_thread=facade.ANY_THREAD)
    errors, owner_only = [], []

    def worker():
        for name in sorted(ANY_THREAD_EXPECTED):
            try:
                value = getattr(proxy, name)
                if name not in attrs:
                    value()
            except BaseException as e:  # the violation is a BaseException by design
                errors.append((name, type(e).__name__))
        start = violations.size()
        try:
            proxy.next_wallpaper()
        except BaseException as e:
            owner_only.append(type(e).__name__)
        owner_only.append(len(violations.consume("thread", start)))

    t = threading.Thread(target=worker)
    t.start()
    t.join(JOIN_S)
    assert not t.is_alive()
    assert errors == [], "any-thread members rejected off the owner: %s" % errors
    assert owner_only == ["ThreadRuleViolation", 1]
    assert _thread_violations() == []


# One value per key: configobj rejects a repeated key, and Options then reads defaults.
_E08_SAFE_MODE = {"changed": "True", "unchanged": "False"}


@pytest.mark.parametrize("case", ["changed", "unchanged"])
def test_e08_reload_config(case, tmp_path, monkeypatch, scheduler, ui):
    """E-08: an options change should_clear_prepared flags → prepared cleared,
    image_count reset; unchanged → prepared and image_count kept. Both: UIPort.refresh_tray
    at least once after the owner runs pending work (upstream :530), 0 violations."""
    base = "safe_mode = False\nclock_enabled = False\nquotes_enabled = False\ninternet_enabled = False\n"
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui, conf=base,
                          prepared=["kept.jpg"], image_count=7)
    conf = Path(_profile_module.get_profile_path(), "variety.conf")
    conf.write_text(base.replace("safe_mode = False", "safe_mode = " + _E08_SAFE_MODE[case]),
                    encoding="utf8")
    engine.reload_config()
    scheduler.run_pending()
    tray = [c for c in ui.calls if c[0] == "refresh_tray"]
    if case == "changed":
        assert engine.prepared == []
        assert engine.prepared_cleared is True
        assert engine.image_count == -1
    else:
        assert engine.prepared == ["kept.jpg"]
        assert engine.prepared_cleared is False
        assert engine.image_count == 7
    assert len(tray) >= 1, ui.names()
    assert _thread_violations() == []


# ---------------------------------------------------------------- E-16 over QuoteWriter.py

def test_e16_02_quote_writer(tmp_path):
    """E-16 over `variety/QuoteWriter.py`. Control first: a
    scratch copy of the file with a planted `get_platform()` call → the scan reports that
    one hit; the file as it is → none. Then: `e16_scope()` holds the file, so E-16 [zero]
    scans all of it, and the file defines no `write_quote` (it left with its one caller,
    `variety/VarietyWindow.py:290` at `characterization-dr2`)."""
    source = QUOTE_WRITER_PY.read_text(encoding="utf-8")
    scratch = tmp_path / "QuoteWriter.py"
    scratch.write_text(source.rstrip("\n") + "\n_e16_planted = get_platform()\n",
                       encoding="utf-8")
    assert [h[2] for h in scan_process_globals([scratch])] == ["get_platform()"]
    scratch.write_text(source, encoding="utf-8")
    assert scan_process_globals([scratch]) == []
    assert QUOTE_WRITER_PY in e16_scope(), "variety/QuoteWriter.py is not in the E-16 scan set"
    assert scan_process_globals([QUOTE_WRITER_PY]) == []
    defined = [n.name for n in ast.walk(ast.parse(source))
               if isinstance(n, ast.FunctionDef) and n.name == "write_quote"]
    assert defined == [], "variety/QuoteWriter.py still defines write_quote"
