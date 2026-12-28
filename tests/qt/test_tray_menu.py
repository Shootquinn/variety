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

"""TM-01..TM-06: the tray menu (upstream `variety/indicator.py` `create_menu`
`:59-312`, `left_click_event` `:323-331`, `set_icon` `:369-407`; `VarietyWindow.py:695-722`
`update_favorites_menuitems`, `:724-919` `update_indicator`, `:2570-2586` `update_indicator_icon`
at `07dab4c`; `variety/core/ui_port.py:19-48` `TrayState`).

Interface this suite fixes: `variety.qt.tray.Tray(facade, platform, scheduler, icon, shell)`
is built on the GUI thread by the `Shell` (the rig is the one of `tests/qt/_builder.py`).
It takes the Shell's tray icon as
`Tray.icon` and sets `Tray.menu` (a `QMenu`) as its context menu;
`QtUIPort.refresh_tray(state)` reaches `Tray.refresh(state)` through the Shell.
`Tray.actions` maps each spec
`id` (the upstream `Indicator` attribute) to its `QAction`; submenu entries map to the
`QAction` of the submenu. `Tray.icon_path` is the file of the last icon set: the bundled
`.svg` of a name, a user file as given. The slideshow
entries exist when `platform.capabilities().slideshow`. Actions call `EngineFacade`
members on `facade` (`manual=True` where upstream passed a widget). `activated`
with reason `Trigger` calls `Tray.menu.popup(<pos>)`.

The spec is `tests/qt/indicator_menu_spec.json` (written from `indicator.py`, `source` =
the line of each item's constructor).
"""

import ast
import dataclasses
import json
import shutil
from pathlib import Path

import pytest

from tests._harness import upstream_text
from tests.qt._util import spin

CLONE = Path(__file__).resolve().parents[2]
SPEC = Path(__file__).resolve().parent / "indicator_menu_spec.json"
INDICATOR = "variety/indicator.py"   # read at the tag through `upstream_text`
MEDIA = CLONE / "variety" / "data" / "media"
TARGET_PATH = {"menu": (), "image_menu": ("&Image",), "quotes_menu": ("&Quote",)}


def _spec():
    return json.loads(SPEC.read_text(encoding="utf-8"))


def _expected(spec, slideshow=False):
    """(path, label, kind) per spec entry in order; `when` entries only with the capability on."""
    return [(tuple(e["path"]), e["label"], e["kind"]) for e in spec["entries"]
            if not e.get("when") or (e["when"] == "slideshow" and slideshow)]


def _walk(menu, path=()):
    """(path, label, kind) per `QAction` of `menu` in order; a submenu is followed by its items."""
    out = []
    for a in menu.actions():
        if a.isSeparator():
            out.append((path, "", "separator"))
        elif a.menu() is not None:
            out.append((path, a.text(), "submenu"))
            out.extend(_walk(a.menu(), path + (a.text(),)))
        else:
            out.append((path, a.text(), "check" if a.isCheckable() else "action"))
    return out


def _compare(want, got):
    """[] when equal; else one line per difference, naming the label."""
    if want == got:
        return []
    diffs = ["missing: %r %r (%s)" % (p, l, k) for p, l, k in want if (p, l, k) not in got]
    diffs += ["extra: %r %r (%s)" % (p, l, k) for p, l, k in got if (p, l, k) not in want]
    return diffs or ["order differs"]


@pytest.fixture
def rig(tmp_path):
    """(tray, port, engine) of the builder's rig (`tests/qt/_builder.py`: the `Shell`'s `Tray`,
    a `QtUIPort` on a started `QtScheduler`, the `FakeEngine` recorder); slideshow capability
    off."""
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r.shell.tray, r.port, r.engine
    r.close()


