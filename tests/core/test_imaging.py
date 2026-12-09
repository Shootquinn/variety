"""IM-01..IM-04, QW-01..QW-03: imaging pipeline, half 3.2a (TP-3.2).

Binding (S6r, W2-SE1 F-1): `variety/core/imaging.py` defines `ImagingMixin`;
`class VarietyEngine(ImagingMixin, CommandsMixin)`. Every CSV `core/imaging`
method moves verbatim into the mixin. Magick from `Platform.tool_path("magick")`,
subprocess flags from `Platform.subprocess_kwargs()`, clock font files from
`Platform.find_font_file`; quotes drawn by the injected `quote_renderer` (P-1).

Subprocess calls go through the imaging module's `subprocess` name; the tests
replace it with a recorder (`_Runs`) that returns rc 0 and never starts a
process. FakePlatform from `get_platform()` (reset per test, PS-09).
Shared helpers in `tests/core/_engine_support.py`; fixtures in
`tests/core/conftest.py`.

Untracked until [3.2a]; [3.1b]-level gate runs pass `--ignore tests/core/test_imaging.py`.
"""

import ast
import importlib
import logging
import os
import re
import shutil
import subprocess

import pytest

from tests.core import test_import_guard as _guard
from tests.core._engine_support import (
    CORE, TEST_JPG, VW_PY, _call_closure_problems, _csv_rows, _engine_cls, _make_engine,
    _require_on_class,
)
from variety.platform import get_platform

MAGICK = r"X:\m\magick.exe"
FLAGS = {"creationflags": 0x1234}
FONT = r"X:\fonts\{family}-{weight}-{style}.ttf"


def _imaging():
    """The imaging module, with ImagingMixin a base of VarietyEngine (S6r binding)."""
    module = importlib.import_module("variety.core.imaging")
    assert hasattr(module, "ImagingMixin"), "variety.core.imaging has no ImagingMixin"
    assert module.ImagingMixin in _engine_cls().__mro__, "ImagingMixin is not a base of VarietyEngine"
    return module


class _Runs:
    """Stands in for the imaging module's `subprocess`: `run` records (argv, kwargs) and
    returns rc 0; every other name is the real module's."""

    def __init__(self):
        self.calls = []

    def run(self, cmd, *args, **kwargs):
        self.calls.append((cmd, dict(kwargs)))  # raw: a run(None) is recorded too
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def __getattr__(self, name):
        return getattr(subprocess, name)


def _image(tmp_path, name="a.jpg"):
    d = tmp_path / "images"
    d.mkdir(exist_ok=True)
    p = d / name
    shutil.copyfile(TEST_JPG, p)
    return str(p)


def _patch_runs(monkeypatch):
    """Import the imaging module (named red reason first) and record its subprocess runs."""
    module = _imaging()
    runs = _Runs()
    monkeypatch.setattr(module, "subprocess", runs)
    return runs


def _fonts(monkeypatch, mapped):
    """Fake find_font_file on the session FakePlatform: a path per (family, weight, style)
    when `mapped`, else None. Returns the list of lookups."""
    seen = []

    def find_font_file(family, weight, style):
        seen.append((family, weight, style))
        return FONT.format(family=family, weight=weight, style=style) if mapped else None

    monkeypatch.setattr(get_platform(), "find_font_file", find_font_file)
    return seen


def _engine(tmp_path, monkeypatch, scheduler, ui, **fields):
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui, **fields)
    get_platform().set_tool("magick", MAGICK)
    return engine


def test_im01_magick_from_tool_path(tmp_path, monkeypatch, scheduler, ui):
    """IM-01: Fake tool_path("magick") = X:\\m\\magick.exe → argv[0] of the filter command."""
    runs = _patch_runs(monkeypatch)
    engine = _engine(tmp_path, monkeypatch, scheduler, ui, filters=["-blur 0x2"])
    src = _image(tmp_path)
    RefreshLevel = importlib.import_module("variety.core.engine").RefreshLevel
    out = engine.apply_filters(src, RefreshLevel.ALL)
    assert len(runs.calls) == 1, runs.calls
    assert runs.calls[0][0][0] == MAGICK, runs.calls
    assert out != src and os.path.basename(out).startswith("wallpaper-filter-")


def _kind_filters(engine, src):
    engine.filters = ["-blur 0x2"]
    RefreshLevel = importlib.import_module("variety.core.engine").RefreshLevel
    engine.apply_filters(src, RefreshLevel.ALL)


def _kind_clock(engine, src):
    engine.options.clock_enabled = True
    engine.apply_clock(src)


