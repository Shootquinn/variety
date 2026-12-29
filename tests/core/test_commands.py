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

"""CM-01..CM-04, CM-06, CM-07, CM-10, CM-11: the engine's command surface.

Binding: `variety/core/commands.py` defines `CommandsMixin`;
`class VarietyEngine(ImagingMixin, CommandsMixin)`. `query(argv) -> str` (any
thread, read-only: `--get`, `--meta`) and `dispatch(argv, initial_run)` (mutations
through the Scheduler with upstream's 1 ms / 3 s / 5 s delays) are `CommandsMixin`
methods outside `EngineFacade`. `--history`, `--downloads`, `--selector` reach the
UI through `UIPort.thumbs_toggle(kind)`, `--preferences` through
`UIPort.show_preferences()` (CM-11).

Each case except CM-06 and CM-10 calls `_require_on_class("query", "dispatch")`
after `_commands()`, so a tree without them fails with the missing members named.
FakePlatform from `get_platform()` (reset per test, PS-09).
Shared helpers in `tests/core/_engine_support.py`; fixtures in
`tests/core/conftest.py`. The platform routing cases are in
`tests/core/test_platform_routing.py`.
"""

import inspect
import json
import os
import threading

import pytest

from tests.core._engine_support import (
    ARGV_DELAY_MS, _commands, _drain, _engine, _engine_cls, _images, _make_engine,
    _on_thread, _platform_names, _record_set_wallpaper, _require_on_class, _spy,
    _thread_violations,
)
from variety.Options import Options
from variety.platform import get_platform
from variety.profile import get_profile_path
from variety.Util import Util
from variety_lib import varietyconfig


def _surface():
    """The commands module first, then `query` and `dispatch` on the class."""
    _commands()
    _require_on_class("query", "dispatch")


# ---------------------------------------------------------------- CM-01


@pytest.mark.parametrize("case", ["get", "meta", "next"])
def test_cm01_query(case, tmp_path, monkeypatch, scheduler, ui):
    """CM-01: query(["--get"]) → current path; query(["--meta"]) → JSON of the (patched)
    metadata of the current image; query(["--next"]) → "", state unchanged, queue empty."""
    _surface()
    a, b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a, used=[a, b], position=0)
    if case == "get":
        assert engine.query(["--get"]) == a
    elif case == "meta":
        meta = {"sourceName": "cm01", "headline": "H"}
        monkeypatch.setattr(Util, "read_metadata", staticmethod(lambda f: dict(meta, file=f)))
        assert engine.query(["--meta"]) == json.dumps(dict(meta, file=a))
    else:
        assert engine.query(["--next"]) == ""
        assert (engine.current, engine.used, engine.position) == (a, [a, b], 0)
        assert scheduler.pending() == []


# ---------------------------------------------------------------- CM-02, CM-03


def test_cm02_query_off_thread(tmp_path, monkeypatch, scheduler, ui):
    """CM-02: query from a foreign threading.Thread → result; 0 thread violations; 0 UIPort calls."""
    _surface()
    a, b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a, used=[a, b], position=0)
    assert _on_thread(lambda: engine.query(["--get"])) == a
    assert _thread_violations() == []
    assert ui.calls == []


def test_cm03_dispatch_off_thread(tmp_path, monkeypatch, scheduler, ui):
    """CM-03: dispatch(["--next", "--set-option", "icon", "Dark", c], False) from a
    foreign thread returns with none of Options.set_options, reload_config, process_urls,
    next_wallpaper run; after `advance` the log is process_urls([c]),
    set_options([("icon", "Dark")]), reload_config, next_wallpaper, each on the owner, in
    that order (upstream process_command order)."""
    _surface()
    a, b, c = _images(tmp_path, 3)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a, used=[a, b], position=0)
    log = []
    for name in ("process_urls", "reload_config", "next_wallpaper"):
        _spy(engine, name, log)

    def set_options(opts):
        log.append(("set_options", threading.get_ident(), (opts,), {}))

    monkeypatch.setattr(Options, "set_options", staticmethod(set_options))
    _on_thread(lambda: engine.dispatch(["--next", "--set-option", "icon", "Dark", c], False))
    assert log == [], log
    scheduler.advance(ARGV_DELAY_MS)
    assert [(n, args) for n, _tid, args, _k in log] == [
        ("process_urls", ([c],)), ("set_options", ([("icon", "Dark")],)),
        ("reload_config", ()), ("next_wallpaper", ())], log
    owner = scheduler.owner_thread()
    assert [n for n, tid, _a, _k in log if tid != owner] == [], log
    assert _thread_violations() == []


# ---------------------------------------------------------------- CM-04


def _cm04_fields(case, a, b):
    if case == "set":
        return dict(current=a, used=[a], position=0), ["--set", b]
    if case == "next":
        return dict(current=a, used=[b, a], position=1), ["--next"]
    if case == "previous":
        return dict(current=a, used=[a, b], position=0), ["--previous"]
    if case == "fast_forward":
        return dict(current=a, used=[a], position=0, prepared=[b]), ["--fast-forward"]
    return dict(current=a, used=[a, b], position=0), ["--trash"]


