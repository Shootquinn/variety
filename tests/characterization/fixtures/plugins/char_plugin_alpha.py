"""TP-1.3 M-03 fixture plugin (loaded by Jumble, not collected by pytest)."""

from jumble.IPlugin import IPlugin


class CharPluginAlpha(IPlugin):
    @classmethod
    def get_info(cls):
        return {"name": "Alpha", "description": "M-03 fixture", "version": "1.0", "author": "1.3"}
