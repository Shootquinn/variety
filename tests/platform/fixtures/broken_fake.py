"""PC-02 known-bad: a Platform backend with 19 of the 20 members; `get_wallpaper` is missing.

Imported by the test, never collected. Instantiation must raise TypeError.
"""

from variety.platform import Platform


class BrokenFake(Platform):
    def __init__(self, root):
        self.root = root

    # get_wallpaper: missing on purpose.

    def set_wallpaper(self, path, mode, *, auto="manual", original=None):
        return None

    def resolve_hook(self, name):
        return None

    def run_hook(self, path, args, *, timeout=10):
        return None

    def set_lock_screen(self, path, mode, *, auto="manual", original=None):
        return False

    def acquire_instance(self, profile_id):
        return None

    def ipc_serve(self, profile_id, handler):
        return None

    def ipc_send(self, profile_id, argv):
        return ""

    def get_autostart(self):
        return False

    def set_autostart(self, enabled):
        return None

    def open_path(self, path):
        return None

    def open_url(self, url):
        return None

    def edit_file(self, path):
        return None

    def trash(self, path):
        return False

    def known_folders(self):
        return {}

    def tool_path(self, name):
        return None

    def subprocess_kwargs(self):
        return {}

    def display_geometry(self):
        return None

    def find_font_file(self, family, weight, style):
        return None

    def capabilities(self):
        return None