@pytest.mark.parametrize("case", ["set", "next", "previous", "fast_forward", "trash"])
def test_cm04_cli_platform_bound(case, tmp_path, monkeypatch, scheduler, ui):
    """CM-04: `--set f`, `--next`, `--previous`, `--fast-forward` → exactly one
    Platform.set_wallpaper; `--trash` → exactly one Platform.trash of the current image
    (after the owner queue drains)."""
    _surface()
    a, b = _images(tmp_path)
    fields, argv = _cm04_fields(case, a, b)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, **fields)
    sets = _record_set_wallpaper(monkeypatch)
    try:
        engine.dispatch(argv, False)
        if case == "trash":
            assert _drain(scheduler, lambda: _platform_names("trash")), get_platform().calls
            assert _platform_names("trash") == [("trash", (a,))]
        else:
            assert _drain(scheduler, lambda: sets), "no Platform.set_wallpaper"
            assert len(sets) == 1, sets
            assert sets[0][0][0] == b, sets
    finally:
        engine.stop()
    assert _thread_violations() == []


# ---------------------------------------------------------------- CM-06


def test_cm06_signatures():
    """CM-06: VarietyEngine.query(argv) -> str and VarietyEngine.dispatch(argv, initial_run),
    both defined on CommandsMixin."""
    module = _commands()
    VE = _engine_cls()
    P = inspect.Parameter.POSITIONAL_OR_KEYWORD
    problems = []
    for name in ("query", "dispatch"):
        if name not in vars(module.CommandsMixin):
            problems.append((name, "not defined on CommandsMixin"))
    if not problems:
        q = inspect.signature(VE.query)
        d = inspect.signature(VE.dispatch)
        if [(p.name, p.kind) for p in q.parameters.values() if p.name != "self"] != [("argv", P)]:
            problems.append(("query", str(q)))
        if q.return_annotation not in (str, "str"):
            problems.append(("query return", q.return_annotation))
        if [(p.name, p.kind) for p in d.parameters.values() if p.name != "self"] != [
                ("argv", P), ("initial_run", P)]:
            problems.append(("dispatch", str(d)))
    assert problems == [], problems


# ---------------------------------------------------------------- CM-07


def test_cm07_pipe_thread_sequence(tmp_path, monkeypatch, scheduler, ui):
    """CM-07 (5.1 pipe thread): on a foreign thread query(argv), dispatch(argv, False), reply
    = query's result → reply == current; the mutation runs later, on the owner."""
    _surface()
    a, b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a, used=[a, b], position=0)
    log = []
    _spy(engine, "next_wallpaper", log)
    argv = ["--get", "--next"]

    def pipe():
        reply = engine.query(argv)
        engine.dispatch(argv, False)
        return reply

    assert _on_thread(pipe) == a
    assert log == []
    scheduler.advance(ARGV_DELAY_MS)
    assert [(n, tid) for n, tid, _a, _k in log] == [("next_wallpaper", scheduler.owner_thread())]
    assert _thread_violations() == []


# ---------------------------------------------------------------- CM-10


CM10_CONF = (
    "internet_enabled = False\n"
    "change_enabled = False\n"
    "change_on_start = False\n"
    "download_enabled = False\n"
    "quotes_enabled = False\n"
    "clock_enabled = False\n"
)


def test_cm10_start_applies_set_option_before_load(tmp_path, monkeypatch, scheduler, ui):
    """CM-10: engine.start(["--set-option", "change_interval", "777"]) on a fresh
    tmp profile with the first-run files present (HL-01 setup) → engine.options.change_interval
    == 777 after start; threads stopped with stop()."""
    _commands()
    _require_on_class("start", "stop", "dispatch")
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui, conf=CM10_CONF)
    profile = get_profile_path()
    with open(os.path.join(profile, ".firstrun"), "w", encoding="utf8") as f:
        f.write("")
    with open(os.path.join(profile, ".version"), "w", encoding="utf8") as f:
        f.write(varietyconfig.get_version())
    try:
        engine.start(["--set-option", "change_interval", "777"])
        assert engine.options.change_interval == 777, engine.options.change_interval
    finally:
        engine.stop()


# ---------------------------------------------------------------- CM-11


def test_cm11_ui_toggles(tmp_path, monkeypatch, scheduler, ui):
    """CM-11: dispatch(["--history", "--downloads", "--selector",
    "--preferences"], False) on the owner, `advance` → ui.calls names and args ==
    thumbs_toggle("history"), thumbs_toggle("downloads"), thumbs_toggle("selector"),
    show_preferences(), in upstream process_command order; 0 thread violations."""
    _surface()
    a, b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=a, used=[a, b], position=0)
    try:
        engine.dispatch(["--history", "--downloads", "--selector", "--preferences"], False)
        scheduler.advance(ARGV_DELAY_MS)
        assert [(n, args) for n, args, _k in ui.calls] == [
            ("thumbs_toggle", ("history",)), ("thumbs_toggle", ("downloads",)),
            ("thumbs_toggle", ("selector",)), ("show_preferences", ())], ui.calls
    finally:
        engine.stop()
    assert _thread_violations() == []
