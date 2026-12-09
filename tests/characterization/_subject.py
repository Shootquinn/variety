"""Characterization adapter (Design Notes, Characterization adapter; TP-1.3, TP-1.4;
Phase 1 plan header and rebinding table, tests/plans/phase1_test_plan.md).

Characterization tests never construct a subject or name a patch target
directly; they call the functions in this module. Through Phase 0 the adapter
binds to upstream (`variety.Util`, `VarietyWindow.__new__`, ...); in 2.2b,
2.4, 3.1 and 3.2 it rebinds to the new seams. Test bodies and expected values
do not change from tag `characterization-baseline` through the Step 3 gate;
this file is the one place that may change.

Layout (2.2a, by seam). The Phase 1 rebinding table names the sub-task that
rebinds each function and supersedes the "Rebinds in" notes in the
docstrings below.

- common: paths, the patch registry, tmp and home, options, profile state,
  option registries, the global `random`, recorders.
- Scheduler: `Timers`, `_Proxy`, `_SyncScheduler`, `sync_timers` (rebound
  2.2b: the current Scheduler in `variety.core.scheduler`).
- Platform: display size, pictures folder, image size, metadata, rating,
  fonts, pixbuf formats (display, pictures, pixbuf formats rebind 2.4b).
- engine: `_Subject`, `make_engine_subject`, `ui`, `record_engine`,
  `seed_engine_random`, `patch_time`, `REFRESH_LEVEL`, the quotes engine
  (rebound [3.1a1]: `_Subject(VarietyEngine)`; methods not moved yet are
  grafted from VarietyWindow by name, `_GRAFTED`, through [3.2b1]; from
  [3.2b2] no VarietyWindow import, `_GRAFTED` empty, B-04).
- commands/imaging: `dispatch` (2.2b, 3.2), subprocess, executable, magick,
  colors, display modes (rebind 3.2; [3.2a]: magick and font files on
  FakePlatform, the imaging half of `subprocess` in `variety.core.imaging`;
  [3.2b1]: the hook half of `subprocess` and the executable bit as instance
  stand-ins `run_hook` / `resolve_hook` on the FakePlatform, and a no-backend
  apply/read standing in for upstream `gsettings = None`; [3.2b2]: `dispatch`
  → `engine.dispatch`/`query`, `ui` maps `thumbs_toggle`/`show_preferences`).

Imports sit at the top of the file. One definition per name, no duplicate
function bodies, no section markers and no section-suffixed names: AD-01..AD-04
in tests/harness/test_adapter_layout.py (`scripts/checks/adapter_layout.py`).
The adapter core's tests are A-01 and A-02 in tests/harness/test_adapter_core.py.
Both files sit outside CHAR's frozen tree: they test the adapter, which is
meant to change.

REBIND rule (Phase 1 plan header). Every edit to this file is a REBIND: the
edit; the retargeted mutation hunks named for it in tests/mutations/phase1/
applied, their named characterization tests failing, then reversed; CHAR 266
passed with the CHAR diff clean outside this file; a Process Learning row.
CHAR green alone does not pass a REBIND: an adapter that no longer reaches
the moved code also stays green.

Layering rule (S9b F-4): a helper that replaces a module object in an
engine module wraps the object currently there (real or an earlier
`_Proxy`), never `._real`, so an earlier override in the same test stays in
force. `seed_engine_random` replaces the module `random` with a
`random.Random(n)` by design; it carries no override to keep. While methods
were split between VarietyWindow and `variety.core.engine` ([3.1a1] to
[3.2b1]), `sync_timers`, `seed_engine_random`, `patch_time` and `patch_colors`
patched both modules; from [3.2b2] `_engine_modules()` is `variety.core.engine` alone;
from [3.2a] `seed_engine_random`, `patch_time` and `patch_subprocess` also
patch `variety.core.imaging` (`_imaging_module`), which reads `random`, `time`
and `subprocess` and has no `threading` or `DominantColors`.

Patching rule: every patch goes through `_patch` / `_setenv` / `_delenv`
(a module-level pytest.MonkeyPatch). tests/characterization/conftest.py calls
`begin_test(tmp_path)` before and `undo_patches()` after every test, so no
patch, home or tmp binding outlives its test.

Mutation diffs (known-bad) live in tests/mutations/phase0/ and
tests/mutations/phase1/, outside tests/characterization/, which CHAR freezes
(SE F-3).

Tmp rule (TP header, rule 4): the adapter creates files and folders only under
the test's `tmp_path`. A test that has not called `set_home` gets
`<tmp_path>/home` (forward slashes) at its first `make_options` or
`make_engine_subject`.
"""

import contextlib
import copy
import os
import random
import subprocess
import sys
import threading
import time
from collections import namedtuple
from pathlib import Path

import pytest

from tests._harness import violations
from tests._harness.threadcheck import ThreadCheckingUIPort
from variety.Options import Options
from variety.profile import get_profile_path
from variety.Util import Util
from variety.VarietyOptionParser import parse_options

import variety.profile as _profile_module
from variety.core import commands as _commands_module
from variety.core import engine as _engine_module
from variety.core import fontspec
from variety.core import imaging as _imaging_module
from variety.core import scheduler as _scheduler_module
from variety.core.engine import VarietyEngine
from variety.platform import DisplayGeometry, HookResult, get_platform
from variety.platform.base import HOOK_TIMEOUT
from jumble.Jumble import Jumble
from variety.plugins.IQuoteSource import IQuoteSource
from variety.QuotesEngine import QuotesEngine
from variety.DominantColors import DominantColors as _RealDominantColors
from variety.plugins.IDisplayModesPlugin import DisplayMode
from variety.plugins.IDisplayModesPlugin import DisplayModeData