# ---- TM-01, TM-02 (a1) ------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["zero", "built", "missing_action"])
def test_tm01_menu_equals_spec(case, rig):
    """TM-01 [zero] the spec against itself through `_compare` → equal; [built] built menu ==
    spec; [missing_action] (known-bad) one `QAction` removed from the built menu → a difference
    naming its label. [built] also: the scroll tip is built and hidden (Qt delivers no wheel
    events to a Windows tray icon)."""
    tray, _port, _engine = rig
    want = _expected(_spec())
    if case == "zero":
        assert _compare(want, list(want)) == []
        return
    if case == "missing_action":
        tray.menu.removeAction(tray.actions["about"])
    diffs = _compare(want, _walk(tray.menu))
    if case == "built":
        assert diffs == [], diffs
        assert not tray.actions["scroll_tip"].isVisible()  # no wheel events on a tray icon
    else:
        assert any("'About'" in d and d.startswith("missing") for d in diffs), diffs


def _create_menu_items():
    """From the AST of `indicator.py` `create_menu`: (target, label, kind, line, when) per
    append in source order; `label` with GTK `_` mapped to Qt `&`."""
    tree = ast.parse(upstream_text.text(INDICATOR))
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "create_menu")
    made, submenus, out = {}, set(), []

    def item(call):
        """(label, kind, line) for a `Gtk.*MenuItem` constructor call, else None."""
        f = call.func
        if isinstance(f, ast.Attribute) and f.attr == "new" and isinstance(f.value, ast.Attribute) \
                and f.value.attr == "SeparatorMenuItem":
            return "", "separator", call.lineno
        if isinstance(f, ast.Attribute) and f.attr in ("MenuItem", "CheckMenuItem"):
            label = ""
            if call.args:
                arg = call.args[0]
                if isinstance(arg, ast.Call):  # _("...")
                    arg = arg.args[0]
                label = arg.value
            return (label.replace("_", "&"), "check" if f.attr == "CheckMenuItem" else "action",
                    call.lineno)
        return None

    def visit(body, when):
        for st in body:
            if isinstance(st, ast.If):
                cond = ast.unparse(st.test)
                visit(st.body, "slideshow" if "check_variety_slideshow_present" in cond else when)
                continue
            if isinstance(st, ast.Assign) and isinstance(st.value, ast.Call):
                it = item(st.value)
                if it:
                    made[ast.unparse(st.targets[0])] = it
                continue
            if not (isinstance(st, ast.Expr) and isinstance(st.value, ast.Call)):
                continue
            call = st.value
            if not isinstance(call.func, ast.Attribute):
                continue
            owner = ast.unparse(call.func.value)
            if call.func.attr == "set_submenu":
                submenus.add(owner)
            elif call.func.attr == "append" and owner.startswith("self."):
                arg = call.args[0]
                it = item(arg) if isinstance(arg, ast.Call) else (owner, ast.unparse(arg))
                out.append((owner[len("self."):], arg, it, when))

    visit(fn.body, None)
    items = []
    for target, arg, it, when in out:
        if isinstance(arg, ast.Call):
            label, kind, line = it
        else:
            name = ast.unparse(arg)
            label, kind, line = made[name]
            if name in submenus:
                kind = "submenu"
        items.append((target, label, kind, line, when))
    return items


def test_tm02_spec_fidelity():
    """TM-02: per append target of `create_menu` (`self.menu`, `self.image_menu`,
    `self.quotes_menu`) the AST labels, kinds, constructor lines and slideshow condition equal
    the spec's entries of that path, in order; every `dynamic` name is a `TrayState` field."""
    from variety.core.ui_port import TrayState

    spec = _spec()
    assert len(upstream_text.text(INDICATOR).splitlines()) == spec["source_lines"]
    ast_items = _create_menu_items()
    for target, path in TARGET_PATH.items():
        want = [(e["label"], e["kind"], e["source"], e.get("when"))
                for e in spec["entries"] if tuple(e["path"]) == path]
        got = [(l, k, n, w) for t, l, k, n, w in ast_items if t == target]
        assert got == want, (target, got, want)
    fields = {f.name for f in dataclasses.fields(TrayState)}
    unknown = [(e["id"], d) for e in spec["entries"] for d in e["dynamic"] if d not in fields]
    assert unknown == [], unknown


