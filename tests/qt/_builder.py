"""The `tests/qt` builder (TP-7.1a BL-01; W2-SE1 N-4; phase 3 plan harness rule 17).

The one fake engine and the one rig for every row that builds a `Shell`, and for
`scripts/qt/capture_screens.py`.
- `ENGINE_EXTRAS`: the public names of `FakeEngine` that are no `EngineFacade` member.
- `FakeEngine(scheduler=None)`: reading an `EngineFacade` method gives a recorder that appends
  `(name, args, kwargs)` to `calls` and returns None; the facade's attributes read as None; any
  other public name raises `AttributeError` (S16r F-1 e). `query(argv)` returns `""` and
  `dispatch(argv, initial_run)` is recorded: the pair `variety.host.make_ipc_handler` calls.
- `build(profile, *, platform=None, scheduler=None, engine=None, slideshow=False)` → a rig
  with `app` (the running `QApplication`), `scheduler` (a started `QtScheduler`), `engine`,
  `platform` (`FakePlatform` rooted at `profile`; `lock_screen` False as
  `WindowsPlatform.capabilities()`, `slideshow` as passed), `port` (`QtUIPort`), `shell`
  (`Shell(engine, port, platform, scheduler, app)`), `profile` and `close()` (`shell.close()`,
  then `scheduler.stop(1)`). In a test `profile` is a folder under `tmp_path`. From `[7.1e]`
  (rule 17; W2-SE1 F-12) a collaborator passed in is used as given: the `Shell` applies the
  text factor in `__init__`, so a row sets the platform's factor, the scheduler and the
  engine's options before the build. A scheduler passed in is neither started nor stopped
  by the rig.
No `WindowsPlatform` is built here.
"""

import types
import typing
from pathlib import Path

from variety.core.facade import EngineFacade

MEMBERS = frozenset(typing.get_protocol_members(EngineFacade))
ATTRIBUTES = frozenset(EngineFacade.__annotations__) & MEMBERS
ENGINE_EXTRAS = ("calls", "scheduler", "query", "dispatch")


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
        # S6 FIX-4 (C-17): the capabilities of `WindowsPlatform.capabilities()`
        platform.set_capabilities(lock_screen=False, slideshow=slideshow)
    port = QtUIPort(scheduler)
    shell = Shell(engine, port, platform, scheduler, app)

    def close():
        shell.close()
        if own_scheduler:
            scheduler.stop(1)

    return types.SimpleNamespace(app=app, scheduler=scheduler, engine=engine, platform=platform,
                                 port=port, shell=shell, profile=profile, close=close)
