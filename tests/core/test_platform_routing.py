"""CM-05, CM-08, CM-09, E-15: platform routing, half [3.2b1] (TP-3.2; S10 C-35, F-16).

Binding (S6r, W2-SE1 F-1): `variety/core/commands.py` defines `CommandsMixin`;
`class VarietyEngine(ImagingMixin, CommandsMixin)`. The 13 Platform-routed
`core/commands` methods and `get_desktop_wallpaper` / `set_desktop_wallpaper`
are `CommandsMixin` methods; wallpaper, trash, open, autostart and edit go
through the engine's Platform; slideshow through `tool_path("variety-slideshow")`.

FakePlatform from `get_platform()` (reset per test, PS-09); Platform calls are
read from `FakePlatform.calls` or from a recorder set on the instance. The
imaging and commands modules' `subprocess` is replaced by a recorder in every
case (no process starts). Shared helpers in `tests/core/_engine_support.py`;
fixtures in `tests/core/conftest.py`. The [3.2b2] cases are in
`tests/core/test_commands.py`.
"""

import ast
import os
import threading

import pytest

from tests.core._engine_support import (
    ARGV_DELAY_MS, LANDED, VW_PY, _call_closure_problems, _commands, _csv_rows, _drain,
    _engine, _engine_cls, _images, _on_thread, _platform_names, _record_set_wallpaper,
    _thread_violations, _wait_for,
)
from variety.platform import get_platform
from variety.profile import get_profile_path


# ---------------------------------------------------------------- CM-05


@pytest.mark.parametrize("case", ["open_folder", "open_file", "create_autostart_entry",
                                  "edit_prefs_file", "move_to_trash", "on_start_slideshow"])
def test_cm05_non_cli_platform_bound(case, tmp_path, monkeypatch, scheduler, ui):
    """CM-05: open_folder → open_path(dirname); open_file → open_path(realpath);
    create_autostart_entry → set_autostart(True, <profile path>); edit_prefs_file →
    edit_file(<config>/variety.conf); move_to_trash → trash; on_start_slideshow →
    tool_path("variety-slideshow") consulted, nothing run when it is None."""
    a, b = _images(tmp_path)
    engine, runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a, used=[a, b], position=0)
    platform = get_platform()
    try:
        if case == "open_folder":
            engine.open_folder()
            assert _platform_names("open_path") == [("open_path", (os.path.dirname(a),))]
        elif case == "open_file":
            engine.open_file()
            assert _platform_names("open_path") == [("open_path", (os.path.realpath(a),))]
        elif case == "create_autostart_entry":
            engine.create_autostart_entry()
            assert _platform_names("set_autostart") == [("set_autostart", (True, get_profile_path()))]
        elif case == "edit_prefs_file":
            reloads = []
            engine.reload_config = lambda *a, **k: reloads.append(threading.get_ident())
            engine.edit_prefs_file()
            assert _drain(scheduler, lambda: reloads), get_platform().calls
            assert _platform_names("edit_file") == [
                ("edit_file", (os.path.join(engine.config_folder, "variety.conf"),))]
        elif case == "move_to_trash":
            engine.move_to_trash(a)
            assert _drain(scheduler, lambda: _platform_names("trash")), get_platform().calls
            assert _platform_names("trash") == [("trash", (a,))]
        else:
            lookups = []
            real = platform.tool_path

            def tool_path(name):
                lookups.append(name)
                return real(name)

            monkeypatch.setattr(platform, "tool_path", tool_path)
            engine.on_start_slideshow()
            scheduler.advance(ARGV_DELAY_MS)
            assert "variety-slideshow" in lookups, lookups
            assert runs.calls == [], runs.calls
            assert _platform_names("run_hook") == []
    finally:
        engine.stop()
    assert _thread_violations() == []


# ---------------------------------------------------------------- CM-08


