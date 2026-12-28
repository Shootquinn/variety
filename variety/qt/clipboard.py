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

"""Clipboard monitor and quote copy (CB-02, CB-03; upstream `VarietyWindow.py:309-335`
`register_clipboard` and `:2963-2968` `quote_copy_to_clipboard` at `07dab4c`;
`tests/core/method_allocation.csv:14`, `:172`).

`ClipboardWatcher(facade, clipboard, scheduler)` connects `clipboard.dataChanged`
(GTK `owner-change` upstream); `close()` disconnects it. A change while `facade.options` is
None returns at once: the options are None from the engine's construction until its first
`reload_config`, a span the first-run dialogs hold open (CB-05). On a change
with `facade.options.clipboard_enabled`, the lines of `clipboard.text()` that pass
`ImageFetcher.url_ok(url, clipboard_use_whitelist, clipboard_hosts)` go to
`facade.process_urls(valid, verbose=False)` through `scheduler.call_soon`.
`copy_quote(facade, clipboard)` sets `quote + " - " + author` when `facade.quote` is set;
upstream's `clipboard.store()` has no call here (the Windows platform plugin flushes the
clipboard at exit). Both run on the GUI thread.
"""

import functools
import logging

from variety.ImageFetcher import ImageFetcher

logger = logging.getLogger("variety")


class ClipboardWatcher:
    def __init__(self, facade, clipboard, scheduler):
        self._facade = facade
        self._clipboard = clipboard
        self._scheduler = scheduler
        clipboard.dataChanged.connect(self._on_changed)

    def close(self):
        try:
            self._clipboard.dataChanged.disconnect(self._on_changed)
        except (RuntimeError, TypeError):
            pass  # already disconnected

    def _on_changed(self):
        try:
            options = self._facade.options
            if options is None or not options.clipboard_enabled:
                return
            text = self._clipboard.text()
            logger.debug("Clipboard: %s", text)
            if not text:
                return
            valid = [
                url
                for url in text.split("\n")
                if ImageFetcher.url_ok(
                    url, options.clipboard_use_whitelist, options.clipboard_hosts
                )
            ]
            if valid:
                logger.info("Received clipboard URLs: %s", valid)
                self._scheduler.call_soon(
                    functools.partial(self._facade.process_urls, valid, verbose=False)
                )
        except Exception:
            logger.exception("Exception when processing clipboard:")


def copy_quote(facade, clipboard):
    quote = facade.quote
    if quote:
        clipboard.setText(quote["quote"] + " - " + quote["author"])