def _kind_display_mode(engine, src):
    StaticDisplayMode = importlib.import_module("variety.plugins.IDisplayModesPlugin").StaticDisplayMode
    engine.display_modes_cache = [StaticDisplayMode("im02", "IM-02", "-", "zoom", "-resize %Wx%H^")]
    engine.options.wallpaper_display_mode = "im02"
    engine.apply_display_mode(src)


def _kind_auto_rotate(engine, src):
    engine.options.wallpaper_auto_rotate = True
    engine.apply_auto_rotate(src)


@pytest.mark.parametrize("kind", ["filters", "clock", "display_mode", "auto_rotate"])
def test_im02_subprocess_kwargs_on_each_magick_call(kind, tmp_path, monkeypatch, scheduler, ui):
    """IM-02: Fake subprocess_kwargs() = {"creationflags": 0x1234} reaches each magick call
    kind (filters, clock, display mode, auto-rotate): one run, magick argv[0], the flags in
    its keyword arguments."""
    runs = _patch_runs(monkeypatch)
    engine = _engine(tmp_path, monkeypatch, scheduler, ui)
    monkeypatch.setattr(get_platform(), "subprocess_kwargs", lambda: dict(FLAGS))
    _fonts(monkeypatch, mapped=True)
    src = _image(tmp_path)
    globals()["_kind_" + kind](engine, src)
    assert len(runs.calls) == 1, runs.calls
    argv, kwargs = runs.calls[0]
    assert argv[0] == MAGICK, argv
    assert kwargs.get("creationflags") == 0x1234, kwargs


@pytest.mark.parametrize("case", ["mapped", "unmapped"])
def test_im03_clock_fonts_from_find_font_file(case, tmp_path, monkeypatch, scheduler, ui):
    """IM-03: [mapped] find_font_file returns a path → the clock and date font files are in
    the clock command; [unmapped] find_font_file returns None → clock command None, no
    subprocess, apply_clock returns its input."""
    runs = _patch_runs(monkeypatch)
    engine = _engine(tmp_path, monkeypatch, scheduler, ui)
    engine.options.clock_enabled = True
    seen = _fonts(monkeypatch, mapped=(case == "mapped"))
    src = _image(tmp_path)
    target = os.path.join(engine.wallpaper_folder, "clock.jpg")
    cmd = engine.build_imagemagick_clock_cmd(src, target)
    assert seen, "find_font_file never consulted"
    if case == "mapped":
        assert cmd is not None and cmd[0] == MAGICK, cmd
        joined = " ".join(cmd)
        files = {FONT.format(family=f, weight=w, style=s) for f, w, s in seen}
        assert all(f in joined for f in files), (files, cmd)
    else:
        assert cmd is None, cmd
        assert engine.apply_clock(src) == src
        assert runs.calls == [], runs.calls


def _forwards_to(fn_node, name, owners=("imaging", "ImagingMixin")):
    """True if the body (docstring dropped) is one `[return] self.engine.<name>(...)` or
    `[return] <owner>.<name>(...)` with <owner> in `owners`."""
    body = list(fn_node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    if len(body) != 1 or not isinstance(body[0], (ast.Expr, ast.Return)):
        return False
    call = body[0].value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and call.func.attr == name):
        return False
    target = call.func.value
    if isinstance(target, ast.Name):
        return target.id in owners
    return (isinstance(target, ast.Attribute) and target.attr == "engine"
            and isinstance(target.value, ast.Name) and target.value.id == "self")


def test_im04_delegation_3_2a():
    """IM-04: each CSV `core/imaging` / `3.2a` row: the method is on ImagingMixin (so on
    VarietyEngine) and the VarietyWindow body forwards to `self.engine.<m>` or
    `imaging.<m>` / `ImagingMixin.<m>`; no VarietyWindow body keeps the moved logic.
    Call closure (S8 F-14): every `self.<name>(…)` in an ImagingMixin body names a
    VarietyEngine class attribute or a `self.<name> =` target of `VarietyEngine.__init__`."""
    module = _imaging()
    rows = sorted({r["method"] for r in _csv_rows()
                   if r["kind"] == "method" and r["destination"] == "core/imaging"
                   and r["subtask"] == "3.2a"})
    assert rows, "no core/imaging 3.2a rows"
    tree = ast.parse(VW_PY.read_text(encoding="utf-8"), filename=str(VW_PY))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VarietyWindow")
    defs = {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    problems = []
    for m in rows:
        if m not in vars(module.ImagingMixin):
            problems.append((m, "not defined on ImagingMixin"))
        if m not in defs:
            problems.append((m, "no VarietyWindow forwarder"))
        elif not _forwards_to(defs[m], m):
            problems.append((m, "VarietyWindow body is not a forwarder"))
    # S8 F-14: call closure over ImagingMixin (pylint skips no-member on *Mixin, MX-1).
    problems += [(m, "calls self.%s, not a VarietyEngine member" % callee)
                 for m, callee in _call_closure_problems(module.__file__, "ImagingMixin")]
    assert problems == [], problems


_QUOTE = {"quote": "Q-text", "author": "Q-author", "sourceName": "qw"}


def _quote_engine(tmp_path, monkeypatch, scheduler, ui, renderer):
    _imaging()
    _require_on_class("apply_quote")
    VE = _engine_cls()
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui,
                          cls=lambda o, s, u, p: VE(o, s, u, p, quote_renderer=renderer))
    engine.options.quotes_enabled = True
    engine.quote = dict(_QUOTE)
    return engine