def test_cm08_edit_file_blocks_off_owner(tmp_path, monkeypatch, scheduler, ui):
    """CM-08 (W2-SE F-4): edit_prefs_file → Platform.edit_file runs off the owner thread and
    blocks; reload_config is not called while it waits; after it returns and the owner
    queue runs, reload_config once on the owner, after edit_file."""
    a, _b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a)
    release = threading.Event()
    log = []

    def edit_file(path):
        log.append(("edit_file", threading.get_ident(), path))
        release.wait(10)

    monkeypatch.setattr(get_platform(), "edit_file", edit_file)
    engine.reload_config = lambda *a, **k: log.append(("reload_config", threading.get_ident(), None))
    owner = scheduler.owner_thread()
    try:
        engine.edit_prefs_file()
        assert _wait_for(lambda: any(e[0] == "edit_file" for e in log)), "edit_file never called"
        scheduler.advance(ARGV_DELAY_MS)
        assert log[0][1] != owner, "edit_file ran on the owner thread"
        assert [e[0] for e in log] == ["edit_file"], log
        release.set()
        assert _drain(scheduler, lambda: any(e[0] == "reload_config" for e in log)), log
        assert [(e[0], e[1] == owner) for e in log] == [("edit_file", False), ("reload_config", True)]
    finally:
        release.set()
        engine.stop()
    assert _thread_violations() == []


# ---------------------------------------------------------------- CM-09


def _forwards_to(fn_node, name, owners=("commands", "CommandsMixin")):
    """True if the body (docstring dropped) is one `[return] self.engine.<name>(...)` or
    `[return] <owner>.<name>(...)` with <owner> in `owners`."""
    body = _body(fn_node)
    if len(body) != 1 or not isinstance(body[0], (ast.Expr, ast.Return)):
        return False
    call = body[0].value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and call.func.attr == name):
        return False
    target = call.func.value
    if isinstance(target, ast.Name):
        return target.id in owners
    return _is_self_engine(target)


