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

"""CB-02..CB-05: clipboard monitor and quote copy (upstream `VarietyWindow.py:309-335`,
`:2963-2968` at `07dab4c`; `Options.py:686-690`; `ImageFetcher.py:30`;
`tests/core/method_allocation.csv:14`, `:172`).

Interface this suite fixes: `variety.qt.clipboard.ClipboardWatcher(
facade, clipboard, scheduler)` connects `clipboard.dataChanged`; `close()`
disconnects it. With
`engine.options.clipboard_enabled`, the lines of `clipboard.text()` that pass
`ImageFetcher.url_ok(url, clipboard_use_whitelist, clipboard_hosts)` go to
`facade.process_urls(valid, verbose=False)` through `scheduler.call_soon`.
`copy_quote(engine, clipboard)` sets `quote + " - " + author` when `engine.quote` is set.

Every row uses `QApplication.clipboard()` on the offscreen platform, Qt's in-process
`QPlatformClipboard` (`qtbase` source). No row writes the
system clipboard. `_write` reads `GetClipboardSequenceNumber` (read-only) immediately before and
after each clipboard write and records the pair; CB-04 checks the pairs. Each CB-02
case counts `dataChanged` emissions on a test-side slot.
"""

import ctypes
import logging
import threading

import pytest

from tests.qt._util import spin

NEG_WAIT_S = 0.4
_PAIRS = []


def _seq():
    return ctypes.WinDLL("user32").GetClipboardSequenceNumber()


def _write(fn, *args):
    """Run one clipboard write `fn(*args)` between two sequence-number reads; record the pair."""
    before = _seq()
    try:
        return fn(*args)
    finally:
        _PAIRS.append((before, _seq()))


class _Engine:
    """Engine stub: `options` (Options defaults), `quote`, `process_urls` recorder (urls,
    verbose, thread ident). No `scheduler`: the watcher takes it by constructor."""

    def __init__(self, options):
        self.options = options
        self.quote = None
        self.calls = []

    def process_urls(self, urls, verbose=True):
        self.calls.append((list(urls), verbose, threading.get_ident()))


@pytest.fixture
def rig():
    """(engine, clipboard, `variety.qt.clipboard`, scheduler) with a started `QtScheduler`."""
    from PySide6.QtWidgets import QApplication

    from variety.Options import Options
    from variety.qt import clipboard as clipboard_mod
    from variety.qt.scheduler import QtScheduler

    s = QtScheduler()
    s.start()
    options = Options()
    options.set_defaults()
    engine = _Engine(options)
    yield engine, QApplication.clipboard(), clipboard_mod, s
    s.stop(1)


@pytest.mark.parametrize("case", ["whitelisted", "disabled", "no_url", "not_whitelisted"])
def test_cb02_clipboard_monitor(case, rig):
    """CB-02 [whitelisted] `clipboard_enabled` True, `https://wallhaven.cc/w/x.jpg` → one
    `process_urls([url], verbose=False)` on the GUI thread; [disabled] (known-bad) enabled False →
    no call; [no_url] (zero) `hello` → no call; [not_whitelisted]
    `https://example.invalid/x.jpg` with the whitelist on → no call. Every case: `dataChanged`
    emitted at least once after the `setText`."""
    engine, clipboard, clipboard_mod, scheduler = rig
    text = {"whitelisted": "https://wallhaven.cc/w/x.jpg",
            "disabled": "https://wallhaven.cc/w/x.jpg",
            "no_url": "hello",
            "not_whitelisted": "https://example.invalid/x.jpg"}[case]
    engine.options.clipboard_enabled = case != "disabled"
    assert engine.options.clipboard_use_whitelist is True
    changed = []

    def count():
        changed.append(1)

    clipboard.dataChanged.connect(count)
    watcher = clipboard_mod.ClipboardWatcher(engine, clipboard, scheduler)
    try:
        _write(clipboard.setText, text)
        if case == "whitelisted":
            assert spin(lambda: engine.calls), "process_urls not called within 2 s"
            spin(timeout=NEG_WAIT_S)
            assert engine.calls == [([text], False, threading.get_ident())], engine.calls
        else:
            spin(timeout=NEG_WAIT_S)
            assert engine.calls == [], engine.calls
        print("CB-02 [%s] dataChanged emissions: %d" % (case, len(changed)))
        assert len(changed) >= 1, "dataChanged not emitted on setText"
    finally:
        watcher.close()
        clipboard.dataChanged.disconnect(count)


@pytest.mark.parametrize("case", ["copy", "no_quote"])
def test_cb03_quote_copy(case, rig):
    """CB-03 [copy] `engine.quote = {"quote": "q", "author": "a"}` → clipboard text `q - a`;
    [no_quote] `quote` None → text unchanged."""
    engine, clipboard, clipboard_mod, _scheduler = rig
    _write(clipboard.setText, "sentinel-CB03")
    engine.quote = {"quote": "q", "author": "a"} if case == "copy" else None
    _write(clipboard_mod.copy_quote, engine, clipboard)
    want = "q - a" if case == "copy" else "sentinel-CB03"
    assert clipboard.text() == want, clipboard.text()


def test_cb04_system_clipboard_untouched():
    """CB-04 (invariant): `GetClipboardSequenceNumber` equal before and after every recorded
    clipboard write (CB-02, CB-03 and one `setText` here, so the row runs alone) and at least
    1 pair (offscreen clipboard is in-process; no system clipboard write)."""
    from PySide6.QtWidgets import QApplication

    _write(QApplication.clipboard().setText, "CB-04")
    print("CB-04 sequence-number pairs: %d; %r" % (len(_PAIRS), _PAIRS))
    assert len(_PAIRS) >= 1
    assert all(a == b for a, b in _PAIRS), _PAIRS


def test_cb05_no_options(tmp_path):
    """CB-05 [no_options]: the builder engine's `options` is None, as the
    engine's from its construction to its first `reload_config` (`variety/host.py:178`,
    `variety/core/engine.py:129`, `:217`). Three `dataChanged` emissions → 0 records at ERROR
    on the `variety` logger and 0 `process_urls` posts. No clipboard write. At `ea13e32`: 3
    ERROR records with a traceback."""
    from tests.qt import _builder

    class _Errors(logging.Handler):
        def __init__(self):
            super().__init__(level=logging.ERROR)
            self.records = []

        def emit(self, record):
            self.records.append(record)

    r = _builder.build(tmp_path / "profile")
    log, handler, posts = logging.getLogger("variety"), _Errors(), []
    real = r.scheduler.call_soon
    r.scheduler.call_soon = lambda fn, *args: (posts.append(fn), real(fn, *args))[1]
    log.addHandler(handler)
    try:
        assert r.engine.options is None
        for _n in range(3):
            r.app.clipboard().dataChanged.emit()
        spin(timeout=0.1)
        assert [x.getMessage() for x in handler.records] == []
        assert posts == [] and r.engine.calls == [], (posts, r.engine.calls)
    finally:
        log.removeHandler(handler)
        del r.scheduler.call_soon
        r.close()
