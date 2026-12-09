"""Shared helpers for the engine tests (TP-3.1; S4 F-1, F-3).

`tests/core/test_engine_state.py` ([3.1a1]), `tests/core/test_engine_threads.py`
([3.1a2]) and `tests/core/test_engine_downloads.py` (3.1b) import from here; the
`owner` fixture (started `ThreadScheduler`) is in `tests/core/conftest.py` (S6 F-13). Engine tests build the engine with the fields
`start()` / `reload_config` would set (the field list of the adapter's
`make_engine_subject`, UI fields left out), FakePlatform from `get_platform()`
and a tmp profile.

Unmoved callees (S4 F-1): the CSV halves are not call-closed. `_make_engine`
sets a no-op returning None on the instance for every CSV method row with
destination `core/engine`, `core/imaging` or `core/commands` whose name
`VarietyEngine` lacks; the set empties as halves land.

Imports of `variety.core.engine` happen inside each helper, so the missing
module fails each case on its own.
"""

import ast
import csv
import importlib
import inspect
import os
import threading
import time
from pathlib import Path

import variety.profile as _profile_module
from tests._harness import violations
from variety.Options import Options
from variety.platform import get_platform
from variety.Util import Util

CLONE = Path(__file__).resolve().parents[2]
CORE = CLONE / "variety" / "core"
ENGINE_PY = CORE / "engine.py"
VW_PY = CLONE / "variety" / "VarietyWindow.py"
CSV_PATH = CLONE / "tests" / "core" / "method_allocation.csv"
TEST_JPG = CLONE / "tests" / "test.jpg"

# Landed facade set (TP-3.1): the CSV `facade` rows whose sub-task has landed.
# Widened in the commit of each later half (3.1a2, 3.1b, 3.2a, 3.2b); all 50 at [3.2b].
LANDED = {"3.1a1", "3.1a2", "3.1b"}

WAIT_S = 10.0
JOIN_S = 5.0

# Destinations whose methods live on the engine once their half lands (F-1).
ENGINE_DESTINATIONS = ("core/engine", "core/imaging", "core/commands")


def _engine_module():
    return importlib.import_module("variety.core.engine")


def _engine_cls():
    return _engine_module().VarietyEngine


def _require_on_class(*names):
    """S4b F-6: checked on the class; the F-1 no-ops sit on the instance."""
    VE = _engine_cls()
    for name in names:
        assert hasattr(VE, name), "%s not on VarietyEngine" % name


def _forwards(fn_node, name):
    """True if the body (docstring dropped) is one `[return] self.engine.<name>(...)`."""
    body = list(fn_node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)             and isinstance(body[0].value.value, str):
        body = body[1:]
    if len(body) != 1 or not isinstance(body[0], (ast.Expr, ast.Return)):
        return False
    call = body[0].value
    return (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and call.func.attr == name and isinstance(call.func.value, ast.Attribute)
            and call.func.value.attr == "engine" and isinstance(call.func.value.value, ast.Name)
            and call.func.value.value.id == "self")


def _thread_violations():
    return [e for e in violations.entries() if e[0] == "thread"]


def _wait_for(pred, timeout=WAIT_S):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.02)
    return bool(pred())