# ---- TM-03 (a2) -------------------------------------------------------------------------------

def _state(**kw):
    from variety.core.ui_port import TrayState

    base = dict(file="C:\\w\\a.jpg", icon="Light")
    base.update(kw)
    return TrayState(**base)


TM03 = ["deleteable", "favs_copy", "favs_move", "favs_both", "favs_none", "favs_favorite",
        "auto_changed", "nav", "paused", "quotes", "downloads", "icon_none", "rating", "labels"]


@pytest.mark.parametrize("case", TM03)
def test_tm03_dynamic_items(case, rig, monkeypatch):
    """TM-03: `port.refresh_tray(TrayState(...))`, then the menu (upstream `update_indicator`
    `VarietyWindow.py:724-919`, `update_favorites_menuitems` `:695-722`). [rating]:
    one rating `QMenu` over three refreshes, the entries of upstream
    `ThumbsManager.create_rating_menu` (`ThumbsManager.py:232-275`), `Util.set_rating` and
    `on_rating_changed` per entry. [labels]: `&` shown as written, the engine's
    doubled `_` of a folder label (`engine.py:688`) shown once."""
    tray, port, engine = rig
    a = tray.actions
    if case == "deleteable":
        port.refresh_tray(_state(deleteable=True))
        assert a["trash"].isEnabled() and a["rating"].isEnabled()
        port.refresh_tray(_state(deleteable=False))
        assert not a["trash"].isEnabled() and not a["rating"].isEnabled()
    elif case == "favs_favorite":  # upstream :706-709
        port.refresh_tray(_state(favs_op="favorite"))
        assert a["copy_to_favorites"].isVisible() and not a["copy_to_favorites"].isEnabled()
        assert a["copy_to_favorites"].text() == "Already in Favorites"
        assert not a["move_to_favorites"].isVisible()
    elif case.startswith("favs_"):
        op = {"favs_copy": "copy", "favs_move": "move", "favs_both": "both",
              "favs_none": None}[case]
        port.refresh_tray(_state(favs_op=op))
        copy_v, move_v = {"copy": (True, False), "move": (False, True), "both": (True, True),
                          None: (False, False)}[op]
        assert (a["copy_to_favorites"].isVisible(), a["move_to_favorites"].isVisible()) \
            == (copy_v, move_v)
        # upstream :701-702 (a hidden entry is also disabled)
        assert (a["copy_to_favorites"].isEnabled(), a["move_to_favorites"].isEnabled()) \
            == (op in ("copy", "both"), op in ("move", "both"))
        if op == "move":
            assert a["move_to_favorites"].text() == "Move to &Favorites"  # upstream :712
    elif case == "auto_changed":  # upstream :696-699, :906-914
        import variety.qt.tray as tray_mod

        monkeypatch.setattr(tray_mod, "REENABLE_MS", 0)
        names = ("trash", "copy_to_favorites", "move_to_favorites")
        port.refresh_tray(_state(auto_changed=True, deleteable=True, favs_op="both"))
        assert [a[n].isEnabled() for n in names] == [False] * 3
        assert [a[n].isVisible() for n in names] == [True] * 3
        assert spin(lambda: all(a[n].isEnabled() for n in names)), \
            [a[n].isEnabled() for n in names]
    elif case == "nav":
        port.refresh_tray(_state(can_prev=True, can_fast_forward=False))
        assert a["prev"].isEnabled() and a["prev_main"].isEnabled()
        assert not a["fast_forward"].isEnabled()
        port.refresh_tray(_state(can_prev=False, can_fast_forward=True))
        assert not a["prev"].isEnabled() and not a["prev_main"].isEnabled()
        assert a["fast_forward"].isEnabled()
    elif case == "paused":
        port.refresh_tray(_state(change_enabled=True))
        assert a["pause_resume"].text() == "Pause on current"
        port.refresh_tray(_state(change_enabled=False))
        assert a["pause_resume"].text() == "Resume regular changes"  # upstream :854-858
    elif case == "quotes":
        port.refresh_tray(_state(quotes_visible=False))
        assert not a["quotes"].isVisible()
        port.refresh_tray(_state(quotes_visible=True, quote_has_author=False))
        assert a["quotes"].isVisible()
        assert not a["google_quote_author"].isVisible()  # upstream :862 hides it
        port.refresh_tray(_state(quotes_visible=True, quote_has_author=True))
        assert a["google_quote_author"].isVisible()
    elif case == "downloads":
        port.refresh_tray(_state(has_downloaders=True, has_downloads=False))
        assert a["downloads"].isVisible() and not a["downloads"].isEnabled()
        port.refresh_tray(_state(has_downloaders=True, has_downloads=True))
        assert a["downloads"].isEnabled()
    elif case == "icon_none":
        port.refresh_tray(_state(icon="Light"))
        assert tray.icon.isVisible()
        port.refresh_tray(_state(icon=None))
        assert not tray.icon.isVisible()
    elif case == "rating":
        from PySide6.QtWidgets import QMenu

        import variety.qt.tray as tray_mod

        file, sets = _state().file, []
        monkeypatch.setattr(tray_mod.Util, "get_rating", staticmethod(lambda f: 3))
        monkeypatch.setattr(tray_mod.Util, "set_rating",
                            staticmethod(lambda f, rating: sets.append((f, rating))))
        for _n in range(3):
            port.refresh_tray(_state(deleteable=True))
        assert len(tray.image_menu.findChildren(QMenu)) == 1, \
            len(tray.image_menu.findChildren(QMenu))
        entries = a["rating"].menu().actions()
        assert ["" if x.isSeparator() else x.text() for x in entries] == [
            "\u2605" * 5, "\u2605" * 4, "\u2605" * 3, "\u2605" * 2, "\u2605", "",
            "Unrated", "Rejected"]
        by_text = {x.text(): x for x in entries if not x.isSeparator()}
        three = by_text.pop("\u2605" * 3)
        assert three.isChecked() and not three.isEnabled()
        assert all(x.isEnabled() and not x.isChecked() for x in by_text.values()), \
            [(t, x.isEnabled(), x.isChecked()) for t, x in by_text.items()]
        for label in ("\u2605" * 2, "Unrated", "Rejected"):
            by_text[label].trigger()
        assert sets == [(file, 2), (file, None), (file, -1)], sets
        assert engine.calls == [("on_rating_changed", (file,), {})] * 3, engine.calls
        port.refresh_tray(_state(deleteable=False))
        assert a["rating"].menu() is None
    elif case == "labels":
        port.refresh_tray(_state(file="C:\\w\\a_b & c.jpg", origin_label="C:\\w\\my__pics",
                                 author_label="Author: R&D", quotes_visible=True,
                                 quote_source_name="Q&A"))
        assert a["file_label"].text() == "a_b && c.jpg"
        assert a["show_origin"].text() == "C:\\w\\my_pics"
        assert a["show_author"].text() == "Author: R&&D"
        assert a["view_quote"].text() == "View at Q&&A"


