"""Strict stub for gi, dbus and cairo (TP-1.2 Stub surface; Design Notes P-1).

Only the import-time surface upstream needs resolves. Everything else raises
GiStubCalled (logged first, see tests/_harness/violations.py):

- any public attribute outside ALLOWLIST on a stub module or stub class;
- instantiating an allowlisted base (instantiation is runtime; the
  characterization adapter builds subjects with __new__);
- any public attribute missing on an instance of a stub base.

Names starting with "_" raise AttributeError, so Python and pytest
introspection (`__file__`, `__wrapped__`, `_pytestfixturefunction`, ...) behaves
normally. Real gi reports a missing typelib with ValueError from
`require_version` and ImportError from `from gi.repository import X`; the stub
does the same for namespaces outside the allowlist and logs nothing, so
`indicator.py:33-46` takes its fallback.

Any addition to ALLOWLIST needs file:line evidence and an SWE ruling, and is
mirrored in the literal in tests/harness/test_stub.py (H-02).
"""

import sys
import types

from tests._harness import violations as _v

ALLOWLIST = {
    "gi": frozenset({"require_version", "repository"}),
    "gi.repository": frozenset({
        "GExiv2", "GLib", "GObject", "Gdk", "GdkPixbuf", "Gio", "Gtk", "Notify",
        "Pango", "PangoCairo",
    }),
    # Bases: AboutDialog (variety_lib/AboutDialog.py:24), Builder
    # (variety_lib/Builder.py:41), Dialog (4 dialogs), Window
    # (ThumbsWindow.py:30, VarietyWindow.py:87); Widget read in a class body
    # (ThumbsWindow.py:31).
    "gi.repository.Gtk": frozenset({"AboutDialog", "Builder", "Dialog", "Widget", "Window"}),
    "gi.repository.GObject": frozenset({"SIGNAL_RUN_FIRST"}),  # ThumbsWindow.py:31
    "gi.repository.GdkPixbuf": frozenset({"Pixbuf"}),
    "gi.repository.GdkPixbuf.Pixbuf": frozenset({"get_formats"}),  # Util.py:61
    "gi.repository.GExiv2": frozenset({"Metadata"}),  # Util.py:176
    "gi.repository.Notify": frozenset({"init"}),  # VarietyWindow.py:72
    "gi.repository.Gdk": frozenset(),
    "gi.repository.Gio": frozenset(),
    "gi.repository.GLib": frozenset(),
    "gi.repository.Pango": frozenset(),
    "gi.repository.PangoCairo": frozenset(),
    # variety/__init__.py:18 imports; :91 subclasses Object; :97 applies method.
    "dbus": frozenset({"glib", "service"}),
    "dbus.service": frozenset({"Object", "method"}),
    "dbus.glib": frozenset(),
    "cairo": frozenset(),  # QuoteWriter.py:19
}

# Allowlisted names that are base classes.
_CLASSES = {
    "gi.repository.Gtk": {"AboutDialog", "Builder", "Dialog", "Widget", "Window"},
    "gi.repository.GdkPixbuf": {"Pixbuf"},
    "gi.repository.GExiv2": {"Metadata"},
    "dbus.service": {"Object"},
}

_TOP_LEVEL = ("gi", "dbus", "cairo")
_MARK = "_variety_gi_stub"


def _fail(path):
    _v.raise_violation("gi", _v.GiStubCalled, path)


class _StubModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if self.__name__ == "gi.repository":
            # How real gi reports a missing typelib; not a violation.
            raise ImportError(
                "cannot import name %r from 'gi.repository' (no typelib in stub)" % name)
        _fail("%s.%s" % (self.__name__, name))


class _StubMeta(type):
    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        _fail("%s.%s" % (cls._stub_path, name))


class _StubBase(metaclass=_StubMeta):
    _stub_path = "stub"

    def __init__(self, *args, **kwargs):
        _fail("%s() instantiated (as %s)" % (self._stub_path, type(self).__qualname__))

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        _fail("%s.%s (instance of %s)" % (self._stub_path, name, type(self).__qualname__))


def _make_class(path, allowed):
    ns = {"_stub_path": path, "__module__": path.rsplit(".", 1)[0]}
    if path == "gi.repository.GdkPixbuf.Pixbuf" and "get_formats" in allowed:
        ns["get_formats"] = staticmethod(lambda: [])
    return _StubMeta(path.rsplit(".", 1)[1], (_StubBase,), ns)


def _value(path, name, allow):
    """The stub object for allowlisted `path.name`."""
    full = "%s.%s" % (path, name)
    if name in _CLASSES.get(path, ()):
        return _make_class(full, allow.get(full, frozenset()))
    if full == "gi.require_version":
        namespaces = set(allow.get("gi.repository", ()))

        def require_version(namespace, version):
            if namespace not in namespaces:
                raise ValueError("Namespace %s not available" % namespace)
            return None

        return require_version
    if full == "gi.repository.GObject.SIGNAL_RUN_FIRST":
        return 1
    if full == "gi.repository.Notify.init":
        return lambda app_name: True
    if full == "dbus.service.method":
        def method(*args, **kwargs):
            return lambda fn: fn
        return method
    raise KeyError("no stub value for %s" % full)


def install(allowlist=None):
    """Put fresh stub modules into sys.modules for `allowlist` (default ALLOWLIST)."""
    allow = {k: frozenset(v) for k, v in (allowlist if allowlist is not None else ALLOWLIST).items()}
    modules = {}

    def module(path):
        if path not in modules:
            m = _StubModule(path)
            setattr(m, _MARK, True)
            modules[path] = m
        return modules[path]

    for top in _TOP_LEVEL:
        module(top)
    # Submodules first, so attributes below can point at them.
    for ns in allow.get("gi.repository", ()):
        module("gi.repository." + ns)
    module("gi.repository")
    module("dbus.service")
    module("dbus.glib")

    for path, names in allow.items():
        if path not in modules:
            continue  # class paths (GdkPixbuf.Pixbuf) are handled by _make_class
        m = modules[path]
        for name in names:
            sub = "%s.%s" % (path, name)
            if sub in modules:
                setattr(m, name, modules[sub])
            else:
                setattr(m, name, _value(path, name, allow))

    for path, m in modules.items():
        sys.modules[path] = m
    return modules


def installed():
    gi = sys.modules.get("gi")
    return gi is not None and getattr(gi, _MARK, False) is True
