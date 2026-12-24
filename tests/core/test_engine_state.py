"""E-01, E-02, SIG-1, E-07, E-08, E-16, E-17, E-18 [partition, any_thread]: engine
extraction, half [3.1a1] (TP-3.1).

`variety/core/engine.py` holds `VarietyEngine(options, scheduler, ui_port,
platform, *, quote_renderer=None)`, which implements `EngineFacade`.
VarietyWindow keeps one-line forwarders. The engine takes its Scheduler and
Platform by constructor only (E-16, W2-SE F-1).

Engine attribute names these tests rely on: `options`, `scheduler`,
`ui_port`, `platform`, `quote_renderer`.

Halves (TP-3.1 split, S4; fallback applied at S5, size over 1,500): `[3.1a1]` here;
`[3.1a2]` E-03, E-04, E-05, E-06, E-18 [quotes] in
`tests/core/test_engine_threads.py`. Shared helpers in `tests/core/_engine_support.py`.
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

# TP-2.1 "Signatures frozen at S6": TrayState fields, in order.
TRAY_STATE_FIELDS = [
    "file", "auto_changed", "deleteable", "favs_op", "has_source", "origin_label",
    "origin_enabled", "author_label", "can_prev", "can_fast_forward", "has_downloaders",
    "has_downloads", "has_image_url", "change_enabled", "quotes_visible", "quote_has_author",
    "quote_source_name", "quote_can_prev", "quotes_change_enabled", "quote_in_favorites",
    "quote_favorites_exist", "no_effects_visible", "no_effects_active", "icon",
]

# Step 2 S14 ruling (W2-SE F-3): EngineFacade members any thread may use.
ANY_THREAD_EXPECTED = {
    "banned", "config_folder", "current", "jumble", "options", "quote",
    "real_download_folder", "running", "server_options", "used",
    "size_ok", "show_notification", "get_source", "get_folder_of_source",
    "determine_favorites_operation", "get_actual_copyto_folder", "get_display_modes",
}

# E-16: process-global accessors core code must not call (scheduler.py defines them).
GLOBAL_CALLS = {"current", "current_scheduler", "set_current", "get_platform"}
# E-16 (TP-6.1b; W2-SE2 F-2, W2-SE1 F-4): the `Util` platform delegates are process-global
# reads too (`Util.py:517-529`, `:722-723`); the scan set adds `variety/Options.py`.
UTIL_DELEGATES = {"get_primary_display_size", "get_multimonitor_display_size",
                  "get_xdg_pictures_folder"}
OPTIONS_PY = CORE.parent / "Options.py"
QUOTE_WRITER_PY = CORE.parent / "QuoteWriter.py"
# E16-02 (TP-7.2a; review S12s FIX-47): the two hits of `variety/QuoteWriter.py` that stay
# until 8.4, as (file, hit text). `QuoteWriter.write_quote` is the seam of the frozen GTK
# window (`variety/VarietyWindow.py:290`) and reads the platform through `get_platform()`.
E16_KEPT = (("variety/QuoteWriter.py", "import get_platform"),
            ("variety/QuoteWriter.py", "get_platform()"))


def e16_scope(options_py=OPTIONS_PY):
    """E-16 scan set: `variety/core/**` minus `scheduler.py`, plus `variety/Options.py` (or the
    given copy of it) and `variety/QuoteWriter.py` (TP-7.2a, E16-02)."""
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
    and `global` statements (S6r, W2-SE1 F-1, F-5); calls `Util.<delegate>()` of the three
    `Util` platform delegates (TP-6.1b)."""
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


def scan_less_kept(paths, kept=E16_KEPT):
    """The hits of `scan_process_globals(paths)` less one hit per pair of `kept` ((file, hit
    text)): a second `get_platform()` call in a kept file stays a hit."""
    left, kept = [], list(kept)
    for hit in scan_process_globals(paths):
        if (hit[0], hit[2]) in kept:
            kept.remove((hit[0], hit[2]))
        else:
            left.append(hit)
    return left


def _engine_scanned(paths):
    assert ENGINE_PY in paths, "variety/core/engine.py missing: the checker's scope has no engine"


# ================================================================ [3.1a1] rows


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
    """SIG-1: landed member signatures equal EngineFacade's (names, kinds, defaults);
    TrayState fields equal the TP-2.1 list."""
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
    headless host left core at [5.1b] for variety/host.py; TP-5.1b, S6 FIX-4) and in
    variety/Options.py (TP-6.1b; RED-B until `[6.1b]`: `Options.py` `get_platform`, the
    `imaging.py` delegate calls); engine.py and Options.py scanned. From 7.2a the set
    holds `variety/QuoteWriter.py` and the scan is read less `E16_KEPT` (E16-02)."""
    paths = e16_scope()
    _engine_scanned(paths)
    assert OPTIONS_PY in paths and QUOTE_WRITER_PY in paths
    assert scan_less_kept(paths) == []


def test_e16_planted_global_flagged():
    """E-16 [planted] (known-bad): a planted core module with an aliased `current` import
    and `current_scheduler().call_soon(f)`, an aliased `get_platform` import and a function
    with `global _x` → each flagged by E-16's checker (S6r)."""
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
    """E16-01 (TP-6.1b; W2-SE1 F-4, W2-SE2 F-2; known-bad): [planted_delegate] a planted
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
    """E-18 [partition]: facade.ANY_THREAD == the 17 names of the S14 ruling, all EngineFacade members."""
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


# ---------------------------------------------------------------- E16-02 (TP-7.2a; GP-2)

def test_e16_02_quote_writer(tmp_path):
    """E16-02 (TP-7.2a opening row; GP-2; INV with control, ruled S12s FIX-47;
    `variety/QuoteWriter.py:46`, `:250`). Control first: a scratch copy of the file with a
    second `get_platform()` call → `scan_less_kept` leaves one `get_platform()` hit; the
    file as it is → none. Then: `e16_scope()` holds the file, so E-16 [zero] scans it; its
    hits equal the two of `E16_KEPT`; the one `get_platform()` call lies inside
    `write_quote` (AST); `variety/VarietyWindow.py` names `QuoteWriter.write_quote` (when
    it no longer does, this node fails and `E16_KEPT` goes)."""
    source = QUOTE_WRITER_PY.read_text(encoding="utf-8")
    scratch = tmp_path / "QuoteWriter.py"
    scratch.write_text(source.rstrip("\n") + "\n_e16_planted = get_platform()\n",
                       encoding="utf-8")
    kept = [(scratch.as_posix(), text) for _file, text in E16_KEPT]
    left = scan_less_kept([scratch], kept)
    assert [h[2] for h in left] == ["get_platform()"], left
    scratch.write_text(source, encoding="utf-8")
    assert scan_less_kept([scratch], kept) == []
    assert QUOTE_WRITER_PY in e16_scope(), "variety/QuoteWriter.py is not in the E-16 scan set"
    hits = scan_process_globals([QUOTE_WRITER_PY])
    assert sorted((h[0], h[2]) for h in hits) == sorted(E16_KEPT), hits
    spans = [(n.lineno, n.end_lineno) for n in ast.walk(ast.parse(source))
             if isinstance(n, ast.FunctionDef) and n.name == "write_quote"]
    calls = [h[1] for h in hits if h[2] == "get_platform()"]
    assert len(spans) == 1 and len(calls) == 1, (spans, calls)
    assert spans[0][0] <= calls[0] <= spans[0][1], (spans, calls)
    window = (CORE.parent / "VarietyWindow.py").read_text(encoding="utf-8")
    assert "QuoteWriter.write_quote" in window