CLONE = Path(__file__).resolve().parents[2]
TESTS = CLONE / "tests"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
BUILTIN_PLUGINS = CLONE / "variety" / "plugins" / "builtin"

_mp = pytest.MonkeyPatch()
_state = {"tmp": None, "home": None, "pictures": False}
_util_module = sys.modules[Util.__module__]
_PROFILE_VAR = "__profile_path"  # module global in variety/profile.py (no name mangling)


# ==========================================================================
# common: patch registry, tmp, home, options, profile, recorders
# ==========================================================================


# ------------------------------------------------------ patch registry, tmp

def _patch(target, name, value):
    """setattr(target, name, value) until the end of the current test."""
    _mp.setattr(target, name, value)


def _setenv(name, value):
    _mp.setenv(name, value)


def _delenv(name):
    _mp.delenv(name, raising=False)


def begin_test(tmp_path):
    """Bind the current test's tmp_path. Called by the characterization conftest."""
    _state["tmp"] = Path(tmp_path)
    _state["home"] = None
    _state["pictures"] = False


def undo_patches():
    """Undo every _patch/_setenv/_delenv and drop the tmp/home binding."""
    _mp.undo()
    _state["tmp"] = None
    _state["home"] = None
    _state["pictures"] = False


def _tmp_root():
    if _state["tmp"] is None:
        raise RuntimeError("_subject: no tmp_path bound; begin_test(tmp_path) was not called")
    return _state["tmp"]


def _in_tmp(path):
    root = os.path.normcase(os.path.realpath(_tmp_root()))
    p = os.path.normcase(os.path.realpath(path))
    return p == root or p.startswith(root.rstrip(os.sep) + os.sep)


def _makedirs_in_tmp(path):
    """makedirs only under tmp_path; a path a test pointed elsewhere is left alone."""
    if path and _in_tmp(path):
        os.makedirs(path, exist_ok=True)


def _path_key(p):
    return os.path.normcase(os.path.normpath(os.fspath(p)))


def _engine_modules():
    """Modules whose `threading`, `random`, `time` and `DominantColors` the subject's
    methods read: `variety.core.engine`. REBIND [3.2b2]: VarietyWindow left with the
    last graft (no VarietyWindow import, B-04)."""
    return (_engine_module,)


# ------------------------------- home, options, profile, registries, random

def set_home(path):
    """`~` → `path` for this test (USERPROFILE, which ntpath.expanduser reads; and HOME).

    The string is used as given: forward or back slashes matter upstream
    (Util.collapseuser, TP-1.3 U-07, O-12). Returns it.
    """
    home = os.fspath(path)
    _setenv("USERPROFILE", home)
    _setenv("HOME", home)
    _state["home"] = home
    return home


def _ensure_home():
    if _state["home"] is None:
        home = _tmp_root() / "home"
        home.mkdir(exist_ok=True)
        set_home(home.as_posix())
    return _state["home"]


def make_options(conf_text=None, *, read=True):
    """`Options()` with its configfile `<profile path>/variety.conf` under tmp_path.

    conf_text: written to the configfile (UTF-8, newlines as given) before the
    read; None leaves the file absent. read=False returns the object before
    `Options.read()`. Raises RuntimeError if the profile path is outside
    tmp_path (a test that moved it must keep it under tmp_path).
    """
    _ensure_home()
    if not _state["pictures"]:
        patch_pictures_folder()
    opts = Options()
    cfg = opts.configfile
    if not _in_tmp(cfg):
        raise RuntimeError("make_options: configfile %r is outside tmp_path" % cfg)
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    if conf_text is not None:
        with open(cfg, "w", encoding="utf8", newline="") as f:
            f.write(conf_text)
    if read:
        opts.read()
    return opts


@contextlib.contextmanager
def profile_state():
    """Save `variety.profile.__profile_path`; restore it on exit (and at test end). Rebinds in 5.4."""
    saved = getattr(_profile_module, _PROFILE_VAR)
    _patch(_profile_module, _PROFILE_VAR, saved)
    try:
        yield
    finally:
        setattr(_profile_module, _PROFILE_VAR, saved)


def isolate_option_registries():
    """Options' class-level plugin registries (set by VarietyWindow.start) → empty for this test.

    Options.read() appends a source per SIMPLE_DOWNLOADERS entry (:354); a
    test that reads options must not depend on what another test registered.
    """
    for name, value in (("SIMPLE_DOWNLOADERS", []), ("IMAGE_SOURCES", []),
                        ("CONFIGURABLE_IMAGE_SOURCES", []), ("CONFIGURABLE_IMAGE_SOURCES_MAP", {})):
        _patch(Options, name, value)


def seed_random(n):
    """random.seed(n): fixes every `random.choice`/`shuffle` upstream makes in this test."""
    random.seed(n)


# ---------------------------------------------------------------- recorders

Call = namedtuple("Call", "name args kwargs")


class Recorder:
    """Ordered call log; every target hooked into one Recorder shares `calls`."""

    def __init__(self):
        self.calls = []

    def hook(self, obj, name, result=None):
        """Replace obj.<name> (via _patch) with a recorder returning `result`.

        A BaseException instance as `result` is raised on each call.
        """

        def _recorded(*args, **kwargs):
            self.calls.append(Call(name, args, kwargs))
            if isinstance(result, BaseException):
                raise result
            return result

        _patch(obj, name, _recorded)
        return _recorded

    def names(self):
        return [c.name for c in self.calls]

    def of(self, name):
        return [c for c in self.calls if c.name == name]


