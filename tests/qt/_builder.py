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

"""The `tests/qt` builder.

The one fake engine and the one rig for every row that builds a `Shell`, and for
`scripts/qt/capture_screens.py`.
- `ENGINE_EXTRAS`: the public names of `FakeEngine` that are no `EngineFacade` member.
- `FakeEngine(scheduler=None)`: reading an `EngineFacade` method gives a recorder that appends
  `(name, args, kwargs)` to `calls` and returns None; the facade's attributes read as None; any
  other public name raises `AttributeError`. `query(argv)` returns `""` and
  `dispatch(argv, initial_run)` is recorded: the pair `variety.host.make_ipc_handler` calls.
- `build(profile, *, platform=None, scheduler=None, engine=None, slideshow=False)` → a rig
  with `app` (the running `QApplication`), `scheduler` (a started `QtScheduler`), `engine`,
  `platform` (`FakePlatform` rooted at `profile`; `lock_screen` False as
  `WindowsPlatform.capabilities()`, `slideshow` as passed), `port` (`QtUIPort`), `shell`
  (`Shell(engine, port, platform, scheduler, app)`), `profile` and `close()` (`shell.close()`,
  then `scheduler.stop(1)`). In a test `profile` is a folder under `tmp_path`. A
  collaborator passed in is used as given: the `Shell` applies the
  text factor in `__init__`, so a row sets the platform's factor, the scheduler and the
  engine's options before the build. A scheduler passed in is neither started nor stopped
  by the rig.
- `MODES`: three display modes (`id`, `title`, `description`), the first `os`, one `zoom`.
- `PrefsEngine(scheduler, options, modes)`: a `FakeEngine` with `running` True, `options`,
  `server_options` {} and `get_display_modes()` → the modes.
- `build_prefs(profile, *, conf="", modes=MODES, scheduler=None, slideshow=False,
  dialog=True, default_profile=False)` → the rig of `build` on a `PrefsEngine`, plus `conf`
  (`<profile>/variety.conf`, written with the text `conf` before the first `Options` read)
  and `prefs` (`shell.preferences()`, the Shell's dialog, unshown; None with
  `dialog=False`). It sets
  the process profile path to `profile`, as the default profile with
  `default_profile=True`. `close()` closes the shell (which destroys the dialog), stops a
  scheduler the rig started and puts the three profile globals back; a second `close()`
  does nothing. `Options.folders_provider` is the rig platform's `known_folders` from the
  build until `close()`, which puts the earlier object back. `fortune=False`
  is the platform's `fortune` capability, read by the dialog at its build.
  `lock_screen=False` is the platform's `lock_screen` capability. The
  engine's `get_actual_copyto_folder(option=None)` (upstream
  `VarietyWindow.py:1529`) gives `rig.copyto_default` (`<profile>/Copyto default`; the
  build does not make it) for `Default`, the normalized folder for another text, and reads
  `options.copyto_folder` with no argument.
- `SHELLS`: each `Shell` `build` returned (and so each of `build_prefs`), read and emptied by
  the autouse teardown of `tests/qt/conftest.py`.
No `WindowsPlatform` is built here.
"""

import types
import typing
from pathlib import Path

from variety.core.facade import EngineFacade

MEMBERS = frozenset(typing.get_protocol_members(EngineFacade))
ATTRIBUTES = frozenset(EngineFacade.__annotations__) & MEMBERS
ENGINE_EXTRAS = ("calls", "scheduler", "query", "dispatch")
# every `Shell` `build` made since the last teardown (`tests/qt/conftest.py`)
SHELLS = []


class FakeEngine:
    def __init__(self, scheduler=None):
        self.calls = []
        self.scheduler = scheduler

    def query(self, argv):
        return ""

    def dispatch(self, argv, initial_run):
        self.calls.append(("dispatch", (list(argv), initial_run), {}))

    def __getattr__(self, name):
        if name.startswith("_") or name not in MEMBERS:
            raise AttributeError(name)
        if name in ATTRIBUTES:
            return None

        def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))

        return record


