"""Characterization adapter (Design Notes, Characterization adapter; TP-1.3, TP-1.4).

Characterization tests never construct a subject or name a patch target
directly; they call the functions in this module. In 1.3-1.4 the adapter
binds to upstream (`variety.Util`, `VarietyWindow.__new__`, ...); in 2.4, 3.1
and 3.2 it rebinds to the new seams. Test bodies and expected values do not
change from tag `characterization-baseline` through the Step 3 gate; this file
is the one place that may change, and each change is a Process Learning row.

Layout (three Engineers build 1.3, 1.4a and 1.4b in parallel worktrees
branched from `[1.2] chore: adapter core`):

- Shared header (this docstring through the `=== 1.3 ===` marker): paths, the
  patch registry and the adapter core, i.e. every function more than one
  sub-task calls: `set_home`, `patch_pictures_folder`, `make_options`,
  `_Subject`, `make_engine_subject`, `Recorder`, `ui`, `sync_timers`,
  `patch_metadata`.
  Changed only by an SWE-ruled commit. The core's test is A-01 in
  tests/harness/test_adapter_core.py (outside CHAR's frozen tree: it tests
  the adapter, which is meant to change).
- `# === 1.3 ===`, `# === 1.4a ===`, `# === 1.4b ===`: each section holds only
  functions used by its own sub-task. A sub-task adds code only between its
  own marker and the next one; it calls core names and does not redefine
  them. Imports a section needs go at the top of that section, not in the
  shared header, so no two sections touch the same hunk. Keep the blank lines
  above each marker.

Patching rule: every patch goes through `_patch` / `_setenv` / `_delenv`
(a module-level pytest.MonkeyPatch). tests/characterization/conftest.py calls
`begin_test(tmp_path)` before and `undo_patches()` after every test, so no
patch, home or tmp binding outlives its test.

Mutation diffs (known-bad) live in tests/mutations/phase0/, outside
tests/characterization/, which CHAR freezes (SE F-3).

Tmp rule (TP header, rule 4): the core creates files and folders only under
the test's `tmp_path`. A test that has not called `set_home` gets
`<tmp_path>/home` (forward slashes) at its first `make_options` or
`make_engine_subject`.
"""

import copy
import os
import random  # noqa: F401  (shared: sections may use without re-importing)
import sys
import threading
import time
from collections import namedtuple
from pathlib import Path

import pytest

from tests._harness import violations
from variety.Options import Options
from variety.profile import get_profile_path
from variety.Util import Util
from variety.VarietyWindow import VarietyWindow

CLONE = Path(__file__).resolve().parents[2]
TESTS = CLONE / "tests"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

_mp = pytest.MonkeyPatch()
_state = {"tmp": None, "home": None, "pictures": False}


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


# ------------------------------------------------------------- home, options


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


def patch_pictures_folder(path=None):
    """`Util.get_xdg_pictures_folder()` → `path`; None → `expanduser("~/Pictures")` at call time.

    None reproduces upstream's own fallback (Util.py:849-853) without the
    `GLib.get_user_special_dir` call, which the stub blocks and upstream's
    bare `except:` swallows (logged violation). Options.set_defaults (:735)
    calls it on every read, so make_options applies the None form unless
    the test already called this. Rebinds in 2.4 (platform pictures folder).
    """

    def get_xdg_pictures_folder():
        return os.fspath(path) if path is not None else os.path.expanduser("~/Pictures")

    _patch(Util, "get_xdg_pictures_folder", staticmethod(get_xdg_pictures_folder))
    _state["pictures"] = True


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


# ------------------------------------------------------------ engine subject

# Expected misses: upstream reads these with hasattr/getattr-default on purpose.
SUBJECT_MISS_ALLOWED = frozenset({"display_modes_cache"})  # :1427


