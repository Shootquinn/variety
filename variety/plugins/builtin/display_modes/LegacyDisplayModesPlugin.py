import os
from typing import List

from variety.plugins.IDisplayModesPlugin import DisplayMode, IDisplayModesPlugin, StaticDisplayMode
from variety.profile import get_profile_path
from variety.Util import _


class LegacyDisplayModesPlugin(IDisplayModesPlugin):
    @classmethod
    def get_info(cls):
        return {
            "name": "LegacyDisplayModesPlugin",
            "description": "Legacy display mode for compatibility with past Variety versions",
            "version": "1.0",
            "author": "Peter Levi",
        }

    def display_modes(self) -> List[DisplayMode]:
        # the script of the profile in use (TP-7.2a NP-02); the text is built at the call
        script = os.path.join(get_profile_path(), "scripts", "set_wallpaper")
        return [
            StaticDisplayMode(
                id="os",
                title=_("[Legacy] Controlled via OS settings, not by Variety. Fast."),
                description=_(
                    "Display mode is controlled by your OS Appearance settings and by the logic "
                    "for your desktop environment in {}. "
                    "Provides compatibility with past Variety versions."
                ).format(script),
                set_wallpaper_param="os",
            )
        ]

    def order(self):
        return 1000
