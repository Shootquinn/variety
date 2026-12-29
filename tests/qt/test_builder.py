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

"""BL-01: the `tests/qt` builder (`scripts/qt/capture_screens.py` `FakeEngine`;
`variety/core/facade.py` `EngineFacade`).

Interface this suite fixes, module `tests/qt/_builder.py`:
- `ENGINE_EXTRAS`: the names `FakeEngine` exposes that are no `EngineFacade` member; it holds
  `calls`, `scheduler`, `query` and `dispatch` (the pair `host.make_ipc_handler` calls).
- `FakeEngine(scheduler=None)`: reading an `EngineFacade` method gives a recorder that appends
  `(name, args, kwargs)` to `calls` and returns None; the 10 facade attributes read without a
  raise; any other public name raises `AttributeError`.
- `build(profile, *, slideshow=False)` → a rig with `app` (the running `QApplication`),
  `scheduler` (a started `QtScheduler`), `engine` (`FakeEngine`), `platform`
  (`variety.platform.fake.FakePlatform` on `profile`, `slideshow` as its capability), `port`
  (`QtUIPort`), `shell` (`Shell(engine, port, platform, scheduler, app)`) and `close()`
  (`shell.close()`, then `scheduler.stop(1)`). `profile` is a folder under `tmp_path`.
- `scripts/qt/capture_screens.py` imports this module and defines no `FakeEngine`.
"""

import ast
import typing
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "qt" / "capture_screens.py"
BUILDER = "tests.qt._builder"


def _builder_use(source):
    """(lines of a `class FakeEngine`, lines of an import of the builder) in `source`."""
    classes, imports = [], []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ClassDef) and node.name == "FakeEngine":
            classes.append(node.lineno)
        elif isinstance(node, ast.Import):
            if any(a.name == BUILDER for a in node.names):
                imports.append(node.lineno)
        elif isinstance(node, ast.ImportFrom):
            if node.module == BUILDER or (node.module == "tests.qt"
                                          and any(a.name == "_builder" for a in node.names)):
                imports.append(node.lineno)
    return classes, imports


def test_bl01_facade():
    """BL-01 [facade]: every public attribute of the builder's engine is an `EngineFacade`
    member or a name in `ENGINE_EXTRAS`; every facade member reads without a raise; a facade
    method call is recorded; a name outside both sets raises `AttributeError`."""
    from tests.qt import _builder
    from variety.core.facade import EngineFacade

    members = set(typing.get_protocol_members(EngineFacade))
    extras = set(_builder.ENGINE_EXTRAS)
    assert {"calls", "scheduler", "query", "dispatch"} <= extras, sorted(extras)
    assert extras.isdisjoint(members), sorted(extras & members)
    engine = _builder.FakeEngine()
    public = {name for name in dir(engine) if not name.startswith("_")}
    assert public <= members | extras, sorted(public - members - extras)
    for name in sorted(members | extras):
        getattr(engine, name)
    assert engine.next_wallpaper(manual=True) is None
    assert engine.calls == [("next_wallpaper", (), {"manual": True})], engine.calls
    with pytest.raises(AttributeError):
        engine.not_a_facade_member


def test_bl01_capture_uses():
    """BL-01 [capture_uses]: controls first (a planted `class FakeEngine` → 1 class line; each
    import form of the builder → 1 import line). Then `scripts/qt/capture_screens.py` defines
    no `FakeEngine` and imports the builder."""
    assert _builder_use("class FakeEngine:\n    pass\n") == ([1], [])
    assert _builder_use("from tests.qt import _builder\n") == ([], [1])
    assert _builder_use("from tests.qt._builder import FakeEngine\n") == ([], [1])
    assert _builder_use("import tests.qt._builder\n") == ([], [1])
    classes, imports = _builder_use(SCRIPT.read_text(encoding="utf-8"))
    assert classes == [], "capture_screens.py defines FakeEngine at line %r" % classes
    assert imports, "capture_screens.py does not import %s" % BUILDER


# ---- BL-02 ---------------------------------------------------------------------------------------
# The builder extension (full text in `tests/qt/_prefs.py`):
# `MODES`, `PrefsEngine`, `build_prefs(profile, *, conf="", modes=MODES, scheduler=None,
# slideshow=False, dialog=True, default_profile=False)`. [profile] builds no dialog;
# [child] builds the dialog in a child process.