class _Subject(VarietyWindow):
    """VarietyWindow built with __new__; Gtk.Window.__init__ never runs.

    Strict (TP-1.4; SE F-2): reading a field that is not set logs a `subject`
    violation and raises `SubjectFieldMissing` (a HarnessViolation, so
    neither upstream's `except Exception` nor `hasattr` stops it; a bare
    `except:` does, and the harness phase wrappers then fail the test from
    the log). This override sits ahead of the gi stub base's `__getattr__`
    in the MRO, so kind `subject` is the only missing-field signal, and it
    stays the same when 3.1 rebinds the subject to VarietyEngine. Names in
    SUBJECT_MISS_ALLOWED and dunders raise plain AttributeError. Class-level
    misses (`_Subject.<missing>`) still reach the stub metaclass (gi).
    """

    def __getattr__(self, name):
        if name.startswith("__") or name in SUBJECT_MISS_ALLOWED:
            raise AttributeError(name)
        violations.raise_violation(
            "subject", violations.SubjectFieldMissing, "_Subject.%s read before it was set" % name)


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
    """
    s = _Subject.__new__(_Subject)
    options = fields["options"] if "options" in fields else make_options()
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


# ----------------------------------------------------------- recorders, ui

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


UI_TARGETS = (
    "update_indicator",
    "show_notification",
    "refresh_thumbs_history",
    "refresh_thumbs_downloads",
    "set_wp_throttled",
    "show_hide_history",
    "show_hide_downloads",
    "show_hide_wallpaper_selector",
    "on_mnu_preferences_activate",
    "on_quit",
    "reload_config",
    "process_urls",
)


def ui(subject, recorder=None):
    """Record the UI_TARGETS on `subject` (each returns None). Returns the Recorder.

    Pass `recorder` to log into an existing Recorder (one ordered log).
    """
    rec = recorder if recorder is not None else Recorder()
    for name in UI_TARGETS:
        rec.hook(subject, name)
    return rec


# ------------------------------------------------------------------ timers

Scheduled = namedtuple("Scheduled", "kind delay func args")


class Timers:
    """Log of `threading.Timer(...).start()` and `GObject.timeout_add` in VarietyWindow."""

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


def sync_timers(*, run=True):
    """Timers in the VarietyWindow module are recorded and, with run=True, run at once.

    `threading.Timer(d, f, args, kwargs).start()` records ("Timer", d, f, args)
    and calls f in the caller's thread (seconds, as passed); `cancel()` before
    start() still records and runs (upstream never cancels these timers).
    `GObject.timeout_add(ms, f, *data)` records ("timeout_add", ms, f, data),
    calls f(*data) once and returns an id. An exception from f propagates to
    the caller. Every other `threading` name is the real one; every other
    `GObject` name is the stub (GiStubCalled). Returns the Timers log.
    """
    vw = sys.modules[VarietyWindow.__module__]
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

    def timeout_add(interval, function, *data):
        log._fire("timeout_add", interval, function, data, {})
        return len(log.scheduled)

    _patch(vw, "threading", _Proxy(vw.threading, Timer=_Timer))
    _patch(vw, "GObject", _Proxy(vw.GObject, timeout_add=timeout_add))
    return log


# ---------------------------------------------------------------- metadata


def _path_key(p):
    return os.path.normcase(os.path.normpath(os.fspath(p)))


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






# === 1.3 ===
# Owner: sub-task 1.3 (TP-1.3 "Adapter functions introduced in 1.3"):
# patch_display_size, patch_image_size, patch_pixbuf_formats, profile_state,
# make_quotes_engine, display_modes, seed_random. (set_home, make_options: core.)

import contextlib  # noqa: E402  (section-local imports, 1.3)

import variety.profile as _profile_module  # noqa: E402
from jumble.Jumble import Jumble  # noqa: E402
from variety.plugins.IQuoteSource import IQuoteSource  # noqa: E402
from variety.QuotesEngine import QuotesEngine  # noqa: E402

_util_module = sys.modules[Util.__module__]
_PROFILE_VAR = "__profile_path"  # module global in variety/profile.py (no name mangling)
BUILTIN_PLUGINS = CLONE / "variety" / "plugins" / "builtin"


def seed_random(n):
    """random.seed(n): fixes every `random.choice`/`shuffle` upstream makes in this test."""
    random.seed(n)


def patch_display_size(w, h, total=None):
    """Primary display (w, h); multimonitor total `total` (default (w, h)). Rebinds in 2.4."""
    total = (w, h) if total is None else tuple(total)

    def get_primary_display_size(hidpi_scaled=True):
        return w, h

    def get_multimonitor_display_size():
        return total

    _patch(Util, "get_primary_display_size", staticmethod(get_primary_display_size))
    _patch(Util, "get_multimonitor_display_size", staticmethod(get_multimonitor_display_size))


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


def patch_pixbuf_formats(formats):
    """`variety.Util._PIXBUF_SUPPORTED_FORMATS` → set(formats). Rebinds in 2.4."""
    _patch(_util_module, "_PIXBUF_SUPPORTED_FORMATS", set(formats))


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


def display_modes():
    """The display modes of the builtin display-mode plugins, in upstream order.

    Jumble loads `variety/plugins/builtin/display_modes`; the list comes from
    upstream `VarietyWindow.get_display_modes` on a strict subject holding only
    that jumble. Rebinds in 3.2.
    """
    jumble = Jumble([str(BUILTIN_PLUGINS / "display_modes")])
    jumble.load()
    s = _Subject.__new__(_Subject)
    s.jumble = jumble
    return s.get_display_modes()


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


class _QuotesParent:
    """The slice of VarietyWindow that QuotesEngine reads: options, jumble,
    config_folder, quote; show_notification and refresh_texts are recorded."""

    def __init__(self, options, config_folder):
        self.options = options
        self.config_folder = config_folder
        self.quote = None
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






# === 1.4a ===
# Owner: sub-task 1.4a (TP-1.4 "Adapter functions added in 1.4", 1.4a share):
# patch_rating, patch_colors, patch_time. (_Subject, make_engine_subject, ui,
# sync_timers, patch_metadata: core.)
# Section-local, not in the TP-1.4 table (reported to the SWE): record_engine,
# patch_get_size, seed_engine_random.

from variety.DominantColors import DominantColors as _RealDominantColors


def _vw_module():
    return sys.modules[VarietyWindow.__module__]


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


def patch_get_size(mapping):
    """`Util.get_size(path)` → mapping[path] as (width, height).

    An unmapped path logs a `subject` violation and raises
    SubjectFieldMissing (S9a F-2: image_ok's `except Exception` cannot
    swallow it). A BaseException instance or class as the value is raised;
    map a path to `Exception("Not an image or unsupported image format")`
    for upstream's no-format case (Util.py:632). Returns the list of paths
    read. Rebinds in 2.4 (imaging backend).
    """
    table = {_path_key(k): v for k, v in mapping.items()}
    reads = []

    def get_size(image):
        reads.append(image)
        key = _path_key(image)
        if key not in table:
            violations.raise_violation(
                "subject", violations.SubjectFieldMissing, "patch_get_size: unmapped path %r" % image)
        v = table[key]
        if isinstance(v, BaseException) or (isinstance(v, type) and issubclass(v, BaseException)):
            raise v
        return tuple(v)

    _patch(Util, "get_size", staticmethod(get_size))
    return reads


def patch_colors(mapping):
    """`DominantColors(img, ...)` in the VarietyWindow module → mapped colors.

    `get_dominant_colors()` returns mapping[img], the upstream tuple
    `(total, [(count, (r, g, b)), ...], lightness, width, height)`. The
    static helpers (`contains_color`, `diff`, ...) stay upstream's.
    An unmapped image logs a `subject` violation and raises
    SubjectFieldMissing at construction (S9a F-2). Returns the list of
    images constructed. Rebinds in 3.2.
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

    _patch(_vw_module(), "DominantColors", _MappedDominantColors)
    return built


