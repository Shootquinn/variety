"""WindowsPlatform (TP-2.3 PS-03; Phase 2 owner table, TP-4.1b).

Bodies landed: `known_folders` (4.1a); `set_wallpaper`, `get_wallpaper`, `set_lock_screen`, `resolve_hook` as
`return super().<name>(...)` (hook precedence and hook lookup live in `Platform`; the base
marks all four abstract, as FakePlatform overrides them), `_apply_wallpaper`, `_read_wallpaper`, `display_geometry`, `capabilities` (4.1b); `acquire_instance`, `ipc_serve`,
`ipc_send` (5.1c1: `instance.py`, `ipc.py`); `get_autostart`, `set_autostart` (5.2a:
`autostart.py`, default profile `known_folders()["config"]`); `open_path`, `open_url`,
`edit_file`, `trash` (5.2b: `shell.py`); `capabilities().trash` True; `run_hook` (5.3:
`hooks.py`).
`_apply_lock_screen` is never defined: the lock screen is not implemented on Windows (4.3).
Every other member raises NotImplementedError until its owner lands it (5.1, 5.2, 5.3, 6.1).
"""

from multiprocessing.connection import AuthenticationError

from variety.platform.base import Capabilities, NoInstance, Platform
from variety.platform.windows import (autostart, display, folders, hooks, instance, ipc,
                                      shell, wallpaper)


def _todo(name):
    raise NotImplementedError("WindowsPlatform.%s: Phase 2" % name)


class WindowsPlatform(Platform):
    def get_wallpaper(self, *, script=None):
        return super().get_wallpaper(script=script)

    def set_wallpaper(self, path, mode, *, auto="manual", original=None, script=None):
        return super().set_wallpaper(path, mode, auto=auto, original=original, script=script)

    def resolve_hook(self, name, *, script=None):
        return super().resolve_hook(name, script=script)

    def _apply_wallpaper(self, path, mode):
        wallpaper.apply_wallpaper(path, mode)

    def _read_wallpaper(self):
        return wallpaper.read_wallpaper()

    def run_hook(self, path, args, *, timeout=10):
        return hooks.run_hook(path, args, timeout=timeout)

    def set_lock_screen(self, path, mode, *, auto="manual", original=None, script=None):
        return super().set_lock_screen(path, mode, auto=auto, original=original, script=script)

    def acquire_instance(self, profile):
        return instance.acquire(profile)

    def _ipc_key(self):
        directory = ipc.key_dir(None)
        return ipc.read_key(directory if directory else self.known_folders()["cache"])

    def ipc_serve(self, profile, handler):
        key = self._ipc_key()
        return ipc.serve(instance.names(profile)[1], key, handler)

    def ipc_send(self, profile, argv):
        if not instance.mutex_exists(profile):
            raise NoInstance("no instance holds profile %r" % (profile,))
        key = self._ipc_key()
        try:
            return ipc.send(instance.names(profile)[1], key, argv)
        except AuthenticationError as e:
            # R-3 (W2-SE1 F-3, S21): the seam names OSError for a refused or unanswered request.
            raise OSError("ipc: the running instance refused the request (key mismatch): %s"
                          % e) from e
        except (EOFError, ConnectionError) as e:
            # Closed before the reply (EOFError at recv) or before the send (BrokenPipeError,
            # WinError 232, at the write): both are "no reply" (S2r).
            raise OSError("ipc: no reply from the running instance (connection closed)") from e

    def get_autostart(self, profile):
        return autostart.get_autostart(profile, self.known_folders()["config"])

    def set_autostart(self, enabled, profile):
        autostart.set_autostart(enabled, profile, self.known_folders()["config"])

    def open_path(self, path):
        shell.open_path(path)

    def open_url(self, url):
        shell.open_url(url)

    def edit_file(self, path):
        shell.edit_file(path)

    def trash(self, path):
        return shell.trash(path)

    def known_folders(self):
        return folders.known_folders()

    def tool_path(self, name):
        _todo("tool_path")

    def subprocess_kwargs(self):
        _todo("subprocess_kwargs")

    def display_geometry(self):
        return display.display_geometry()

    def find_font_file(self, family, weight, style):
        _todo("find_font_file")

    def capabilities(self):
        return Capabilities(lock_screen=False, slideshow=False, fortune=False, trash=True)