def _body(fn_node):
    body = list(fn_node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    return body


def _is_self_engine(node):
    return (isinstance(node, ast.Attribute) and node.attr == "engine"
            and isinstance(node.value, ast.Name) and node.value.id == "self")


def _process_command_forwards(fn_node):
    """VarietyWindow.process_command: every call in the body is `self.engine.dispatch(...)` or
    `self.engine.query(...)`, and `dispatch` is among them (S6r)."""
    called = []
    for stmt in _body(fn_node):
        for n in ast.walk(stmt):
            if isinstance(n, ast.Call):
                f = n.func
                if not (isinstance(f, ast.Attribute) and _is_self_engine(f.value)
                        and f.attr in ("dispatch", "query")):
                    return False
                called.append(f.attr)
    return "dispatch" in called


def _is_self_platform(node):
    return (isinstance(node, ast.Attribute) and node.attr == "platform"
            and isinstance(node.value, ast.Name) and node.value.id == "self")


def _platform_clause_problems(module, landed, rows):
    """S12 F-20: for each landed method, every CSV `Platform.<member>` row names a
    `self.platform.<member>(…)` call in its CommandsMixin body (nested functions included);
    every `self.platform.<name>` in a CommandsMixin body names a `Platform` attribute."""
    from variety.platform.base import Platform

    path = module.__file__
    tree = ast.parse(open(path, encoding="utf-8").read(), filename=str(path))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "CommandsMixin")
    defs = {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    problems = []
    for fn in defs.values():
        for n in ast.walk(fn):
            if isinstance(n, ast.Attribute) and _is_self_platform(n.value) \
                    and not hasattr(Platform, n.attr):
                problems.append((fn.name, "self.platform.%s is not a Platform attribute" % n.attr))
    for r in rows:
        if r["kind"] != "method" or r["method"] not in landed \
                or not r["destination"].startswith("Platform."):
            continue
        member = r["destination"].split(".", 1)[1]
        fn = defs.get(r["method"])
        calls = set() if fn is None else {
            n.func.attr for n in ast.walk(fn)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and _is_self_platform(n.func.value)}
        if member not in calls:
            problems.append((r["method"], "CSV row Platform.%s: no self.platform.%s(...) call"
                             % (member, member)))
    return sorted(set(problems))


def test_cm09_delegation_commands():
    """CM-09 (S10 F-18): each CSV `core/commands` method row whose sub-task is in LANDED
    (`3.2b1` at [3.2b1], both halves at [3.2b2]): the method is on CommandsMixin and the
    VarietyWindow body forwards to `self.engine.<m>` or `commands.<m>` / `CommandsMixin.<m>`.
    When process_command's row is in LANDED: `query`, `dispatch` on CommandsMixin,
    VarietyWindow.process_command forwards to `self.engine.dispatch` / `query`, and
    `process_command` is not an attribute of VarietyEngine. Call closure (S8 F-14): every
    `self.<name>(…)` in a CommandsMixin body names a VarietyEngine class attribute or a
    `self.<name> =` target of `VarietyEngine.__init__`. Platform clause (S12 F-20): each CSV
    `Platform.<member>` row of a landed method names a `self.platform.<member>(…)` call in
    its CommandsMixin body; every `self.platform.<name>` names a `Platform` attribute."""
    module = _commands()
    VE = _engine_cls()
    rows = [r for r in _csv_rows()
            if r["kind"] == "method" and r["destination"] == "core/commands"]
    landed = sorted({r["method"] for r in rows if r["subtask"] in LANDED})
    assert landed, "no core/commands rows in LANDED %s" % sorted(LANDED)
    tree = ast.parse(VW_PY.read_text(encoding="utf-8"), filename=str(VW_PY))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VarietyWindow")
    defs = {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    problems = []
    for m in landed:
        if m == "process_command":
            for name in ("query", "dispatch"):
                if name not in vars(module.CommandsMixin):
                    problems.append((name, "not defined on CommandsMixin"))
            if hasattr(VE, "process_command"):
                problems.append((m, "is an attribute of VarietyEngine (one surface: query/dispatch)"))
            if m not in defs:
                problems.append((m, "no VarietyWindow forwarder"))
            elif not _process_command_forwards(defs[m]):
                problems.append((m, "VarietyWindow body does not forward to engine.dispatch/query"))
            continue
        if m not in vars(module.CommandsMixin):
            problems.append((m, "not defined on CommandsMixin"))
        if m not in defs:
            problems.append((m, "no VarietyWindow forwarder"))
        elif not _forwards_to(defs[m], m):
            problems.append((m, "VarietyWindow body is not a forwarder"))
    problems += [(m, "calls self.%s, not a VarietyEngine member" % callee)
                 for m, callee in _call_closure_problems(module.__file__, "CommandsMixin")]
    problems += _platform_clause_problems(module, set(landed), _csv_rows())
    assert problems == [], problems


# ---------------------------------------------------------------- E-15


@pytest.mark.parametrize("case", ["manual", "auto", "refresh"])
def test_e15_set_path_platform(case, tmp_path, monkeypatch, scheduler, ui):
    """E-15 (moved from TP-3.1, S1; W2-SE N-4): do_set_wp → Platform.set_wallpaper once with
    (path, mode, auto, original, script = options.set_wallpaper_script); [manual]
    auto_changed False → "manual"; [auto] automatic + RefreshLevel.ALL → "auto"; [refresh]
    automatic, another level → "refresh". do_set_wp runs on a worker thread."""
    _commands()
    a, _b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=None,
                            auto_changed=(case != "manual"))
    sets = _record_set_wallpaper(monkeypatch)
    RefreshLevel = _engine_cls().RefreshLevel
    level = RefreshLevel.FILTERS_AND_TEXTS if case == "refresh" else RefreshLevel.ALL
    try:
        _on_thread(lambda: engine.do_set_wp(a, level))
    finally:
        engine.stop()
    assert sets == [((a, "os"), {"auto": case, "original": a,
                                 "script": engine.options.set_wallpaper_script})], sets
    assert _thread_violations() == []

# ---------------------------------------------------------------- CA-01 (TP-5.2, [5.2a])

CA01_TEXT = "Variety will start automatically when you sign in."


@pytest.mark.parametrize("case", ["calls", "wording"])
def test_ca01_create_autostart_entry(case, tmp_path, monkeypatch, scheduler, ui):
    """CA-01 ([5.2a]; S1 ruling): FakePlatform with no autostart entry: [calls]
    `create_autostart_entry` → `set_autostart(True, <profile>)` once; [wording] the one
    notification message is "Variety will start automatically when you sign in." and holds
    no `~/.config` and no `.desktop`."""
    a, _b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a)
    notes = []
    monkeypatch.setattr(engine, "show_notification",
                        lambda title, message="", *args, **kwargs: notes.append((title, message)))
    try:
        engine.create_autostart_entry()
    finally:
        engine.stop()
    if case == "calls":
        assert _platform_names("set_autostart") == [("set_autostart", (True, get_profile_path()))]
    else:
        assert len(notes) == 1, notes
        message = notes[0][1]
        assert "~/.config" not in message and ".desktop" not in message, message
        assert message == CA01_TEXT, message