def _options(tmp_path, monkeypatch, conf=""):
    """Options read from `<tmp>/profile/variety.conf` with `conf`; `~` = `<tmp>/home`;
    Options' plugin registries empty and `Util.internet_enabled` restored after the test."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("USERPROFILE", home.as_posix())
    monkeypatch.setenv("HOME", home.as_posix())
    profile = (tmp_path / "profile").as_posix() + "/"
    os.makedirs(profile, exist_ok=True)
    monkeypatch.setattr(_profile_module, "__profile_path", profile)
    for name, value in (("SIMPLE_DOWNLOADERS", []), ("IMAGE_SOURCES", []),
                        ("CONFIGURABLE_IMAGE_SOURCES", []), ("CONFIGURABLE_IMAGE_SOURCES_MAP", {})):
        monkeypatch.setattr(Options, name, value)
    monkeypatch.setattr(Util, "internet_enabled", Util.internet_enabled)  # reload_config sets it
    Path(profile, "variety.conf").write_text(conf, encoding="utf8")
    opts = Options()
    opts.read()
    return opts


def _populate(engine, options, **fields):
    """The fields start()/reload_config set (adapter `make_engine_subject` list, UI fields out)."""
    config_folder = _profile_module.get_profile_path()
    change_event, prepare_event, dl_event = threading.Event(), threading.Event(), threading.Event()
    d = dict(
        running=True,
        config_folder=config_folder,
        plugins_folder=os.path.join(config_folder, "plugins"),
        scripts_folder=os.path.join(config_folder, "scripts"),
        wallpaper_folder=os.path.join(config_folder, "wallpaper"),
        quotes_engine=None,
        quote=None,
        quote_favorites_contents="",
        clock_thread=None,
        prepared=[],
        prepared_cleared=False,
        prepared_lock=threading.Lock(),
        do_set_wp_lock=threading.Lock(),
        auto_changed=True,
        options=options,
        server_options={},
        post_filter_filename=None,
        image_count=-1,
        image_colors_cache={},
        downloaders_cache={t: {} for t in Options.get_downloader_source_types()},
        previous_options=None,
        individual_images=[],
        folders=[],
        downloaders=[],
        download_folder_size=None,
        albums=[],
        real_download_folder=options.download_folder,
        filters=[f[2] for f in options.filters if f[0]],
        min_width=0,
        min_height=0,
        no_effects_on=None,
        banned=set(),
        used=[],
        position=0,
        current=None,
        last_change_time=time.time(),
        change_event=change_event,
        prepare_event=prepare_event,
        dl_event=dl_event,
        events=[change_event, prepare_event, dl_event],
    )
    d.update(fields)
    for name, value in d.items():
        setattr(engine, name, value)
    for folder in (d["config_folder"], d["plugins_folder"], d["scripts_folder"],
                   d["wallpaper_folder"], d["real_download_folder"],
                   options.favorites_folder, options.fetched_folder):
        os.makedirs(folder, exist_ok=True)
    return engine


def unmoved_methods():
    """CSV method rows bound for the engine whose name VarietyEngine lacks (F-1)."""
    VE = _engine_cls()
    return sorted({r["method"] for r in _csv_rows()
                   if r["kind"] == "method" and r["destination"] in ENGINE_DESTINATIONS
                   and not hasattr(VE, r["method"])})


def _noop(*args, **kwargs):
    return None


def _make_engine(tmp_path, monkeypatch, scheduler, ui, *, cls=None, conf="", **fields):
    options = _options(tmp_path, monkeypatch, conf)
    engine = (cls or _engine_cls())(options, scheduler, ui, get_platform())
    for name in unmoved_methods():
        setattr(engine, name, _noop)
    return _populate(engine, options, **fields)


def _csv_rows():
    with open(CSV_PATH, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _landed_facade():
    """(attributes, methods) of EngineFacade whose CSV facade row sub-task is in LANDED."""
    facade = importlib.import_module("variety.core.facade").EngineFacade
    attrs = set(facade.__annotations__)
    names = sorted({r["destination"].split(".", 1)[1] for r in _csv_rows()
                    if r["kind"] == "facade" and r["destination"].startswith("EngineFacade.")
                    and r["subtask"] in LANDED})
    assert names, "no landed facade rows for %s" % sorted(LANDED)
    return [n for n in names if n in attrs], [n for n in names if n not in attrs]


def _params(fn):
    """(name, kind, default) per parameter, `self` dropped, annotations ignored."""
    return [(p.name, p.kind, p.default) for p in inspect.signature(fn).parameters.values()
            if p.name != "self"]


def _core_modules(exclude=()):
    return [p for p in sorted(CORE.rglob("*.py")) if p.name not in exclude]


def _rel(path):
    return path.relative_to(CLONE).as_posix()
