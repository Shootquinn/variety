"""Clipboard monitor and quote copy (TP-6.3b CB-02, CB-03; upstream `VarietyWindow.py:309-335`
`register_clipboard` and `:2963-2968` `quote_copy_to_clipboard` at `07dab4c`;
`tests/core/method_allocation.csv:14`, `:172`).

`ClipboardWatcher(engine, clipboard)` connects `clipboard.dataChanged` (GTK `owner-change`
upstream); `close()` disconnects it. On a change with `engine.options.clipboard_enabled`, the
lines of `clipboard.text()` that pass `ImageFetcher.url_ok(url, clipboard_use_whitelist,
clipboard_hosts)` go to `engine.process_urls(valid, verbose=False)` through
`engine.scheduler.call_soon`. `copy_quote(engine, clipboard)` sets `quote + " - " + author` when
`engine.quote` is set; upstream's `clipboard.store()` has no call here (the Windows platform
plugin flushes the clipboard at exit, DECLARED). Both run on the GUI thread.
"""

import functools
import logging

from variety.ImageFetcher import ImageFetcher

logger = logging.getLogger("variety")


class ClipboardWatcher:
    def __init__(self, engine, clipboard):
        self._engine = engine
        self._clipboard = clipboard
        clipboard.dataChanged.connect(self._on_changed)

    def close(self):
        try:
            self._clipboard.dataChanged.disconnect(self._on_changed)
        except (RuntimeError, TypeError):
            pass  # already disconnected

    def _on_changed(self):
        try:
            options = self._engine.options
            if not options.clipboard_enabled:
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
                self._engine.scheduler.call_soon(
                    functools.partial(self._engine.process_urls, valid, verbose=False)
                )
        except Exception:
            logger.exception("Exception when processing clipboard:")


def copy_quote(engine, clipboard):
    quote = engine.quote
    if quote:
        clipboard.setText(quote["quote"] + " - " + quote["author"])