# ---------------------------------------------------------------- TB-03, SS-01 (TP-5.2, [5.2b])

def test_tb03_move_to_trash_off_owner(tmp_path, monkeypatch, scheduler, ui):
    """TB-03 ([5.2b]; W2-SE2 N-4): FakePlatform `trash` records the calling thread; after the
    owner queue drains, `trash` ran once on a thread other than the owner; queue and thumbs
    updates still go through the owner (CM-05 assertions hold)."""
    a, b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a, used=[a, b], position=0)
    platform = get_platform()
    real = platform.trash
    idents = []

    def trash(path):
        idents.append(threading.get_ident())
        return real(path)

    monkeypatch.setattr(platform, "trash", trash)
    owner = scheduler.owner_thread()
    try:
        engine.move_to_trash(a)
        assert _drain(scheduler, lambda: idents), platform.calls
    finally:
        engine.stop()
    assert _platform_names("trash") == [("trash", (a,))]
    assert len(idents) == 1 and idents[0] != owner, (idents, owner)
    assert _thread_violations() == []


class _Proc:
    def __init__(self, log, argv):
        self.log, self.argv, self.running = log, list(argv), True

    def poll(self):
        return None if self.running else 0

    def terminate(self):
        self.log.append(("terminate", self.argv))
        self.running = False


class _SlideRuns:
    """`subprocess` stand-in for the commands module: Popen returns a `_Proc`; every call is
    recorded, nothing starts."""

    def __init__(self):
        self.log = []

    def _rec(self, name):
        def call(*args, **kwargs):
            argv = list(args[0]) if args else []
            self.log.append((name, argv))
            return _Proc(self.log, argv) if name == "Popen" else 0
        return call

    def __getattr__(self, name):
        if name in ("run", "call", "check_call", "check_output", "Popen"):
            return self._rec(name)
        import subprocess

        return getattr(subprocess, name)


@pytest.mark.parametrize("case", ["no_killall", "terminate"])
def test_ss01_slideshow_handle(case, tmp_path, monkeypatch, scheduler, ui):
    """SS-01 ([5.2b]; SS-1 (b), SWE S12; DL-5): FakePlatform with `variety-slideshow` and
    `slideshow=True`, mode fullscreen, custom folder = the test images: [no_killall] one start
    → one Popen, no argv containing `killall`; [terminate] a second start while the first
    handle's `poll()` is None → `terminate()` on the first, then one new Popen."""
    a, _b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a)
    platform = get_platform()
    platform.set_tool("variety-slideshow", str(tmp_path / "variety-slideshow.exe"))
    platform.set_capabilities(slideshow=True)
    o = engine.options
    o.slideshow_mode = "fullscreen"
    o.slideshow_sources_enabled = o.slideshow_favorites_enabled = False
    o.slideshow_downloads_enabled = False
    o.slideshow_custom_enabled, o.slideshow_custom_folder = True, os.path.dirname(a)
    o.slideshow_monitor = "all"
    runs = _SlideRuns()
    monkeypatch.setattr(_commands(), "subprocess", runs)

    def popens():
        return [e for e in runs.log if e[0] == "Popen"]

    try:
        engine.on_start_slideshow()
        assert _wait_for(lambda: len(popens()) == 1), runs.log
        if case == "terminate":
            engine.on_start_slideshow()
            assert _wait_for(lambda: len(popens()) == 2), runs.log
    finally:
        engine.stop()
    assert not any("killall" in " ".join(e[1]) for e in runs.log), runs.log
    if case == "no_killall":
        assert len(popens()) == 1, runs.log
    else:
        kinds = [e[0] for e in runs.log]
        assert kinds == ["Popen", "terminate", "Popen"], runs.log
