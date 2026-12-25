"""TC-01: the thumbnail context menu (TP-8.3 `[8.3b]`, third point `b2`; standard part F;
upstream `variety/ThumbsManager.py:76-275`, `:284-303`; favorites rule
`variety/qt/tray.py:276-301`; C15, [Q-10]).

Interface this suite fixes (DECLARED, red stage S12), added to the ones of
`tests/qt/test_thumbs_port.py` and `tests/qt/test_thumbs_window.py`:
- `ThumbsWindow.context_menu(file)` → the unshown `QMenu` of `variety.qt.thumbs.menu
  .build_menu` for that file. Each entry's `objectName()` is its id in
  `tests/qt/thumbs_menu_spec.json`; a plain `&` in a base name is doubled in the text.
- The metadata is read through `variety.Util.Util.read_metadata`, the rating through
  `Util.get_rating`, the write test through `os.access`, each at the build of the menu.
- The origin entry calls `Shell.open_url(url)`. The focus entry calls
  `Shell.show_preferences(file=file)`. The trash entry calls `facade.move_to_trash(file)`;
  no file under `variety/qt/**` calls a `trash` attribute.
- One function under `variety/qt/**` builds the rating entries; the tray's rating menu and
  the context menu's rating submenu come from it.
"""

import ast
import os
from pathlib import Path

import pytest

from tests.qt import _thumbs

QT = Path(__file__).resolve().parents[2] / "variety" / "qt"
LONG_NAME = "A source with a name of sixty characters, counted, 0123456789"
CASES = ["entries", "position", "size", "limit", "open_file", "open_folder", "origin", "rating",
         "favorites", "trash", "focus", "close", "escape_amp"]


@pytest.fixture
def build(tmp_path):
    """`build(count=5, ui=None, prefs=False, conf="")` → the builder's rig with History
    files `rig.files`; each rig is closed at the end."""
    rigs = []

    def make(count=5, ui=None, prefs=False, conf=""):
        from tests.qt import _builder

        profile = tmp_path / "profile"
        if ui is not None:
            _thumbs.write_ui_conf(profile, *ui)
        rig = (_builder.build_prefs(profile, conf=conf) if prefs
               else _builder.build(profile))
        rigs.append(rig)
        rig.files = _thumbs.images(tmp_path / "walls", count)
        _thumbs.equip(rig.engine, profile, used=rig.files)
        return rig

    yield make
    for rig in rigs:
        rig.close()


def _history(rig, count=None):
    count = len(rig.files) if count is None else count
    if not rig.shell.thumbs_showing("history"):
        rig.shell.thumbs_toggle("history")

    def ready():
        win = _thumbs.window(rig.shell)
        return win is not None and win.model.rowCount() == count

    assert _thumbs.pump(rig.scheduler, ready), count
    return _thumbs.window(rig.shell)