# ---- TM-04, TM-05, TM-06 (a1) -----------------------------------------------------------------

TM04 = {"next": ("next_main", "next_wallpaper", {"manual": True}),
        "prev": ("prev_main", "prev_wallpaper", {"manual": True}),
        "pause": ("pause_resume", "on_pause_resume", {}),
        "trash": ("trash", "move_to_trash", {"manual": True}),
        "quit": ("quit", "on_quit", {})}


@pytest.mark.parametrize("case", list(TM04))
def test_tm04_actions_reach_facade(case, rig):
    """TM-04: triggering the item calls the `EngineFacade` member once, `manual=True` where
    upstream passed a widget."""
    tray, port, engine = rig
    port.refresh_tray(_state(deleteable=True, can_prev=True, can_fast_forward=True,
                             change_enabled=True))
    action_id, member, kwargs = TM04[case]
    tray.actions[action_id].trigger()
    assert engine.calls == [(member, (), kwargs)], engine.calls


BUNDLED = {"Light": "variety-indicator.svg", "Dark": "variety-indicator-dark.svg",
           "1": "variety-indicator-num1.svg", "2": "variety-indicator-num2.svg",
           "3": "variety-indicator-num3.svg", "4": "variety-indicator-num4.svg"}


@pytest.mark.parametrize("case", ["light", "dark", "num1", "current"])
def test_tm05_icon_file(case, rig, tmp_path):
    """TM-05: `TrayState.icon` "Light" / "Dark" / "1" → the bundled
    `variety-indicator*.svg`; a readable image path → that file, loaded as given (upstream
    `indicator.py:369-407`)."""
    tray, port, _engine = rig
    if case == "current":
        image = tmp_path / "current.png"
        shutil.copyfile(MEDIA / "variety-indicator-num2.png", image)
        icon, want = str(image), image
    else:
        icon = {"light": "Light", "dark": "Dark", "num1": "1"}[case]
        want = MEDIA / BUNDLED[icon]
    port.refresh_tray(_state(icon=icon))
    assert Path(tray.icon_path).resolve() == want.resolve(), tray.icon_path
    assert not tray.icon.icon().isNull()