def patch_time(t):
    """`time.time()` in the VarietyWindow module → t; `time.localtime()` → localtime(t).

    Every other `time` name is the real one.
    """
    real = _vw_module().time

    def _localtime(secs=None):
        return real.localtime(t if secs is None else secs)

    _patch(_vw_module(), "time", _Proxy(real, time=lambda: t, localtime=_localtime))


def seed_engine_random(n):
    """The VarietyWindow module's `random` → `random.Random(n)` for this test.

    Fixes `random.random()/choice()/shuffle()` draws in VarietyWindow
    (change_wallpaper :1717, select_random_images :1612) without touching the
    global generator. Returns the generator.
    """
    rng = random.Random(n)
    _patch(_vw_module(), "random", rng)
    return rng


def record_engine(subject, *names, recorder=None):
    """Record engine methods on `subject` that are not UI targets (each returns None).

    For delegation checks (`next_wallpaper` → `change_wallpaper`,
    `toggle_no_effects` → `refresh_wallpaper`). Returns the Recorder.
    """
    rec = recorder if recorder is not None else Recorder()
    for name in names:
        rec.hook(subject, name)
    return rec






# === 1.4b ===
# Owner: sub-task 1.4b (TP-1.4, 1.4b share):
# patch_subprocess, patch_executable, patch_magick, patch_fonts, dispatch.