def _quote_files(engine):
    return [n for n in os.listdir(engine.wallpaper_folder) if n.startswith("wallpaper-quote-")]


def test_qw01_no_renderer(tmp_path, monkeypatch, scheduler, ui, caplog):
    """QW-01: quote_renderer=None, quotes_enabled True, quote set: apply_quote(src) twice →
    src both times; 0 subprocess calls; no wallpaper-quote-* file; exactly 1 WARNING on the
    engine logger across both calls."""
    runs = _patch_runs(monkeypatch)
    engine = _quote_engine(tmp_path, monkeypatch, scheduler, ui, None)
    src = _image(tmp_path)
    caplog.set_level(logging.DEBUG, logger="variety")
    caplog.clear()
    assert engine.apply_quote(src) == src
    assert engine.apply_quote(src) == src
    assert runs.calls == []
    assert _quote_files(engine) == []
    warnings = [r for r in caplog.records if r.name == "variety" and r.levelno == logging.WARNING]
    assert len(warnings) == 1, [r.getMessage() for r in warnings]


def test_qw02_injected_renderer(tmp_path, monkeypatch, scheduler, ui, caplog):
    """QW-02: a recording renderer is called once with (quote, author, src,
    <wallpaper_folder>/wallpaper-quote-<hash>.jpg, options) and apply_quote returns that dst;
    a renderer that raises → src returned, 1 ERROR with traceback."""
    _patch_runs(monkeypatch)
    calls = []
    engine = _quote_engine(tmp_path, monkeypatch, scheduler, ui, lambda *a: calls.append(a))
    src = _image(tmp_path)
    out = engine.apply_quote(src)
    assert len(calls) == 1, calls
    quote, author, got_src, dst, options = calls[0]
    assert (quote, author, got_src, options) == (_QUOTE["quote"], _QUOTE["author"], src, engine.options)
    assert os.path.dirname(dst) == engine.wallpaper_folder, dst
    assert re.fullmatch(r"wallpaper-quote-.+\.jpg", os.path.basename(dst)), dst
    assert out == dst

    def boom(*a):
        raise RuntimeError("QW-02 renderer failure")

    engine.quote_renderer = boom
    caplog.set_level(logging.DEBUG, logger="variety")
    caplog.clear()
    assert engine.apply_quote(src) == src
    errors = [r for r in caplog.records if r.name == "variety" and r.levelno == logging.ERROR]
    assert len(errors) == 1, [r.getMessage() for r in errors]
    assert errors[0].exc_info and errors[0].exc_info[0] is RuntimeError


# S8 F-15: one function per matched form of TP-3.2 "Import guard"; the import sits on
# lines 2, 4, 6.
_QW_PLANT = (
    "def f1():\n    from variety.QuoteWriter import QuoteWriter\n"
    "def f2():\n    import variety.QuoteWriter\n"
    "def f3():\n    from variety import QuoteWriter\n"
)


def test_qw03_planted_quotewriter_import_reported():
    """QW-03 (known-bad): a planted variety/core module with three deferred imports of
    variety.QuoteWriter (`from variety.QuoteWriter import QuoteWriter`,
    `import variety.QuoteWriter`, `from variety import QuoteWriter`; S8 F-15) is reported
    by IG-01's checker (`BANNED_MODULES`, TP-3.2) at each of the three lines."""
    banned = getattr(_guard, "BANNED_MODULES", None)
    assert banned is not None, "test_import_guard.BANNED_MODULES missing"
    assert "variety.QuoteWriter" in banned, banned
    bad = CORE / "_bad_qw.py"
    assert not bad.exists(), "%s left over from an earlier run" % bad
    try:
        bad.write_text(_QW_PLANT, encoding="utf-8")
        _n, hits = _guard.scan(CORE)
    finally:
        bad.unlink(missing_ok=True)
    assert not bad.exists()
    lines = sorted({h[1] for h in hits if h[0] == "variety/core/_bad_qw.py"})
    assert lines == [2, 4, 6], hits
