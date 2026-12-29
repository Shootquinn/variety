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

"""TP-01: the six thumbnail port members (`variety/qt/shell.py:323-339`;
`variety/core/ui_port.py:85-110`; upstream `variety/VarietyWindow.py:212-256`, `:787-822`;
`variety/ThumbsManager.py:334-357`, `:442-480`).

Interface this suite fixes, on the rig of `tests/qt/_builder.py`
with the facade members of `_thumbs.equip`:
- The thumbnail window is the `thumbs` window of `Shell._windows` (`_thumbs.window`): a
  `variety.qt.thumbs.window.ThumbsWindow` with `kind`, `position` (a name of
  `core.thumbs.POSITIONS`), `breadth` (the `thumbs_size` value in force), `model` (a
  `ThumbsModel`), `loader` (a `Loader` on the Shell's scheduler) and `view` (a `QListView`).
  A hide removes it from `_windows` and deletes it; a show builds a new one.
- `Shell.thumbs_toggle(kind)`: showing `kind` → hide; else show `kind`: `history` the files
  of `facade.used`, `downloads` the images under `facade.real_download_folder` newest
  first, `selector` the images of the enabled rows of the Preferences sources table (image
  rows first). The `ui.conf` of `facade.config_folder` gives position, size and limit.
  Each show and each hide calls `facade.update_indicator(auto_changed=False)` once.
- `Shell.thumbs_showing(kind)` → bool.
- `Shell.thumbs_add(kind, file, at_front)`, `thumbs_remove(file)`,
  `thumbs_mark_active(file, position)`, `thumbs_repaint()`.
Each member is called through `QtUIPort` on the GUI thread.
"""

import os

import pytest

from tests.qt import _thumbs


@pytest.fixture
def build(tmp_path):
    """`build(used=5, prefs=False, conf="")` → the builder's rig with `files` (the fixture
    images, also `engine.used`); each rig is closed at the end."""
    rigs = []

    def make(used=5, prefs=False, conf=""):
        from tests.qt import _builder

        profile = tmp_path / "profile"
        rig = (_builder.build_prefs(profile, conf=conf) if prefs
               else _builder.build(profile))
        rigs.append(rig)
        rig.files = _thumbs.images(tmp_path / "walls", used)
        _thumbs.equip(rig.engine, profile, used=rig.files)
        return rig

    yield make
    for rig in rigs:
        rig.close()


def _shown(rig, kind, count):
    """Wait for the window of `kind` with `count` rows; returns it."""
    def ready():
        win = _thumbs.window(rig.shell)
        return win is not None and win.kind == kind and win.model.rowCount() == count

    assert _thumbs.pump(rig.scheduler, ready), (
        kind, count, getattr(_thumbs.window(rig.shell), "kind", "no window"))
    return _thumbs.window(rig.shell)


def _hidden(rig):
    assert _thumbs.pump(rig.scheduler, lambda: _thumbs.window(rig.shell) is None)


def _showing(rig):
    return {kind: rig.shell.thumbs_showing(kind) for kind in _thumbs.KINDS}


def _tray_checks(rig):
    from variety.core.ui_port import TrayState

    rig.port.refresh_tray(TrayState(file=rig.files[0], icon="Light", has_downloaders=True,
                                    has_downloads=True))
    return {kind: rig.shell.tray.actions[kind].isChecked() for kind in _thumbs.KINDS}


def _downloads(rig, count=4):
    """`count` images in the download folder, image `i` older than image `i + 1`, and one
    text file; returns the images newest first."""
    folder = rig.engine.real_download_folder
    files = _thumbs.images(folder, count, prefix="dl")
    for i, file in enumerate(files):
        os.utime(file, (1_700_000_000 + 60 * i, 1_700_000_000 + 60 * i))
    with open(os.path.join(folder, "note.txt"), "w", encoding="utf-8") as f:
        f.write("no image")
    return list(reversed(files))


def _only(kind):
    return {k: k == kind for k in _thumbs.KINDS}


INDICATOR = ((), {"auto_changed": False})


@pytest.mark.parametrize("case", ["toggle_history", "toggle_downloads", "toggle_selector",
                                  "switch", "add_history_front", "add_history_reload",
                                  "add_downloads", "remove", "mark", "repaint", "not_showing"])
