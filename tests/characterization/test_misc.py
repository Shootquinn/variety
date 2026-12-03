"""TP-1.3 test_misc.py (9 cases). All INV unless marked INV-DEFECT."""

import importlib

from jumble.Jumble import Jumble
from tests.characterization import _subject
from variety.AttrDict import AttrDict
from variety.ImageFetcher import ImageFetcher
from variety.plugins.IQuoteSource import IQuoteSource

# ------------------------------------------------------------------ M-01 (3)


def test_m01_url_ok_upper_case_extension():
    assert ImageFetcher.url_ok("http://www.host.com/x/IMG.JPG", False, []) is True


def test_m01_url_ok_whitelist_case_insensitive_substring():
    hosts = ["  FLICKR.com ", "wallbase.cc"]
    assert (
        ImageFetcher.url_ok("https://WWW.Flickr.COM/photos/1", True, hosts),
        ImageFetcher.url_ok("http://notflickr.com.example.org/a", True, hosts),
    ) == (True, True)


def test_m01_url_ok_ftp_rejected():
    assert (
        ImageFetcher.url_ok("ftp://flickr.com/a.jpg", True, ["flickr.com"]),
        ImageFetcher.url_ok("ftp://flickr.com/a.jpg", False, []),
    ) == (False, False)


# ------------------------------------------------------------------ M-02 (2)


def test_m02_asdict_round_trip():
    a = AttrDict({"a": {"b": [1, {"c": 2}], "t": (3, 4)}, "s": "x"})
    d = a.asdict()
    assert d == {"a": {"b": [1, {"c": 2}], "t": [3, 4]}, "s": "x"}
    assert (type(d), type(d["a"]), type(d["a"]["b"][1])) == (dict, dict, dict)
    assert AttrDict(d).a.b[1].c == 2


def test_m02_merge():
    a = AttrDict({"x": 1})
    a.merge({"y": {"z": 2}})
    a.merge([("w", [{"v": 3}])])
    assert (a.x, a.y.z, a.w[0].v, type(a.y), type(a.w[0])) == (1, 2, 3, AttrDict, AttrDict)


# ------------------------------------------------------------------ M-03 (2)


def _fixture_jumble():
    j = Jumble([str(_subject.FIXTURES / "plugins")])
    j.load()
    return j


def test_m03_get_plugins_by_typename_and_name():
    j = _fixture_jumble()
    names = lambda ps: [p["info"]["name"] for p in ps]  # noqa: E731
    assert (
        names(j.get_plugins()),
        names(j.get_plugins(typename="CharPluginAlpha")),
        names(j.get_plugins(name="Beta")),
        names(j.get_plugins(name="beta")),
    ) == (["Alpha", "Beta"], ["Alpha"], ["Beta"], [])


def test_m03_get_plugins_by_active():
    j = _fixture_jumble()
    [alpha] = j.get_plugins(name="Alpha")
    alpha["plugin"].activate()
    names = lambda ps: [p["info"]["name"] for p in ps]  # noqa: E731
    assert (names(j.get_plugins(active=True)), names(j.get_plugins(active=False))) == (["Alpha"], ["Beta"])


# ------------------------------------------------------------------ M-04 (2) INV-DEFECT

# MEASURED at red on this host (S7a ruling 2c): the builtin quote set minus
# CustomUnixCommand (class CliSource), FortuneSource, UrbanDictionarySource.
LOADED_QUOTE_SOURCES = {"GoodreadsSource", "LocalFilesSource", "QuotationsPageSource"}
NOT_LOADING = ["CustomUnixCommand", "FortuneSource", "UrbanDictionarySource"]


def test_m04_builtin_quote_sources_loaded_on_windows():
    """INV-DEFECT (S7a 2c): three builtin quote plugins do not load (`from locale import gettext`)."""
    j = Jumble([str(_subject.BUILTIN_PLUGINS)])
    j.load()
    assert {p["class"].__name__ for p in j.get_plugins(IQuoteSource)} == LOADED_QUOTE_SOURCES


def test_m04_locale_gettext_import_error():
    """INV-DEFECT (S7a 2c): `locale.gettext` is POSIX-only."""
    outcome = {}
    for name in NOT_LOADING:
        try:
            importlib.import_module("variety.plugins.builtin.quotes." + name)
            outcome[name] = "imported"
        except ImportError as e:
            msg = str(e)
            outcome[name] = ("gettext" in msg and "locale" in msg) and "ImportError(gettext, locale)"
    assert outcome == {name: "ImportError(gettext, locale)" for name in NOT_LOADING}