def _calls_named(attribute):
    """`file:line` of each call of an attribute named `attribute` under `variety/qt/**`."""
    out = []
    for path in sorted(QT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        out += ["%s:%d" % (path.relative_to(QT).as_posix(), n.lineno) for n in ast.walk(tree)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == attribute]
    return out


def _gettext_sites(text):
    """`file:line` of each `_("<text>")` call under `variety/qt/**`."""
    out = []
    for path in sorted(QT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        out += ["%s:%d" % (path.relative_to(QT).as_posix(), n.lineno) for n in ast.walk(tree)
                if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_" and n.args
                and isinstance(n.args[0], ast.Constant) and n.args[0].value == text]
    return out


def _rows(menu):
    return [(a.text(), a.isSeparator(), a.isChecked(), a.isEnabled()) for a in menu.actions()]


@pytest.mark.parametrize("case", CASES)
def test_tc01_context_menu(case, build, tmp_path, monkeypatch):
    """TC-01 (RED-B). [entries] for a file with metadata and the operation `both`, the
    unshown menu's entries (labels, separators, submenus, in order) equal the spec, and
    the ids in order equal the spec's. [position], [size], [limit] with `ui.conf` top,
    180, 10: the one checked entry of each option submenu is that value; a pick writes
    the key and repaints (a new window with the value; `Unlimited` shows the 12 files).
    [open_file], [open_folder] one facade call with the file. [origin] `Fetched: Show
    Origin` for a name holding `Fetched`, `View at <name>`, the cut at 50 characters plus
    `...`; no entry without metadata or without `sourceName`; a pick gives the URL to the
    replaced `Platform.open_url`. [rating] the submenu's rows equal the tray's rating menu
    for the same file (rating 3: `★★★` checked and disabled); one `_("Rejected")` site
    under `variety/qt/**`; the entry is disabled for a file `os.access` reports
    unwritable. [favorites] the copy and move entries for `copy`, `move`, `both`,
    `favorite` and None by the tray's rule; a move calls `move_to_favorites(file)` and
    removes the row. [trash] one `move_to_trash(file)` on the fake engine, the file still
    on disk, and no `trash` attribute call under `variety/qt/**`. [focus] disabled when
    `get_source` gives None; else a pick shows Preferences with the source's row
    selected. [close] a pick hides the window with force. [escape_amp] a base name
    `a&b.png` shows as written (`&&` in the text); `a_b.png` is unchanged."""
    from variety.Util import Util

    metadata = {}
    monkeypatch.setattr(Util, "read_metadata", staticmethod(lambda file: metadata.get(file)))
    monkeypatch.setattr(Util, "get_rating", staticmethod(lambda file: 3))

    if case == "focus":
        folder = tmp_path / "walls"
        rig = build(prefs=True, conf="[sources]\nsrc1 = True|folder|%s\n" % folder)
        win, file = _history(rig), rig.files[1]
        assert _thumbs.action(win.context_menu(file), "focus").isEnabled() is False
        rig.engine.sources[file] = [True, "folder", str(folder)]
        focus = _thumbs.action(win.context_menu(file), "focus")
        assert focus.isEnabled() is True
        focus.trigger()
        assert _thumbs.pump(rig.scheduler, rig.prefs.isVisible)
        rows = [tuple(row) for row in rig.prefs.sources.model.rows]
        want = [i for i, row in enumerate(rows) if row[1:] == ("folder", str(folder))]
        selected = sorted(i.row() for i in rig.prefs.sources.view.selectionModel().selectedRows())
        assert len(want) == 1 and selected == want, (selected, want)
        return

    if case in ("position", "size", "limit"):
        rig = build(count=12, ui=("top", 180, 10))
        win, file = _history(rig, 10), rig.files[0]
        menu = win.context_menu(file)
        assert _thumbs.checked(menu, "position") == ["Top"]
        assert _thumbs.checked(menu, "size") == ["180"]
        assert _thumbs.checked(menu, "limit") == ["10"]
        pick, key, value, rows = {"position": ("position_left", "thumbs_position", "left", 10),
                                  "size": ("size_60", "thumbs_size", "60", 10),
                                  "limit": ("limit_Unlimited", "thumbs_limit", "Unlimited",
                                            12)}[case]
        _thumbs.action(menu, pick).trigger()

        def repainted():
            current = _thumbs.window(rig.shell)
            return (current is not None and current is not win
                    and current.model.rowCount() == rows)

        assert _thumbs.pump(rig.scheduler, repainted)
        from configobj import ConfigObj

        conf = ConfigObj(str(rig.profile / "ui.conf"))
        assert conf[key] == value, dict(conf)
        second = _thumbs.window(rig.shell)
        assert (second.position, second.breadth) == (
            "left" if case == "position" else "top", 60 if case == "size" else 180)
        assert _thumbs.checked(second.context_menu(file), case) == [
            {"position": "Left", "size": "60", "limit": "Unlimited"}[case]]
        return

    rig = build()
    engine, file = rig.engine, rig.files[1]
    if case == "escape_amp":
        amp = str(tmp_path / "walls" / "a&b.png")
        under = str(tmp_path / "walls" / "a_b.png")
        os.replace(rig.files[0], amp)
        os.replace(rig.files[2], under)
        engine.used = [amp, file, under]
        win = _history(rig, 3)
        text = _thumbs.action(win.context_menu(amp), "open_file").text()
        assert text == "a&&b.png", text
        assert _thumbs.action(win.context_menu(under), "open_file").text() == "a_b.png"
        return
    win = _history(rig)

    if case == "entries":
        metadata[file] = {"sourceURL": "https://example.org/a", "sourceName": "Fixture Source"}
        engine.favs[file] = "both"
        menu = win.context_menu(file)
        assert menu.isVisible() is False
        want = _thumbs.expected(_thumbs.spec(), file, origin="Fixture Source")
        want = [row if row[1] != "Move to &Favorites" else (row[0], "Move to Favorites", row[2])
                for row in want]  # `both`: the tray's rule drops the mnemonic (`tray.py:288`)
        diffs = _thumbs.compare(want, _thumbs.walk(menu))
        assert diffs == [], diffs
        ids = [a.objectName() or None for a in _thumbs.actions(menu)]
        assert ids == [e["id"] for e in _thumbs.spec()["entries"]], ids
    elif case in ("open_file", "open_folder"):
        _thumbs.action(win.context_menu(file), case).trigger()
        assert _thumbs.calls(engine, case) == [((file,), {})]
    elif case == "origin":
        opened = []
        monkeypatch.setattr(rig.platform, "open_url", opened.append)
        assert "show_origin" not in [a.objectName() for a in
                                     _thumbs.actions(win.context_menu(file))]
        metadata[file] = {"sourceURL": "https://example.org/a"}
        assert "show_origin" not in [a.objectName() for a in
                                     _thumbs.actions(win.context_menu(file))]
        for name, label in (("Fetched from a site", "Fetched: Show Origin"),
                            ("Fixture Source", "View at Fixture Source"),
                            (LONG_NAME, ("View at " + LONG_NAME)[:50] + "...")):
            metadata[file] = {"sourceURL": "https://example.org/" + name[:3],
                              "sourceName": name}
            origin = _thumbs.action(win.context_menu(file), "show_origin")
            assert origin.text() == label and len(label) <= 53, origin.text()
            origin.trigger()
        assert opened == ["https://example.org/Fet", "https://example.org/Fix",
                          "https://example.org/A s"]
    elif case == "rating":
        from variety.core.ui_port import TrayState

        rig.port.refresh_tray(TrayState(file=file, icon="Light", deleteable=True))
        tray_rows = _rows(rig.shell.tray.rating_menu)
        rating = _thumbs.action(win.context_menu(file), "rating")
        assert rating.isEnabled() is True
        assert _rows(rating.menu()) == tray_rows
        assert [row[0] for row in tray_rows] == _thumbs.STARS + ["", "Unrated", "Rejected"]
        assert [row[0] for row in tray_rows if row[2]] == ["★★★"]
        assert [row[0] for row in tray_rows if not row[3] and not row[1]] == ["★★★"]
        assert len(_gettext_sites("Rejected")) == 1, _gettext_sites("Rejected")
        access = os.access
        monkeypatch.setattr(os, "access", lambda path, mode, **kw: (
            False if (str(path), mode) == (file, os.W_OK) else access(path, mode, **kw)))
        assert _thumbs.action(win.context_menu(file), "rating").isEnabled() is False
    elif case == "favorites":
        want = {"copy": (("Copy to &Favorites", True, True), (None, False, None)),
                "move": ((None, False, None), ("Move to &Favorites", True, True)),
                "both": (("Copy to &Favorites", True, True), ("Move to Favorites", True, True)),
                "favorite": (("Already in Favorites", True, False), (None, False, None)),
                None: ((None, False, None), (None, False, None))}
        for operation, rows in want.items():
            engine.favs[file] = operation
            menu = win.context_menu(file)
            for name, (text, visible, enabled) in zip(("copy_to_favorites",
                                                       "move_to_favorites"), rows):
                entry = _thumbs.action(menu, name)
                assert entry.isVisible() is visible, (operation, name)
                if visible:
                    assert (entry.text(), entry.isEnabled()) == (text, enabled), (operation,
                                                                                  name)
        assert _thumbs.calls(engine, "determine_favorites_operation")[-1] == ((file,), {})
        engine.favs[file] = "copy"
        _thumbs.action(win.context_menu(file), "copy_to_favorites").trigger()
        assert _thumbs.calls(engine, "copy_to_favorites") == [((file,), {})]
        assert win.model.rowCount() == 5
        engine.favs[file] = "move"
        _thumbs.action(win.context_menu(file), "move_to_favorites").trigger()
        assert _thumbs.calls(engine, "move_to_favorites") == [((file,), {})]

        def removed():
            current = _thumbs.window(rig.shell)
            return current is not None and file not in current.model.files()

        assert _thumbs.pump(rig.scheduler, removed)
    elif case == "trash":
        _thumbs.action(win.context_menu(file), "trash").trigger()
        assert _thumbs.calls(engine, "move_to_trash") == [((file,), {})]
        assert os.path.isfile(file)
        assert _calls_named("trash") == []
        assert _calls_named("move_to_trash") != []
    else:
        assert case == "close"
        _thumbs.action(win.context_menu(file), "close").trigger()
        assert _thumbs.pump(rig.scheduler, lambda: _thumbs.window(rig.shell) is None)
        assert rig.shell.thumbs_showing("history") is False