# ==========================================================================
# Scheduler seam (rebound 2.2b)
# ==========================================================================


Scheduled = namedtuple("Scheduled", "kind delay func args")


class Timers:
    """Log of `threading.Timer(...).start()` in the engine module and of the current Scheduler's calls."""

    def __init__(self, run):
        self.run = run
        self.scheduled = []

    def _fire(self, kind, delay, func, args, kwargs):
        self.scheduled.append(Scheduled(kind, delay, func, tuple(args)))
        if self.run:
            func(*args, **kwargs)

    def delays(self, kind=None):
        return [e.delay for e in self.scheduled if kind is None or e.kind == kind]


class _Proxy:
    """Module stand-in: given names overridden, everything else from `real`."""

    def __init__(self, real, **overrides):
        self.__dict__.update(overrides)
        self._real = real

    def __getattr__(self, name):
        return getattr(self._real, name)


class _SyncScheduler:
    """Scheduler that records each call in a Timers log and, with run=True, runs it at once."""

    def __init__(self, log):
        self._log = log
        self._owner = threading.get_ident()
        self._seq = 0

    def _handle(self, delay, fn, args):
        self._seq += 1
        h = _scheduler_module.Handle(delay, self._seq, fn, tuple(args))
        return h

    def call_later(self, delay_ms, fn, *args):
        h = self._handle(delay_ms, fn, args)
        self._log._fire("timeout_add", delay_ms, fn, args, {})
        return h

    def call_soon(self, fn, *args):
        h = self._handle(0, fn, args)
        self._log._fire("call_soon", 0, fn, args, {})
        return h

    def cancel(self, handle):
        return False

    def owner_thread(self):
        return self._owner


def sync_timers(*, run=True):
    """Timers in the VarietyWindow module and the current Scheduler are recorded and,
    with run=True, run at once.

    `threading.Timer(d, f, args, kwargs).start()` records ("Timer", d, f, args)
    and calls f in the caller's thread (seconds, as passed); `cancel()` before
    start() still records and runs (upstream never cancels these timers).
    The current Scheduler (`variety.core.scheduler._current`, 2.2b) is a
    `_SyncScheduler`: `call_later(ms, f, *a)` records ("timeout_add", ms, f, a)
    (upstream `GObject.timeout_add`); `call_soon(f, *a)` records
    ("call_soon", 0, f, a) (upstream `Util.add_mainloop_task`, `@on_gtk`);
    each calls f(*a) once. An exception from f propagates to the caller.
    Every other `threading` name is the real one. Patched in VarietyWindow
    and `variety.core.engine` ([3.1a1]); `variety.core.engine` alone from
    [3.2b2]. Returns the Timers log.
    """
    log = Timers(run)

    class _Timer:
        def __init__(self, interval, function, args=None, kwargs=None):
            self.interval = interval
            self.function = function
            self.args = tuple(args or ())
            self.kwargs = dict(kwargs or {})
            self.daemon = False

        def start(self):
            log._fire("Timer", self.interval, self.function, self.args, self.kwargs)

        def cancel(self):
            pass

    for module in _engine_modules():
        _patch(module, "threading", _Proxy(module.threading, Timer=_Timer))
    _patch(_scheduler_module, "_current", _SyncScheduler(log))
    return log


# ==========================================================================
# Platform seam: display, pictures, image size, metadata, rating, fonts, formats
# ==========================================================================


def patch_display_size(w, h, total=None):
    """Primary display (w, h); multimonitor total `total` (default (w, h)).

    REBIND 2.4b: sets the session FakePlatform geometry (physical pixels,
    scale 1.0, so `hidpi_scaled` True and False both give (w, h)); the
    `Util` delegates run. The per-test platform reset (tests/conftest.py)
    restores the default geometry.
    """
    total = (w, h) if total is None else tuple(total)
    get_platform().set_geometry(DisplayGeometry(primary=(w, h), virtual=total, scale=1.0))


def patch_pictures_folder(path=None):
    """`Util.get_xdg_pictures_folder()` → `path`; None → `expanduser("~/Pictures")` at call time.

    None reproduces upstream's own fallback (Util.py:849-853 at the tag).
    Options.set_defaults (:735) calls it on every read, so make_options
    applies the None form unless the test already called this.
    REBIND 2.4b (DELTAS U-2): sets FakePlatform `known_folders()["pictures"]`
    (a callable for None, resolved at each call); the `Util` delegate runs.
    The per-test platform reset restores the default folder.
    """
    if path is not None:
        get_platform().set_folder("pictures", os.fspath(path))
    else:
        get_platform().set_folder("pictures", lambda: os.path.expanduser("~/Pictures"))
    _state["pictures"] = True


def patch_image_size(fn_or_map):
    """`Util.get_size(path)`. Accepts a (w, h) tuple (every path), a callable, or a
    {path: (w, h) | BaseException} map (keys normpath+normcase). An unmapped path
    logs a `subject` violation, so upstream's bare `except:` cannot hide a test
    that forgot a path. Returns the list of paths passed to get_size, in call
    order. Rebinds in 2.4 (Pillow-backed get_size)."""
    reads = []
    if callable(fn_or_map):
        fn = fn_or_map
    elif isinstance(fn_or_map, tuple):
        size = fn_or_map

        def fn(image):
            return size
    else:
        table = {_path_key(k): v for k, v in fn_or_map.items()}

        def fn(image):
            key = _path_key(image)
            if key not in table:
                violations.raise_violation(
                    "subject", violations.SubjectFieldMissing,
                    "patch_image_size: no size for %r" % (image,))
            v = table[key]
            if isinstance(v, BaseException) or (isinstance(v, type) and issubclass(v, BaseException)):
                raise v
            return v

    def get_size(image):
        reads.append(image)
        return fn(image)

    _patch(Util, "get_size", staticmethod(get_size))
    return reads