import functools as _functools_14b
import subprocess as _subprocess_14b

from variety.plugins.IDisplayModesPlugin import DisplayMode as _DisplayMode_14b
from variety.plugins.IDisplayModesPlugin import DisplayModeData as _DisplayModeData_14b

# VarietyWindow.RefreshLevel (ALL, FILTERS_AND_TEXTS, TEXTS, CLOCK_ONLY). Rebinds in 3.1.
REFRESH_LEVEL = VarietyWindow.RefreshLevel


def _vw_module_14b():
    return sys.modules[VarietyWindow.__module__]


def patch_subprocess(rc=0, output=b"", raises=None):
    """`subprocess` in the VarietyWindow module → an argv recorder. Nothing is spawned.

    `run(argv, ...)` → CompletedProcess(argv, rc, stdout=output);
    `check_call` → 0, or CalledProcessError when rc != 0;
    `check_output` → output, or CalledProcessError when rc != 0.
    `raises` (an exception instance) is raised by each of the three instead.
    `Popen` and `call` are recorded and spawn nothing (guard; no 1.4b path
    reaches them). Exception classes, PIPE etc. are the real ones.
    Returns the Recorder; Call.name is the subprocess function name.
    Rebinds in 3.2 (FakePlatform / tool runner).
    """
    vw = _vw_module_14b()
    rec = Recorder()

    def _log(name, args, kwargs):
        rec.calls.append(Call(name, args, kwargs))
        if raises is not None and name in ("run", "check_call", "check_output"):
            raise raises

    def run(*args, **kwargs):
        _log("run", args, kwargs)
        return _subprocess_14b.CompletedProcess(args[0] if args else kwargs.get("args"), rc, stdout=output)

    def check_call(*args, **kwargs):
        _log("check_call", args, kwargs)
        if rc != 0:
            raise _subprocess_14b.CalledProcessError(rc, args[0] if args else kwargs.get("args"))
        return 0

    def check_output(*args, **kwargs):
        _log("check_output", args, kwargs)
        if rc != 0:
            raise _subprocess_14b.CalledProcessError(rc, args[0] if args else kwargs.get("args"), output)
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

    _patch(vw, "subprocess", _Proxy(_subprocess_14b, run=run, check_call=check_call,
                                    check_output=check_output, call=call, Popen=Popen))
    return rec


def patch_executable(paths):
    """`os.access(p, os.X_OK)` in the VarietyWindow module is True only for `paths`.

    On Windows X_OK is true for any existing file, so the scripts' executable
    bit is the adapter's to state. Other modes go to the `os.access` already
    in place. Layers on the module's current `os` (real or an earlier proxy):
    earlier overrides stay in force (S9b F-4). Rebinds in 4.1 (script hooks).
    """
    vw = _vw_module_14b()
    current = vw.os
    prior_access = current.access
    allowed = {_path_key(p) for p in paths}

    def access(path, mode, *args, **kwargs):
        if mode == current.X_OK:
            return _path_key(path) in allowed
        return prior_access(path, mode, *args, **kwargs)

    _patch(vw, "os", _Proxy(current, access=access))


def patch_magick(path_or_none):
    """`shutil.which("magick")` → path_or_none; `get_magick_cmd` gets a fresh cache.

    The cached staticmethod is replaced for this test by functools.cache of
    the same upstream function (`__wrapped__`), so no cached value leaks into
    or out of the test (equivalent to cache_clear before and after).
    Other `shutil.which` names go to the `which` already in place. Layers on
    the module's current `shutil` (real or an earlier proxy): earlier
    overrides stay in force (S9b F-4). Rebinds in 3.2.
    """
    vw = _vw_module_14b()
    current = vw.shutil
    prior_which = current.which

    def which(name, *args, **kwargs):
        if name == "magick":
            return os.fspath(path_or_none) if path_or_none is not None else None
        return prior_which(name, *args, **kwargs)

    _patch(vw, "shutil", _Proxy(current, which=which))
    original = VarietyWindow.__dict__["get_magick_cmd"].__func__
    _patch(VarietyWindow, "get_magick_cmd", staticmethod(_functools_14b.cache(original.__wrapped__)))