@pytest.mark.parametrize("icon", list(BUNDLED))
def test_tm05_hidpi(icon, rig):
    """TM-05 [hidpi]: per bundled name, the icon the tray holds
    (`tray.icon.icon()`) gives `actualSize(QSize(48, 48))` = 48 x 48 and a 48 x 48 pixmap
    that holds more than one color; `Tray.icon_path` is the `.svg` of the name. The PNG
    gives 22 x 22."""
    from PySide6.QtCore import QSize

    tray, port, _engine = rig
    port.refresh_tray(_state(icon=icon))
    loaded = tray.icon.icon()
    assert not loaded.isNull()
    size = loaded.actualSize(QSize(48, 48))
    assert (size.width(), size.height()) == (48, 48), (tray.icon_path, size)
    image = loaded.pixmap(48, 48).toImage()
    assert (image.width(), image.height()) == (48, 48), (image.width(), image.height())
    colors = {image.pixel(x, y) for x in range(image.width()) for y in range(image.height())}
    assert len(colors) > 1, colors
    assert Path(tray.icon_path).resolve() == (MEDIA / BUNDLED[icon]).resolve(), tray.icon_path


def test_tm05_svg_plugin(tmp_path):
    """TM-05 [svg_plugin] (invariant; plugins `qsvg.dll`, `qsvgicon.dll`): `svg` is a
    supported image format and the Light SVG gives a 48 x 48 pixmap. Control: a `.svg` path
    that does not exist → `pixmap(48, 48).isNull()` True."""
    from PySide6.QtGui import QIcon, QImageReader

    formats = [bytes(f.data()) for f in QImageReader.supportedImageFormats()]
    assert b"svg" in formats, formats
    light = QIcon(str(MEDIA / BUNDLED["Light"]))
    assert not light.isNull()
    assert not light.pixmap(48, 48).isNull()
    assert QIcon(str(tmp_path / "missing.svg")).pixmap(48, 48).isNull()


def test_tm06_left_click_opens_menu(rig, monkeypatch):
    """TM-06: `activated(Trigger)` → `menu.popup` once; `activated(Context)` → no call (Qt shows
    the context menu itself)."""
    from PySide6.QtWidgets import QSystemTrayIcon

    tray, _port, _engine = rig
    calls = []
    monkeypatch.setattr(tray.menu, "popup", lambda *a: calls.append(a))
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert len(calls) == 1, calls
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Context)
    assert len(calls) == 1, calls
