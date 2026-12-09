"""WindowsPlatform skeleton (TP-2.3 PS-03): every one of the 20 members raises NotImplementedError until Phase 2.

Phase 2 bodies override `set_wallpaper`, `get_wallpaper`, `set_lock_screen`
with `return super().<name>(...)` (hook precedence lives in `Platform`) and
implement `_apply_wallpaper`, `_read_wallpaper`, `_apply_lock_screen`.
"""

from variety.platform.base import Platform
from variety.platform.windows import folders


def _todo(name):
    raise NotImplementedError("WindowsPlatform.%s: Phase 2" % name)


class WindowsPlatform(Platform):
    def get_wallpaper(self, *, script=None):
        _todo("get_wallpaper")

    def set_wallpaper(self, path, mode, *, auto="manual", original=None, script=None):
        _todo("set_wallpaper")

    def resolve_hook(self, name, *, script=None):
        _todo("resolve_hook")

    def run_hook(self, path, args, *, timeout=10):
        _todo("run_hook")

    def set_lock_screen(self, path, mode, *, auto="manual", original=None, script=None):
        _todo("set_lock_screen")

    def acquire_instance(self, profile):
        _todo("acquire_instance")

    def ipc_serve(self, profile, handler):
        _todo("ipc_serve")

    def ipc_send(self, profile, argv):
        _todo("ipc_send")

    def get_autostart(self, profile):
        _todo("get_autostart")

    def set_autostart(self, enabled, profile):
        _todo("set_autostart")

    def open_path(self, path):
        _todo("open_path")

    def open_url(self, url):
        _todo("open_url")

    def edit_file(self, path):
        _todo("edit_file")

    def trash(self, path):
        _todo("trash")

    def known_folders(self):
        return folders.known_folders()

    def tool_path(self, name):
        _todo("tool_path")

    def subprocess_kwargs(self):
        _todo("subprocess_kwargs")

    def display_geometry(self):
        _todo("display_geometry")

    def find_font_file(self, family, weight, style):
        _todo("find_font_file")

    def capabilities(self):
        _todo("capabilities")
