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

"""UQ-01..UQ-04: the two Unix-only quote sources are not loaded on Windows.

`FortuneSource` (`FortuneSource.py`, "UNIX fortune program") runs the Unix `fortune`
program; `CliSource` (`CustomUnixCommand.py`, "Custom Unix Command") runs the
`quotes_unix_cmd` option, by default `python3 -c ...`. Windows has neither.

Interface: `Platform.skipped_plugins()` gives the class names of the built-in plugins the
backend does not load (`frozenset()` in the base class, so FakePlatform and any other
backend load all); `WindowsPlatform` gives `FortuneSource` and `CliSource`.
`VarietyEngine._load_jumble()` builds `engine.jumble` from the built-in plugin folder and
`engine.plugins_folder`, loads it and removes the plugins whose class name the platform
skips. Each engine is built on `_options` and `_populate` (`tests/core/_engine_support.py`)
under `tmp_path`; `subprocess.Popen` is replaced by a recorder that raises, so no process
starts.
"""

import subprocess

import pytest

from tests.core._engine_support import _engine_cls, _options, _populate
from variety.platform import get_platform
from variety.platform.windows import WindowsPlatform

FORTUNE, CUSTOM, LOCAL = "UNIX fortune program", "Custom Unix Command", "Local text files"
UNIX_CLASSES = frozenset({"FortuneSource", "CliSource"})


class _Popen:
    """`subprocess.Popen` stand-in: records the argv, starts nothing, raises OSError."""

    def __init__(self):
        self.calls = []

    def __call__(self, args, *a, **kw):
        self.calls.append(args)
        raise OSError("no process in this test: %r" % (args,))


def _engine(tmp_path, monkeypatch, scheduler, ui, platform, conf=""):
    options = _options(tmp_path, monkeypatch, conf)
    engine = _populate(_engine_cls()(options, scheduler, ui, platform), options)
    engine._load_jumble()
    return engine


def _quote_names(engine):
    from variety.plugins.IQuoteSource import IQuoteSource

    return [p["info"]["name"] for p in engine.jumble.get_plugins(IQuoteSource)]


def _quotes_engine(engine):
    from variety.QuotesEngine import QuotesEngine

    qe = QuotesEngine(parent=engine)
    qe.update_plugins()
    qe.running, qe.cache, qe.prepared, qe.used = True, {}, [], []
    qe.last_error_notification_time = 0
    return qe


def test_uq01_skipped_plugins():
    """UQ-01: `WindowsPlatform().skipped_plugins()` is `{FortuneSource, CliSource}`; the
    session FakePlatform (the base class value) gives `frozenset()`."""
    assert WindowsPlatform().skipped_plugins() == UNIX_CLASSES
    assert get_platform().skipped_plugins() == frozenset()


@pytest.mark.parametrize("case", ["windows", "other"])
def test_uq02_loaded_quote_plugins(case, tmp_path, monkeypatch, scheduler, ui):
    """UQ-02: [windows] an engine on `WindowsPlatform` loads the built-in quote plugins
    without `UNIX fortune program` and `Custom Unix Command`, and no loaded plugin of any
    kind has a skipped class name; `Local text files` is loaded. [other] an engine on the
    FakePlatform (the platform of every non-Windows backend) loads both."""
    platform = WindowsPlatform() if case == "windows" else get_platform()
    engine = _engine(tmp_path, monkeypatch, scheduler, ui, platform)
    names = _quote_names(engine)
    classes = {p["class"].__name__ for p in engine.jumble.get_plugins()}
    assert LOCAL in names, names
    if case == "windows":
        assert FORTUNE not in names and CUSTOM not in names, names
        assert classes & UNIX_CLASSES == set(), classes
    else:
        assert FORTUNE in names and CUSTOM in names, names
        assert UNIX_CLASSES <= classes, classes


def test_uq03_no_subprocess_with_default_options(tmp_path, monkeypatch, scheduler, ui):
    """UQ-03: an engine on `WindowsPlatform` with the default options plus
    `quotes_enabled = True` and `internet_enabled = False` (no network source): no active
    `QuotesEngine` plugin is a Unix source, and the active plugins that need no internet
    are `Local text files` alone; `get_one_quote()` with each of them as the only candidate
    gives a quote, and `subprocess.Popen` is never called."""
    popen = _Popen()
    monkeypatch.setattr(subprocess, "Popen", popen)
    engine = _engine(tmp_path, monkeypatch, scheduler, ui, WindowsPlatform(),
                     conf="quotes_enabled = True\ninternet_enabled = False\n")
    assert engine.options.quotes_disabled_sources == [], engine.options.quotes_disabled_sources
    qe = _quotes_engine(engine)
    names = [p["info"]["name"] for p in qe.plugins]
    assert FORTUNE not in names and CUSTOM not in names, names
    local = [p for p in qe.plugins if not p["plugin"].needs_internet()]
    assert [p["info"]["name"] for p in local] == [LOCAL], local
    for plugin in local:
        qe.plugins = [plugin]
        quote = qe.get_one_quote()
        assert quote and quote["quote"].strip(), (plugin["info"]["name"], quote)
    assert popen.calls == [], popen.calls


def test_uq04_disabled_names_load_and_save(tmp_path, monkeypatch, scheduler, ui):
    """UQ-04: a profile whose `quotes_disabled_sources` names both Unix sources and whose
    `pluginconfig/quotes/` holds one text file: the options read the two names; the engine
    on `WindowsPlatform` loads with no error; the active quote plugins that need no
    internet are `Local text files` alone and `get_one_quote()` gives the quote of that
    file; `Options.write()` and a
    new read keep the two names; `subprocess.Popen` is never called."""
    from variety.Options import Options

    popen = _Popen()
    monkeypatch.setattr(subprocess, "Popen", popen)
    conf = ("internet_enabled = False\nquotes_enabled = True\n"
            "quotes_disabled_sources = %s|%s\n" % (FORTUNE, CUSTOM))
    quotes = tmp_path / "profile" / "pluginconfig" / "quotes"
    quotes.mkdir(parents=True)
    (quotes / "mine.txt").write_text("Only this quote here -- A. Author\n.\n", encoding="utf-8")
    engine = _engine(tmp_path, monkeypatch, scheduler, ui, WindowsPlatform(), conf=conf)
    assert engine.options.quotes_disabled_sources == [FORTUNE, CUSTOM]
    qe = _quotes_engine(engine)
    local = [p for p in qe.plugins if not p["plugin"].needs_internet()]
    assert [p["info"]["name"] for p in local] == [LOCAL], local
    quote = qe.get_one_quote()
    assert (quote["quote"].strip(), quote["author"]) == ("Only this quote here", "A. Author"), quote
    engine.options.write()
    again = Options()
    again.read()
    assert again.quotes_disabled_sources == [FORTUNE, CUSTOM]
    assert popen.calls == [], popen.calls