def patch_metadata(mapping):
    """`Util.read_metadata(path)` → a deep copy of mapping[path].

    Keys match after normpath + normcase. An unmapped path → None (upstream's
    result when neither the file nor a `.metadata.json` sidecar yields
    metadata). A BaseException instance or class as the value is raised.
    Returns the list of paths read, in call order.
    """
    table = {_path_key(k): v for k, v in mapping.items()}
    reads = []

    def read_metadata(filename):
        reads.append(filename)
        v = table.get(_path_key(filename))
        if isinstance(v, BaseException) or (isinstance(v, type) and issubclass(v, BaseException)):
            raise v
        return copy.deepcopy(v)

    _patch(Util, "read_metadata", staticmethod(read_metadata))
    return reads


def patch_rating(mapping):
    """`Util.get_rating(path)` → mapping[path] (normpath+normcase keys; unmapped → None).

    A BaseException instance or class as the value is raised. Returns the
    list of paths read. Rebinds in 2.4 (metadata backend).
    """
    table = {_path_key(k): v for k, v in mapping.items()}
    reads = []

    def get_rating(filename):
        reads.append(filename)
        v = table.get(_path_key(filename))
        if isinstance(v, BaseException) or (isinstance(v, type) and issubclass(v, BaseException)):
            raise v
        return v

    _patch(Util, "get_rating", staticmethod(get_rating))
    return reads


def patch_fonts(mapping):
    """Font resolution without Pango or fc-match.

    mapping: gtk font name → (fcmatch_name, size, font_file).
    `Util.gtk_to_fcmatch_font(gtk)` → (fcmatch_name, size); an unmapped name
    raises KeyError. File half (REBIND [3.2a]; was `VarietyWindow.resolve_font_path`
    keyed by fcmatch_name): FakePlatform `find_font_file(family, weight, style)` →
    font_file, keyed by `fontspec.parse(gtk)`, the key `ImagingMixin.resolve_font_path`
    looks up (TP-3.2 named edits); an unmapped font returns None. Gtk half: 6.2.
    """
    by_gtk = dict(mapping)

    def gtk_to_fcmatch_font(gtk_font_name):
        name, size, _file = by_gtk[gtk_font_name]
        return name, size

    _patch(Util, "gtk_to_fcmatch_font", staticmethod(gtk_to_fcmatch_font))
    platform = get_platform()
    for gtk_font_name, (_name, _size, font_file) in by_gtk.items():
        spec = fontspec.parse(gtk_font_name)
        platform.set_font(spec.family, spec.weight, spec.style, font_file)


def patch_pixbuf_formats(formats):
    """`variety.Util._IMAGE_FORMATS` → set(formats). REBIND 2.4b (was `_PIXBUF_SUPPORTED_FORMATS`)."""
    _patch(_util_module, "_IMAGE_FORMATS", set(formats))


# ==========================================================================
# engine (rebinds 3.1)
# ==========================================================================


# ------------------------------------------------------------------ subject

# Expected misses: upstream reads these with hasattr/getattr-default on purpose.
SUBJECT_MISS_ALLOWED = frozenset({"display_modes_cache"})  # :1427


class _Subject(VarietyEngine):
    """VarietyEngine (REBIND [3.1a1]; was VarietyWindow built with __new__).

    Strict (TP-1.4; SE F-2): reading a field that is not set logs a `subject`
    violation and raises `SubjectFieldMissing` (a HarnessViolation, so
    neither upstream's `except Exception` nor `hasattr` stops it; a bare
    `except:` does, and the harness phase wrappers then fail the test from
    the log). Kind `subject` is the only missing-field signal. Names in
    SUBJECT_MISS_ALLOWED and dunders raise plain AttributeError.

    Graft rule (TP-3.1 REBIND, S1; [3.1a1] to [3.2b1]): VarietyWindow methods
    CHAR reached on the subject before their half moved them were grafted by
    name (`_GRAFTED`). REBIND [3.2b2]: the 4 core/commands names moved to
    `CommandsMixin`; the 4 qt/ UI handlers leave through the `ui` mapping of
    `UIPort.thumbs_toggle` / `show_preferences` (GR-2). No graft remains.
    """

    def __getattr__(self, name):
        if name.startswith("__") or name in SUBJECT_MISS_ALLOWED:
            raise AttributeError(name)
        violations.raise_violation(
            "subject", violations.SubjectFieldMissing, "_Subject.%s read before it was set" % name)


# Grafted VarietyWindow names. MEASURED 47 at [3.1a1] (S5_grafted_reach.txt), 40 at
# [3.1a2], 23 at [3.1b], 11 at [3.2a], 8 at [3.2b1]; empty at [3.2b2] (B-04).
_GRAFTED = ()


class _CurrentScheduler:
    """The subject's Scheduler: each call goes to `variety.core.scheduler.current()` at call
    time, so `sync_timers` and `dispatch` installed after construction still see it (E-17)."""

    def call_soon(self, fn, *args):
        return _scheduler_module.current().call_soon(fn, *args)

    def call_later(self, delay_ms, fn, *args):
        return _scheduler_module.current().call_later(delay_ms, fn, *args)

    def cancel(self, handle):
        return _scheduler_module.current().cancel(handle)

    def owner_thread(self):
        return _scheduler_module.current().owner_thread()