def patch_fonts(mapping):
    """Font resolution without Pango or fc-match.

    mapping: gtk font name → (fcmatch_name, size, font_file).
    `Util.gtk_to_fcmatch_font(gtk)` → (fcmatch_name, size);
    `VarietyWindow.resolve_font_path(fcmatch_name)` → font_file (uncached).
    An unmapped name raises KeyError. Rebinds in 2.4 / 6.2 (fontspec).
    """
    by_gtk = dict(mapping)
    by_fc = {v[0]: v[2] for v in mapping.values()}

    def gtk_to_fcmatch_font(gtk_font_name):
        name, size, _file = by_gtk[gtk_font_name]
        return name, size

    def resolve_font_path(font_name):
        return by_fc[font_name]

    _patch(Util, "gtk_to_fcmatch_font", staticmethod(gtk_to_fcmatch_font))
    _patch(VarietyWindow, "resolve_font_path", staticmethod(resolve_font_path))


def patch_display_size_14b(width, height):
    """`Util.get_primary_display_size()` → (width, height). Section-local; 1.3 owns
    `patch_display_size` (merge item: dedupe at merge)."""
    _patch(Util, "get_primary_display_size", staticmethod(lambda hidpi_scaled=True: (width, height)))


def patch_image_size_14b(mapping):
    """`Util.get_size(path)` → mapping[path] (normcase keys). Section-local; 1.3 owns
    `patch_image_size` (merge item)."""
    table = {_path_key(k): v for k, v in mapping.items()}

    def get_size(image):
        return table[_path_key(image)]

    _patch(Util, "get_size", staticmethod(get_size))


def patch_localtime_14b(struct):
    """`time.localtime()` in the VarietyWindow module → `struct` (a time.struct_time or
    9-tuple). Layers on the module's current `time` (real or an earlier proxy):
    earlier overrides stay in force (S9b F-4). Section-local; 1.4a owns
    `patch_time` (merge item)."""
    vw = _vw_module_14b()
    fixed = time.struct_time(tuple(struct))
    _patch(vw, "time", _Proxy(vw.time, localtime=lambda *a: fixed))


def set_display_modes_14b(subject, modes):
    """Give `subject` the display modes `get_display_modes()` returns, without Jumble.

    modes: list of (id, data) where data is a dict with keys
    `set_wallpaper_param`, `imagemagick_cmd`, `fixed_image_path`, or an
    Exception instance raised by the mode's fn. Upstream's own cache field
    (`display_modes_cache`, :1427) is set. Returns the list of paths each fn
    was called with. Section-local; 1.3 owns `display_modes` (merge item).
    """
    calls = []

    def make_fn(data):
        def fn(path):
            calls.append(path)
            if isinstance(data, BaseException):
                raise data
            return _DisplayModeData_14b(**data)
        return fn

    subject.display_modes_cache = [
        _DisplayMode_14b(mode_id, mode_id, "", make_fn(data)) for mode_id, data in modes]
    return calls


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
    "Options.set_options") and every `GObject.timeout_add` (as
    Call("timeout_add", (ms,), {}), logged before its callback runs) into one
    ordered log. subject: a make_engine_subject() result; None builds one.
    Returns (return_value, calls). Rebinds in 3.2 (commands).
    """
    s = subject if subject is not None else make_engine_subject()
    rec = ui(s)
    for name in DISPATCH_TARGETS:
        rec.hook(s, name)

    def set_options(opts):
        rec.calls.append(Call("Options.set_options", (opts,), {}))

    _patch(Options, "set_options", staticmethod(set_options))
    sync_timers()
    vw = _vw_module_14b()
    inner = vw.GObject.timeout_add

    def timeout_add(ms, function, *data):
        rec.calls.append(Call("timeout_add", (ms,), {}))
        return inner(ms, function, *data)

    _patch(vw, "GObject", _Proxy(vw.GObject, timeout_add=timeout_add))
    rv = s.process_command(list(argv), initial_run)
    return rv, rec.calls