def build(profile, *, platform=None, scheduler=None, engine=None, slideshow=False):
    from PySide6.QtWidgets import QApplication

    from variety.platform.fake import FakePlatform
    from variety.qt.scheduler import QtScheduler
    from variety.qt.shell import Shell
    from variety.qt.ui_port import QtUIPort

    profile = Path(profile)
    profile.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance()
    own_scheduler = scheduler is None
    if own_scheduler:
        scheduler = QtScheduler()
        scheduler.start()
    if engine is None:
        engine = FakeEngine(scheduler)
    if platform is None:
        platform = FakePlatform(str(profile))
        # The capabilities of `WindowsPlatform.capabilities()`
        platform.set_capabilities(lock_screen=False, slideshow=slideshow)
    port = QtUIPort(scheduler)
    shell = Shell(engine, port, platform, scheduler, app)
    SHELLS.append(shell)

    def close():
        shell.close()
        if own_scheduler:
            scheduler.stop(1)

    return types.SimpleNamespace(app=app, scheduler=scheduler, engine=engine, platform=platform,
                                 port=port, shell=shell, profile=profile, close=close)


def _mode(id_, title, description):
    return types.SimpleNamespace(id=id_, title=title, description=description)


MODES = (_mode("os", "Controlled by the OS", "The OS settings place the image."),
         _mode("zoom", "Zoom", "The image fills the screen; its edges are cut."),
         _mode("fit", "Fit", "The whole image shows; bars fill the rest."))
PROFILE_GLOBALS = ("__profile_path", "__default_path", "__profiles_root")


class PrefsEngine(FakeEngine):
    def __init__(self, scheduler, options, modes):
        super().__init__(scheduler)
        self.options = options
        self.running = True
        self.server_options = {}
        self._modes = list(modes)
        self._copyto_default = None

    def get_display_modes(self):
        return list(self._modes)

    def get_actual_copyto_folder(self, option=None):
        import os

        option = option or self.options.copyto_folder
        return self._copyto_default if option == "Default" else os.path.normpath(option)


def build_prefs(profile, *, conf="", modes=MODES, scheduler=None, slideshow=False,
                dialog=True, default_profile=False, fortune=False, lock_screen=False):
    import variety.profile as profile_module
    from variety.Options import Options
    from variety.platform.fake import FakePlatform

    profile = Path(profile)
    profile.mkdir(parents=True, exist_ok=True)
    before = [getattr(profile_module, name) for name in PROFILE_GLOBALS]
    text = profile.as_posix() + "/"
    profile_module.set_profile_path(text, default=text if default_profile else None)
    path = profile / "variety.conf"
    path.write_text(conf, encoding="utf-8")
    platform = FakePlatform(str(profile))
    platform.set_capabilities(lock_screen=lock_screen, slideshow=slideshow, fortune=fortune)
    provider = Options.folders_provider
    Options.folders_provider = platform.known_folders
    options = Options()
    options.read()
    own_scheduler = scheduler is None
    if own_scheduler:
        from variety.qt.scheduler import QtScheduler

        scheduler = QtScheduler()
        scheduler.start()
    engine = PrefsEngine(scheduler, options, modes)
    copyto = profile / "Copyto default"  # made by the test that needs the folder
    engine._copyto_default = str(copyto)
    rig = build(profile, platform=platform, scheduler=scheduler, engine=engine)
    rig.copyto_default = str(copyto)
    rig.conf = path
    rig.prefs = rig.shell.preferences() if dialog else None
    closed, close_rig = [], rig.close

    def close():
        if closed:
            return
        closed.append(True)
        close_rig()
        if own_scheduler:
            scheduler.stop(1)
        for name, value in zip(PROFILE_GLOBALS, before):
            setattr(profile_module, name, value)
        Options.folders_provider = provider

    rig.close = close
    return rig
