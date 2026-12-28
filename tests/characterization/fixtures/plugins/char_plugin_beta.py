"""M-03 fixture plugin (loaded by Jumble, not collected by pytest)."""

from jumble.IPlugin import IPlugin


class CharPluginBeta(IPlugin):
    @classmethod
    def get_info(cls):
        return {"name": "Beta", "description": "M-03 fixture", "version": "1.0", "author": "test"}