def test_tp01_port_members(case, build, tmp_path):
    """TP-01. [toggle_history] a toggle shows the files of `facade.used` in a
    window of kind `history`; `thumbs_showing` is True for that kind alone; after a tray
    refresh History is checked and the two others are not; one
    `update_indicator(auto_changed=False)`; a second toggle hides and deletes the window,
    with a second call and no check mark. [toggle_downloads] the images of the download
    folder newest first, no other file. [toggle_selector] the image row first, then the
    images of the enabled folder row; none of the disabled row. [switch] with History
    showing, a Downloads toggle leaves one window, of kind `downloads`; the History
    window is deleted. [add_history_front] the new file is row 0 and gets its pixmap.
    [add_history_reload] `at_front` False shows `facade.used` again. [add_downloads]
    Downloads showing: a new file is row 0; the same file again adds nothing; with
    History showing a downloads file adds nothing. [remove] the file's row is gone.
    [mark] a mark set with no window applies at the next show: by position for History,
    by file for Downloads; a later mark moves it. [repaint] a new window with the
    `ui.conf` values of that moment and the same kind and files. [not_showing] with no
    window `thumbs_add`, `thumbs_remove`, `thumbs_mark_active` and `thumbs_repaint` build
    none, call no `update_indicator` and raise nothing."""
    import shiboken6
    from PySide6.QtCore import Qt

    prefs = case == "toggle_selector"
    conf = ""
    if prefs:
        shown = _thumbs.images(tmp_path / "shown", 3, prefix="shown")
        dark = _thumbs.images(tmp_path / "dark", 2, prefix="dark")
        single = _thumbs.images(tmp_path / "single", 1, prefix="single")[0]
        rows = "src1 = True|folder|%s\nsrc2 = True|image|%s\nsrc3 = False|folder|%s\n"
        conf = "[sources]\n" + rows % (tmp_path / "shown", single, tmp_path / "dark")
    rig = build(prefs=prefs, conf=conf)
    port, engine, files = rig.port, rig.engine, rig.files
    new = _thumbs.images(tmp_path / "new", 1, prefix="new")[0]

    if case == "not_showing":
        port.thumbs_add("history", new, at_front=True)
        port.thumbs_add("history", new, at_front=False)
        port.thumbs_add("downloads", new)
        port.thumbs_remove(files[0])
        port.thumbs_mark_active(files[1], 1)
        port.thumbs_repaint()
        _thumbs.settle(rig.scheduler)
        assert _thumbs.window(rig.shell) is None
        assert _showing(rig) == _only(None)
        assert _thumbs.calls(engine, "update_indicator") == []
        return

    if case == "toggle_selector":
        port.thumbs_toggle("selector")
        win = _shown(rig, "selector", 4)
        got = win.model.files()
        assert got[0] == single and sorted(got[1:]) == sorted(shown), got
        assert not set(got) & set(dark)
        assert _showing(rig) == _only("selector")
        assert _thumbs.calls(engine, "update_indicator") == [INDICATOR]
        assert _tray_checks(rig) == _only("selector")  # the tray marks Selector checked
        port.thumbs_toggle("selector")
        _hidden(rig)
        assert _showing(rig) == _only(None)
        assert _tray_checks(rig) == _only(None)
        # The walk over the table's rows is a
        # member of `Sources`; `shell.py` holds no `_sources_of` and no `Options` name
        import ast
        from pathlib import Path

        import variety.qt.shell as shell_mod
        from variety.qt.preferences.sources import Sources

        tree = ast.parse(Path(shell_mod.__file__).read_text(encoding="utf-8"))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        names |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        names |= {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        names |= {a.asname or a.name for n in ast.walk(tree)
                  if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        assert not names & {"_sources_of", "Options", "SourceType"}, names & {
            "_sources_of", "Options", "SourceType"}
        assert "listing" in names
        part = rig.shell.preferences().sources
        images, folders, order = Sources.listing(part, part.state().enabled)
        assert images == [single] and str(tmp_path / "dark") not in folders, (images, folders)
        assert os.path.samefile(folders[0], tmp_path / "shown") and order == "shuffle"
        assert (images, folders, order) == rig.shell._selector_sources()
        return

    if case == "toggle_downloads":
        newest_first = _downloads(rig)
        port.thumbs_toggle("downloads")
        win = _shown(rig, "downloads", 4)
        assert win.model.files() == newest_first
        assert _showing(rig) == _only("downloads")
        assert _thumbs.calls(engine, "update_indicator") == [INDICATOR]
        assert _tray_checks(rig) == _only("downloads")
        return

    port.thumbs_toggle("history")
    win = _shown(rig, "history", 5)
    assert win.model.files() == files and win.loader is not None

    if case == "toggle_history":
        assert _showing(rig) == _only("history")
        assert _thumbs.calls(engine, "update_indicator") == [INDICATOR]
        assert _tray_checks(rig) == _only("history")
        port.thumbs_toggle("history")
        _hidden(rig)
        assert _thumbs.pump(rig.scheduler, lambda: not shiboken6.isValid(win))
        assert _showing(rig) == _only(None)
        assert _thumbs.calls(engine, "update_indicator") == [INDICATOR, INDICATOR]
        assert _tray_checks(rig) == _only(None)
    elif case == "switch":
        newest_first = _downloads(rig, 3)
        port.thumbs_toggle("downloads")
        second = _shown(rig, "downloads", 3)
        assert second is not win and second.model.files() == newest_first
        assert _thumbs.pump(rig.scheduler, lambda: not shiboken6.isValid(win))
        assert _showing(rig) == _only("downloads")
        tops = [w for w in rig.app.topLevelWidgets() if type(w).__name__ == "ThumbsWindow"]
        assert tops == [second], tops
    elif case == "add_history_front":
        port.thumbs_add("history", new, at_front=True)
        assert _shown(rig, "history", 6) is win
        assert win.model.files() == [new] + files

        def loaded():
            index = win.model.index(0, 0)
            return not win.model.data(index, Qt.ItemDataRole.DecorationRole).isNull()

        assert _thumbs.pump(rig.scheduler, loaded)
    elif case == "add_history_reload":
        engine.used = files[2:] + [new]
        port.thumbs_add("history", new, at_front=False)
        assert _thumbs.pump(rig.scheduler, lambda: (
            _thumbs.window(rig.shell) is not None
            and _thumbs.window(rig.shell).model.files() == engine.used))
        assert _showing(rig) == _only("history")
        # Each reload builds a window on the Shell's pool
        import variety.qt.shell as shell_mod

        pools = [_thumbs.window(rig.shell).loader.pool]
        for i in range(2):
            more = _thumbs.images(tmp_path / ("more%d" % i), 1, prefix="more%d" % i)[0]
            before = _thumbs.window(rig.shell)
            engine.used = engine.used + [more]
            port.thumbs_add("history", more, at_front=False)
            assert _thumbs.pump(rig.scheduler, lambda: (
                _thumbs.window(rig.shell) not in (None, before)
                and _thumbs.window(rig.shell).model.files() == engine.used))
            pools.append(_thumbs.window(rig.shell).loader.pool)
        assert all(pool is rig.shell.pool for pool in pools) and len(pools) == 3
        assert rig.shell.pool.maxThreadCount() == shell_mod.THUMBS_THREADS == 4
    elif case == "add_downloads":
        port.thumbs_add("downloads", new)
        _thumbs.settle(rig.scheduler)
        assert _thumbs.window(rig.shell).model.files() == files  # History is showing
        newest_first = _downloads(rig, 3)
        port.thumbs_toggle("downloads")
        second = _shown(rig, "downloads", 3)
        port.thumbs_add("downloads", new)
        assert _thumbs.pump(rig.scheduler, lambda: second.model.rowCount() == 4)
        assert second.model.files() == [new] + newest_first
        port.thumbs_add("downloads", new)
        _thumbs.settle(rig.scheduler)
        assert second.model.files() == [new] + newest_first
        # A Downloads window over an empty folder is
        # unshown; the first downloaded file shows it. Known-bad `add_no_show`.
        port.thumbs_toggle("downloads")
        _hidden(rig)
        # `Loader.stop()` waits for nothing; a decode still running on the Shell pool
        # holds its file open, and the remove below raised WinError 32 in 4 of 20 isolated
        # runs. The node joins the pool before it empties the folder.
        assert rig.shell.pool.waitForDone(10000)
        for name in os.listdir(engine.real_download_folder):
            os.remove(os.path.join(engine.real_download_folder, name))
        port.thumbs_toggle("downloads")
        empty = _shown(rig, "downloads", 0)
        _thumbs.settle(rig.scheduler)
        assert empty.isVisible() is False and empty.model.files() == []
        port.thumbs_add("downloads", new)
        assert _thumbs.window(rig.shell) is empty and empty.model.files() == [new]
        assert empty.isVisible() is True
    elif case == "remove":
        port.thumbs_remove(files[2])

        def removed():
            current = _thumbs.window(rig.shell)
            return current is not None and current.model.files() == files[:2] + files[3:]

        assert _thumbs.pump(rig.scheduler, removed)
        assert _showing(rig) == _only("history")
    elif case == "mark":
        port.thumbs_toggle("history")
        _hidden(rig)
        port.thumbs_mark_active(files[3], 1)
        port.thumbs_toggle("history")
        win = _shown(rig, "history", 5)
        assert win.model.active_row() == 1
        port.thumbs_mark_active(files[0], 4)
        assert win.model.active_row() == 4
        newest_first = _downloads(rig, 3)
        port.thumbs_mark_active(newest_first[2], 0)
        port.thumbs_toggle("downloads")
        second = _shown(rig, "downloads", 3)
        assert second.model.active_row() == 2
    else:
        assert case == "repaint"
        assert (win.position, win.breadth) == ("bottom", 120)
        _thumbs.write_ui_conf(rig.profile, "top", 180, 3)
        port.thumbs_repaint()

        def repainted():
            current = _thumbs.window(rig.shell)
            return current is not None and current is not win and current.model.rowCount() == 3

        assert _thumbs.pump(rig.scheduler, repainted)
        second = _thumbs.window(rig.shell)
        assert (second.kind, second.position, second.breadth) == ("history", "top", 180)
        assert second.model.files() == files[:3]
        assert _showing(rig) == _only("history")