def _source_paths(options, source_type):
    return [os.path.expanduser(s[2]) for s in options.sources if s[0] and s[1] == source_type]


def make_engine_subject(**fields):
    """A `_Subject` with the fields start()/reload_config would set (TP-1.4).

    Defaults (DERIVED from VarietyWindow.start, prepare_config_folder,
    reload_config, load_banned, load_history, load_last_change_time,
    start_threads, create_downloaders_cache): options from `make_options()`;
    folders under tmp_path; empty queues; Events and Locks created, no thread
    started. Differences from start(): gsettings None (Gio absent on Windows);
    downloaders [], albums [], min_width/min_height 0; no scripts copied, no
    jumble, thumbs_manager, clipboard (strict misses until a test sets them).
    `fields` override defaults; individual_images, folders, filters and
    real_download_folder derive from the final `options` unless given.
    REBIND [3.1a1]: built by `VarietyEngine.__init__` with a Scheduler that
    forwards to `current()`, a recording ThreadCheckingUIPort on it and
    `get_platform()` (E-17); no quote renderer (CHAR never draws a quote).
    REBIND [3.2b1] (SWE S10 WP mapping): "no backend", standing in for
    upstream `gsettings = None`: the FakePlatform's `_apply_wallpaper` and
    `_apply_lock_screen` do nothing and `_read_wallpaper` returns None for
    this test (instance stand-ins through `_patch`).
    """
    options = fields["options"] if "options" in fields else make_options()
    platform = get_platform()
    _patch(platform, "_apply_wallpaper", lambda path, mode: None)
    _patch(platform, "_apply_lock_screen", lambda path, mode: None)
    _patch(platform, "_read_wallpaper", lambda: None)
    scheduler = _CurrentScheduler()
    s = _Subject(options, scheduler, ThreadCheckingUIPort(scheduler), get_platform())
    _ensure_home()
    config_folder = get_profile_path()
    change_event, prepare_event, dl_event = threading.Event(), threading.Event(), threading.Event()

    folders = _source_paths(options, Options.SourceType.FOLDER)
    enabled_types = [src[1] for src in options.sources if src[0]]
    if Options.SourceType.FAVORITES in enabled_types:
        folders.append(options.favorites_folder)
    if Options.SourceType.FETCHED in enabled_types:
        folders.append(options.fetched_folder)

    d = dict(
        running=True,
        about=None,
        preferences_dialog=None,
        ind=None,
        gsettings=None,
        config_folder=config_folder,
        plugins_folder=os.path.join(config_folder, "plugins"),
        scripts_folder=os.path.join(config_folder, "scripts"),
        wallpaper_folder=os.path.join(config_folder, "wallpaper"),
        dialogs=[],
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
        individual_images=_source_paths(options, Options.SourceType.IMAGE),
        folders=folders,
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
        setattr(s, name, value)
    for folder in (s.config_folder, s.plugins_folder, s.scripts_folder, s.wallpaper_folder,
                   s.real_download_folder, s.options.favorites_folder, s.options.fetched_folder):
        _makedirs_in_tmp(folder)
    return s


# --------------------------------------- ui, engine recorders, random, time

UI_TARGETS = (
    "update_indicator",
    "show_notification",
    "refresh_thumbs_history",
    "refresh_thumbs_downloads",
    "set_wp_throttled",
    "on_quit",
    "reload_config",
    "process_urls",
)

# REBIND [3.2b2] (S4b GR-2): UIPort calls recorded under the qt/ handler names CHAR asserts.
_THUMBS_TOGGLE = {
    "history": "show_hide_history",
    "downloads": "show_hide_downloads",
    "selector": "show_hide_wallpaper_selector",
}


class _MappedUIPort(ThreadCheckingUIPort):
    """Recording ThreadCheckingUIPort that also logs `thumbs_toggle(kind)` as
    Call(_THUMBS_TOGGLE[kind], (), {}) and `show_preferences()` as
    Call("on_mnu_preferences_activate", (), {}) into `recorder`, in call order."""

    def __init__(self, scheduler, recorder):
        super().__init__(scheduler)
        self._recorder = recorder

    def thumbs_toggle(self, kind):
        ThreadCheckingUIPort.thumbs_toggle(self, kind)
        self._recorder.calls.append(Call(_THUMBS_TOGGLE[kind], (), {}))

    def show_preferences(self):
        ThreadCheckingUIPort.show_preferences(self)
        self._recorder.calls.append(Call("on_mnu_preferences_activate", (), {}))


def ui(subject, recorder=None):
    """Record the UI_TARGETS on `subject` (each returns None). Returns the Recorder.

    Pass `recorder` to log into an existing Recorder (one ordered log).
    REBIND [3.1a1]: the subject's `ui_port` becomes a fresh recording
    ThreadCheckingUIPort on its Scheduler (UIPort calls the engine makes
    off the owner thread fail the test); the UI_TARGETS hooks stay.
    REBIND [3.2b2] (GR-2): the four qt/ handlers (`show_hide_history`,
    `show_hide_downloads`, `show_hide_wallpaper_selector`,
    `on_mnu_preferences_activate`) left UI_TARGETS; `ui_port.thumbs_toggle(kind)`
    and `ui_port.show_preferences()` are logged under those names into the
    same Recorder (`_MappedUIPort`).
    """
    rec = recorder if recorder is not None else Recorder()
    _patch(subject, "ui_port", _MappedUIPort(subject.scheduler, rec))
    for name in UI_TARGETS:
        rec.hook(subject, name)
    return rec


def record_engine(subject, *names, recorder=None):
    """Record engine methods on `subject` that are not UI targets (each returns None).

    For delegation checks (`next_wallpaper` → `change_wallpaper`,
    `toggle_no_effects` → `refresh_wallpaper`). Returns the Recorder.
    """
    rec = recorder if recorder is not None else Recorder()
    for name in names:
        rec.hook(subject, name)
    return rec


def seed_engine_random(n):
    """The engine's `random` → `random.Random(n)` for this test.

    Fixes `random.random()/choice()/shuffle()` draws (change_wallpaper :1717,
    select_random_images :1612) without touching the global generator. One
    generator serves `variety.core.engine` ([3.1a1]; VarietyWindow too until
    [3.2b2]) and `variety.core.imaging` ([3.2a]: the filter choice), so the draw
    sequence is the upstream one. Returns the generator.
    """
    rng = random.Random(n)
    for module in _engine_modules() + (_imaging_module,):
        _patch(module, "random", rng)
    return rng


def patch_time(t):
    """`time.time()` in the engine modules → t; `time.localtime()` → localtime(t).

    Every other `time` name goes to each module's current `time` (real or an
    earlier proxy): earlier overrides stay in force (S9b F-4). REBIND [3.1a1]:
    VarietyWindow and `variety.core.engine`; REBIND [3.2a]: also
    `variety.core.imaging` (the clock's `strftime(..., localtime())`); REBIND
    [3.2b2]: VarietyWindow half dropped.
    """
    for module in _engine_modules() + (_imaging_module,):
        current = module.time

        def _localtime(secs=None, current=current):
            return current.localtime(t if secs is None else secs)

        _patch(module, "time", _Proxy(current, time=lambda: t, localtime=_localtime))


# RefreshLevel (ALL, FILTERS_AND_TEXTS, TEXTS, CLOCK_ONLY). REBIND [3.1a1]: variety.core.engine.
REFRESH_LEVEL = _engine_module.RefreshLevel


# ------------------------------------------------------------ quotes engine

class FakeQuoteSource(IQuoteSource):
    """IQuoteSource with canned answers; every call is logged in `calls`.

    `quotes`: list of quote strings (or dicts) returned by get_random;
    `keyword`/`author`: callables (search) -> list, used by get_for_*;
    `raises`: BaseException instance raised by get_random/get_for_*.
    """

    def __init__(self, name, quotes=(), *, needs_internet=False, supports_search=False,
                 keyword=None, author=None, raises=None):
        super().__init__()
        self.name = name
        self._quotes = [q if isinstance(q, dict) else {"quote": q, "author": None,
                                                         "sourceName": name, "link": None}
                        for q in quotes]
        self._needs_internet = needs_internet
        self._supports_search = supports_search
        self._keyword = keyword
        self._author = author
        self._raises = raises
        self.calls = []

    @classmethod
    def get_info(cls):
        return {"name": "FakeQuoteSource", "description": "1.3 fake", "version": "0", "author": "-"}

    def needs_internet(self):
        return self._needs_internet

    def supports_search(self):
        return self._supports_search

    def _answer(self, call, fn, arg):
        self.calls.append((self.name, call, arg))
        if self._raises is not None:
            raise self._raises
        return list(self._quotes) if fn is None else fn(arg)

    def get_random(self):
        return self._answer("get_random", None, None)

    def get_for_keyword(self, keyword):
        return self._answer("get_for_keyword", self._keyword or (lambda k: []), keyword)

    def get_for_author(self, author):
        return self._answer("get_for_author", self._author or (lambda a: []), author)


class _QuotesParent(VarietyEngine):
    """The VarietyEngine QuotesEngine reads (REBIND [3.1a1]: was a plain object): options,
    jumble, config_folder, quote, scheduler; show_notification and refresh_texts are
    recorded."""

    def __init__(self, options, config_folder):
        scheduler = _CurrentScheduler()
        super().__init__(options, scheduler, ThreadCheckingUIPort(scheduler), get_platform())
        self.config_folder = config_folder
        self.recorder = Recorder()
        self.show_notification = self.refresh_texts = None  # replaced by the recorder below
        self.recorder.hook(self, "show_notification")
        self.recorder.hook(self, "refresh_texts")


def make_quotes_engine(options, sources):
    """QuotesEngine over a fake parent whose jumble holds `sources` (FakeQuoteSource).

    Mirrors QuotesEngine.start() (:56-78) without its two threads: update_plugins(),
    then prepared [], position 0, locks/events, cache {}, started/running True.
    Notifications: `engine.parent.recorder.of("show_notification")`. Rebinds in 3.1.
    """
    _ensure_home()
    config_folder = os.path.join(os.fspath(_tmp_root()), "quotes_config") + os.sep
    os.makedirs(config_folder, exist_ok=True)
    parent = _QuotesParent(options, config_folder)
    jumble = Jumble([])
    jumble.parent = parent
    jumble.plugins = []
    plugin_folder = os.path.join(os.fspath(_tmp_root()), "quote_plugins")
    for src in sources:
        src.jumble = jumble
        src.path = os.path.join(plugin_folder, src.name + ".py")
        src.folder = plugin_folder
        jumble.plugins.append({"plugin": src, "class": type(src),
                               "info": {"name": src.name, "description": "1.3 fake",
                                        "version": "0", "author": "-"}})
    parent.jumble = jumble

    engine = QuotesEngine(parent)
    engine.update_plugins()
    engine.prepared = []
    engine.position = 0
    engine.prepared_lock = threading.Lock()
    engine.prepare_event = threading.Event()
    engine.change_event = threading.Event()
    engine.cache = {}
    engine.started = True
    engine.running = True
    engine.last_change_time = time.time()
    engine.last_error_notification_time = 0
    return engine


# ==========================================================================
# commands and imaging (rebind 3.2)
# ==========================================================================


# ----------------------------------------------------------------- commands

DISPATCH_TARGETS = (
    "move_to_trash",
    "copy_to_favorites",
    "move_to_favorites",
    "set_wallpaper",
    "next_wallpaper",
    "prev_wallpaper",
    "on_pause_resume",
    "toggle_no_effects",
    "next_quote",
    "prev_quote",
    "on_quotes_pause_resume",
    "quote_save_to_favorites",
)


def dispatch(argv, initial_run=False, subject=None):
    """`process_command(argv, initial_run)` with every target recorded; timers synchronous.

    Records UI_TARGETS, DISPATCH_TARGETS, `Options.set_options` (as
    "Options.set_options") and every Scheduler `call_later` (upstream
    `GObject.timeout_add`; as Call("timeout_add", (ms,), {}), logged before
    its callback runs) into one ordered log. subject: a make_engine_subject() result; None builds one.
    Returns (return_value, calls). Rebinds in 3.2 (commands).
    REBIND [3.2b2] (TP-3.2 REBIND; S6r split): `engine.dispatch(argv, initial_run)`,
    then the return value `engine.query(argv)` (upstream computed the reply after
    scheduling; the sync scheduler has run the closure by then). CHAR ruling 2
    (SWE S12): `None` when the argv parses to `quit` (the engine's `query` returns
    `""`). S13 C-45: also `None` when the argv does not parse (upstream's swallowed
    parser ValueError, C-07; `query` returns `""` there) and when a callback the
    sync scheduler ran inside `dispatch` raised (upstream's one `try` returned None;
    `step1_3.diff` parity, 49).
    """
    s = subject if subject is not None else make_engine_subject()
    rec = ui(s)
    for name in DISPATCH_TARGETS:
        rec.hook(s, name)

    def set_options(opts):
        rec.calls.append(Call("Options.set_options", (opts,), {}))

    _patch(Options, "set_options", staticmethod(set_options))
    sync_timers()
    sched = _scheduler_module.current()
    inner = sched.call_later

    raised = []
    inner_soon = sched.call_soon

    def call_later(ms, function, *data):
        rec.calls.append(Call("timeout_add", (ms,), {}))
        try:
            return inner(ms, function, *data)
        except Exception:
            raised.append(function)
            raise

    def call_soon(function, *data):
        try:
            return inner_soon(function, *data)
        except Exception:
            raised.append(function)
            raise

    _patch(sched, "call_later", call_later)
    _patch(sched, "call_soon", call_soon)
    argv = list(argv)
    s.dispatch(argv, initial_run)
    try:
        parsed = parse_options([str(a) for a in argv], report_errors=False)[0]
    except Exception:
        parsed = None  # upstream swallowed the parser's ValueError and returned None (C-07)
    # Upstream ran the closure inside process_command's one `try` (timers synchronous): a
    # raise there returned None. The sync scheduler re-raises into dispatch, which logs it.
    rv = None if parsed is None or parsed.quit or raised else s.query(argv)
    return rv, rec.calls


# -------------------------------- tools: subprocess, executable bit, magick

def patch_subprocess(rc=0, output=b"", raises=None):
    """`subprocess` in the VarietyWindow module → an argv recorder. Nothing is spawned.

    `run(argv, ...)` → CompletedProcess(argv, rc, stdout=output);
    `check_call` → 0, or CalledProcessError when rc != 0;
    `check_output` → output, or CalledProcessError when rc != 0.
    `raises` (an exception instance) is raised by each of the three instead.
    `Popen` and `call` are recorded and spawn nothing (guard; no 1.4b path
    reaches them). Exception classes, PIPE etc. are the real ones.
    Returns the Recorder; Call.name is the subprocess function name.
    Layers on the module's current `subprocess` (S9b F-4).
    REBIND [3.2a] (imaging half): the same recorder also replaces `subprocess`
    in `variety.core.imaging` (the four magick runs), layered on that module's
    own object. REBIND [3.2b1] (hook half; SWE S10 WP mapping): the FakePlatform's
    `run_hook(path, args, *, timeout)` → an instance stand-in recording into the
    same Recorder: `args == []` (get hook) as Call("check_output", (path,), {}),
    else Call("check_call", ([path, *args],), {"timeout": timeout}); it returns
    HookResult(None, "", True) for `raises` TimeoutExpired, HookResult(returncode,
    "", False) for CalledProcessError, else HookResult(rc, output.decode(), False).
    The hook argv is built by `Platform.set_wallpaper` / `set_lock_screen`.
    [3.2b1] (C-37): the VarietyWindow half left with the move (VarietyWindow no
    longer imports `subprocess`); `variety.core.commands` (slideshow `call` and
    `Popen`) gets the same recorder as a guard.
    """
    rec = Recorder()

    def _log(name, args, kwargs):
        rec.calls.append(Call(name, args, kwargs))
        if raises is not None and name in ("run", "check_call", "check_output"):
            raise raises

    def run(*args, **kwargs):
        _log("run", args, kwargs)
        return subprocess.CompletedProcess(args[0] if args else kwargs.get("args"), rc, stdout=output)

    def check_call(*args, **kwargs):
        _log("check_call", args, kwargs)
        if rc != 0:
            raise subprocess.CalledProcessError(rc, args[0] if args else kwargs.get("args"))
        return 0

    def check_output(*args, **kwargs):
        _log("check_output", args, kwargs)
        if rc != 0:
            raise subprocess.CalledProcessError(rc, args[0] if args else kwargs.get("args"), output)
        return output

    def call(*args, **kwargs):
        _log("call", args, kwargs)
        return rc

    class Popen:
        def __init__(self, *args, **kwargs):
            _log("Popen", args, kwargs)
            self.returncode = rc

        def wait(self, timeout=None):
            return rc

        def communicate(self, *a, **k):
            return output, b""

    for module in (_imaging_module, _commands_module):
        _patch(module, "subprocess", _Proxy(module.subprocess, run=run, check_call=check_call,
                                            check_output=check_output, call=call, Popen=Popen))

    def run_hook(path, args, *, timeout=HOOK_TIMEOUT):
        args = list(args)
        if args:
            rec.calls.append(Call("check_call", ([path, *args],), {"timeout": timeout}))
        else:
            rec.calls.append(Call("check_output", (path,), {}))
        if isinstance(raises, subprocess.TimeoutExpired):
            return HookResult(None, "", True)
        if isinstance(raises, subprocess.CalledProcessError):
            return HookResult(raises.returncode, "", False)
        return HookResult(rc, output.decode(), False)

    _patch(get_platform(), "run_hook", run_hook)
    return rec


def patch_executable(paths):
    """The hook scripts in `paths` are the ones that resolve (upstream: executable).

    On Windows X_OK is true for any existing file, so the scripts' executable
    bit is the adapter's to state. REBIND [3.2b1] (SWE S10 WP mapping; was
    `os.access(p, os.X_OK)` in the VarietyWindow module): the FakePlatform's
    `resolve_hook(name, *, script=None)` → an instance stand-in returning
    `script` when `_path_key(script)` is in `paths`, else None. A later call
    replaces the stand-in for the rest of the test.
    """
    allowed = {_path_key(p) for p in paths}

    def resolve_hook(name, *, script=None):
        return script if script is not None and _path_key(script) in allowed else None

    _patch(get_platform(), "resolve_hook", resolve_hook)


def patch_magick(path_or_none):
    """FakePlatform `tool_path("magick")` → path_or_none (`set_tool`).

    REBIND [3.2a]: was `shutil.which("magick")` in the VarietyWindow module and a
    fresh `functools.cache` of the static `get_magick_cmd`; `ImagingMixin.get_magick_cmd`
    reads `self.platform.tool_path("magick")` with no cache and falls back to
    "convert" on None (I-04). FakePlatform is reset per test (PS-09), so no value
    outlives the test.
    """
    get_platform().set_tool("magick", os.fspath(path_or_none) if path_or_none is not None else None)


# ------------------------------------------- imaging: colors, display modes

def patch_colors(mapping):
    """`DominantColors(img, ...)` in the VarietyWindow module → mapped colors.

    `get_dominant_colors()` returns mapping[img], the upstream tuple
    `(total, [(count, (r, g, b)), ...], lightness, width, height)`. The
    static helpers (`contains_color`, `diff`, ...) stay upstream's.
    An unmapped image logs a `subject` violation and raises
    SubjectFieldMissing at construction (S9a F-2). Returns the list of
    images constructed. Rebinds in 3.2. Patched in VarietyWindow and
    `variety.core.engine` (`image_ok`, [3.1a1]); `variety.core.engine` alone
    from [3.2b2].
    """
    table = {_path_key(k): v for k, v in mapping.items()}
    built = []

    class _MappedDominantColors(_RealDominantColors):
        def __init__(self, image_name, only_size_needed=True):
            built.append(image_name)
            if _path_key(image_name) not in table:
                violations.raise_violation(
                    "subject", violations.SubjectFieldMissing,
                    "patch_colors: unmapped image %r" % image_name)
            self.imageName = image_name

        def get_dominant_colors(self):
            return copy.deepcopy(table[_path_key(self.imageName)])

    for module in _engine_modules():
        _patch(module, "DominantColors", _MappedDominantColors)
    return built


def display_modes():
    """The display modes of the builtin display-mode plugins, in upstream order.

    Jumble loads `variety/plugins/builtin/display_modes`; the list comes from
    `get_display_modes` on a strict subject holding only that jumble (REBIND
    [3.2a]: `ImagingMixin.get_display_modes`, reached through `_Subject(VarietyEngine)`).
    """
    jumble = Jumble([str(BUILTIN_PLUGINS / "display_modes")])
    jumble.load()
    s = _Subject.__new__(_Subject)
    s.jumble = jumble
    return s.get_display_modes()


def set_display_modes(subject, modes):
    """Give `subject` the display modes `get_display_modes()` returns, without Jumble.

    modes: list of (id, data) where data is a dict with keys
    `set_wallpaper_param`, `imagemagick_cmd`, `fixed_image_path`, or an
    Exception instance raised by the mode's fn. Upstream's own cache field
    (`display_modes_cache`, :1427) is set. Returns the list of paths each fn
    was called with. Fake modes; 1.3's `display_modes()` returns the real
    builtin ones (S9b merge ruling: not a duplicate, owner 1.4b).
    """
    calls = []

    def make_fn(data):
        def fn(path):
            calls.append(path)
            if isinstance(data, BaseException):
                raise data
            return DisplayModeData(**data)
        return fn

    subject.display_modes_cache = [
        DisplayMode(mode_id, mode_id, "", make_fn(data)) for mode_id, data in modes]
    return calls