CHILD = CLONE / "tests" / "_harness" / "child.py"
BL02_DRIVER = """
import sys
from pathlib import Path
from PySide6.QtCore import SIGNAL
from PySide6.QtWidgets import QApplication, QTabWidget
app = QApplication(["bl02"])
from tests.qt import _builder
rig = _builder.build_prefs(Path(sys.argv[1]))
notebook = rig.prefs.findChild(QTabWidget, "notebook")
print("BL02 platform %s pages %d conf %s" % (app.platformName(), notebook.count(), rig.conf))
print("BL02 options %s" % rig.prefs.binder.options.configfile)
rig.shell.show_preferences()
tops = [w for w in app.topLevelWidgets() if w.objectName() == "preferences_variety_dialog"]
print("BL02 shell dialog %s tops %d receivers %d" % (
    rig.shell._windows.get("preferences") is rig.prefs, len(tops),
    rig.prefs.receivers(SIGNAL("link_activated(QString)"))))
rig.close()
print("BL02 closed")
"""


def _bl02_child(tmp_path):
    import os
    import subprocess
    import sys

    profile = tmp_path / "child profile"
    env = dict(os.environ, VARIETY_PLATFORM="fake")
    env.pop("VARIETY_TEST_LIFT", None)
    r = subprocess.run([sys.executable, str(CHILD), "-c", BL02_DRIVER, str(profile)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(CLONE), env=env, timeout=90)
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr[-3000:])
    conf = profile / "variety.conf"
    assert "BL02 platform offscreen pages 10 conf %s" % conf in r.stdout, r.stdout
    assert "BL02 options " in r.stdout and "BL02 closed" in r.stdout, r.stdout
    assert "BL02 shell dialog True tops 1 receivers 1" in r.stdout, r.stdout
    named = r.stdout.split("BL02 options ", 1)[1].splitlines()[0]
    assert os.path.normcase(os.path.normpath(named)) == os.path.normcase(str(conf)), named
    assert conf.is_file()


@pytest.mark.timeout(120)
@pytest.mark.parametrize("case", ["profile", "child"])
def test_bl02_preferences_builder(case, tmp_path):
    """BL-02 [profile] `build_prefs(<tmp_path>/profile, dialog=False)`: `prefs` is
    None; `conf` is `<tmp_path>/profile/variety.conf`; the engine's `Options` and a new
    `Options()` read that file; the platform is a `FakePlatform` rooted at the profile;
    the engine is `running`, gives three display modes, the first `os`, and records
    `reload_config`; the path is outside the host roots the profile guard protects while
    `%LOCALAPPDATA%\\variety\\variety.conf` is inside, and the hook is installed; after
    `close()` the three profile globals are the ones from before the build and a second
    `close()` does nothing; inside the rig `Options.folders_provider` is the rig platform's
    `known_folders`, and after `close()` it is the object from before the build. [child] a `child.py` child builds the dialog offscreen from
    `build_prefs`, prints its 10 pages and its `Options` path under `tmp_path`; `rig.prefs`
    is the `preferences` window of `Shell._windows`, `show_preferences()` leaves one
    Preferences top-level and its `link_activated` has one receiver;
    it closes and exits 0."""
    import importlib
    import os

    if case == "child":
        _bl02_child(tmp_path)
        return
    importlib.import_module("variety.qt.preferences.bindings")
    import variety.profile as profile_module
    from tests._harness import hostroots
    from tests.qt import _builder
    from variety.Options import Options
    from variety.platform.fake import FakePlatform

    names = ("__profile_path", "__default_path", "__profiles_root")
    before = [getattr(profile_module, name) for name in names]
    profile = tmp_path / "profile"
    provider = Options.folders_provider
    rig = _builder.build_prefs(profile, dialog=False)
    try:
        def same(path):
            return os.path.normcase(os.path.normpath(str(path)))

        assert provider is not None, "no fixture plays the host here"
        assert Options.folders_provider == rig.platform.known_folders, Options.folders_provider
        assert rig.prefs is None
        assert same(rig.conf) == same(profile / "variety.conf") and rig.conf.is_file()
        for options in (rig.engine.options, Options()):
            assert same(options.configfile) == same(rig.conf), options.configfile
        assert isinstance(rig.platform, FakePlatform) and same(rig.platform.root) == same(profile)
        assert rig.engine.running is True and rig.engine.server_options == {}
        modes = rig.engine.get_display_modes()
        assert [m.id for m in modes][:1] == ["os"] and len(modes) == 3, modes
        assert all(m.title and m.description for m in modes), modes
        assert modes == list(_builder.MODES)
        rig.engine.reload_config()
        assert ("reload_config", (), {}) in rig.engine.calls
        assert hostroots.under_roots(str(rig.conf)) is False
        host = os.path.join(os.environ["LOCALAPPDATA"], "variety", "variety.conf")
        assert hostroots.under_roots(host) is True
        assert hostroots._state["hook"] is True
    finally:
        rig.close()
    assert [getattr(profile_module, name) for name in names] == before
    assert Options.folders_provider is provider, Options.folders_provider
    rig.close()
    assert [getattr(profile_module, name) for name in names] == before
    assert Options.folders_provider is provider, Options.folders_provider
