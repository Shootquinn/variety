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

"""FakePlatform: the in-memory backend for tests and the characterization adapter.

All state is per instance; no module-level registry. `FakePlatform(root)`
puts the known folders under `root` (nothing is created on disk). Test API
(not Platform members): `calls` (ordered `(name, args_tuple)` log),
`reset(root)`, `set_geometry`, `set_folder` (a callable is resolved at each
`known_folders()` call), `set_tool`, `set_font`, `set_capabilities`.
`run_hook` never spawns: it records the call and returns `HookResult(0, "", False)`.
Instance locks, IPC servers and autostart are keyed on `profile_key(profile)`.
"""

import dataclasses
import os

from variety.platform.base import (Capabilities, DisplayGeometry, HookResult, NoInstance, Platform,
                                   profile_key)

FOLDER_KEYS = ("config", "cache", "pictures", "system_wallpapers", "profiles")


class _Handle:
    """A held instance lock or a running IPC server; `release()` / `close()` drop it."""

    def __init__(self, table, key):
        self._table, self._key = table, key

    def release(self):
        self._table.pop(self._key, None)

    close = release


class FakePlatform(Platform):
    def __init__(self, root):
        self.reset(root)

    def reset(self, root):
        """Drop all state and re-root the known folders at `root`."""
        self.root = os.path.abspath(str(root))
        self.calls = []
        self._folders = {k: os.path.join(self.root, k) for k in FOLDER_KEYS}
        self._geometry = DisplayGeometry(primary=(1920, 1080), virtual=(1920, 1080), scale=1.0)
        self._caps = Capabilities(lock_screen=True, slideshow=False, fortune=False, trash=True)
        self._tools = {}
        self._fonts = {}
        self._instances = {}
        self._servers = {}
        self._autostart = {}
        self._wallpaper = None
        self._lock_screen = None
        self._text_scale = 1.0

    def _record(self, name, *args):
        self.calls.append((name, args))

    # ------------------------------------------------------------ test API

    def set_geometry(self, geometry):
        self._geometry = geometry

    def set_folder(self, key, path_or_callable):
        self._folders[key] = path_or_callable

    def set_tool(self, name, path):
        self._tools[name] = path

    def set_font(self, family, weight, style, path):
        self._fonts[(family, weight, style)] = path

    def set_capabilities(self, **fields):
        self._caps = dataclasses.replace(self._caps, **fields)

    def set_text_scale(self, value):
        self._text_scale = float(value)

    # ------------------------------------------------------------ wallpaper

    def set_wallpaper(self, path, mode, *, auto="manual", original=None, script=None):
        return super().set_wallpaper(path, mode, auto=auto, original=original, script=script)

    def get_wallpaper(self, *, script=None):
        return super().get_wallpaper(script=script)

    def set_lock_screen(self, path, mode, *, auto="manual", original=None, script=None):
        return super().set_lock_screen(path, mode, auto=auto, original=original, script=script)

    def resolve_hook(self, name, *, script=None):
        return super().resolve_hook(name, script=script)

    def run_hook(self, path, args, *, timeout=10):
        self._record("run_hook", path, list(args), timeout)
        return HookResult(rc=0, stdout="", timed_out=False)

    def _apply_wallpaper(self, path, mode):
        self._record("_apply_wallpaper", path, mode)
        self._wallpaper = path

    def _read_wallpaper(self):
        return self._wallpaper

    def _apply_lock_screen(self, path, mode):
        self._record("_apply_lock_screen", path, mode)
        self._lock_screen = path

    # ------------------------------------------------------------ instance, IPC

    def acquire_instance(self, profile):
        key = profile_key(profile)
        if key in self._instances:
            return None
        lock = self._instances[key] = _Handle(self._instances, key)
        return lock

    def ipc_serve(self, profile, handler):
        key = profile_key(profile)
        self._servers[key] = handler
        return _Handle(self._servers, key)

    def ipc_send(self, profile, argv):
        handler = self._servers.get(profile_key(profile))
        if handler is None:
            raise NoInstance("no instance serving profile %r" % (profile,))
        reply = handler(list(argv))
        return "" if reply is None else reply

    # ------------------------------------------------------------ shell actions

    def get_autostart(self, profile):
        return self._autostart.get(profile_key(profile), False)

    def set_autostart(self, enabled, profile):
        self._record("set_autostart", enabled, profile)
        self._autostart[profile_key(profile)] = bool(enabled)

    def open_path(self, path):
        self._record("open_path", path)

    def open_url(self, url):
        self._record("open_url", url)

    def edit_file(self, path):
        self._record("edit_file", path)

    def trash(self, path):
        self._record("trash", path)
        if not os.path.isfile(path):
            return False
        os.remove(path)
        return True

    # ------------------------------------------------------------ locations, tools, geometry

    def known_folders(self):
        return {k: (v() if callable(v) else v) for k, v in self._folders.items()}

    def tool_path(self, name):
        return self._tools.get(name)

    def subprocess_kwargs(self):
        return {}

    def display_geometry(self):
        return self._geometry

    def find_font_file(self, family, weight, style):
        return self._fonts.get((family, weight, style))

    def text_scale(self):
        self._record("text_scale")
        return self._text_scale

    def capabilities(self):
        return self._caps
