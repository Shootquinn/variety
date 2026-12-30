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

"""CS-01..CS-07: `scripts/qt/capture_screens.py`, the screen capture script for the dialog
affordance checks. Offscreen only; every file goes under `tmp_path`.

Interface this suite fixes:
- CLI `capture_screens.py --step N_k --out DIR [--scales A,B,...] [--scale S]
  [--platform offscreen|windows]`; `--out DIR` is required. `--scales` lists the scales
  of one run, each from `SWEEP` (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0), default `1.0,1.5`; any
  other value exits 2; `--scale` accepts each `SWEEP` value. The file-name scale
  is the percent. With no `--scale` it runs one child per scale of `--scales`,
  the environment of `scale_env(S)` (per-screen factor 2, `QT_SCALE_FACTOR` S / 2) set
  before the child's `QApplication`; `child_argv(platform, scale, rest)`
  is the child's argv. With no `--platform` it runs offscreen; `--platform
  windows` exits 2 when the environment holds `QT_QPA_PLATFORM=offscreen`. Exit 0
  when every screen is written; exit 1 naming the screen when a grab fails the script's check.
- `--step fixture` captures `tests/qt/fixtures/about_stub.py` `build(state)` in both states as
  `fixture_main_{state}_{scale}.png` + `.widgets.json` (the zero case; CS-01 reads
  `about_main_defaults` of `--step 7_1`).
- `--step 6_4` captures the tray menus from a fake engine: `tray_main`, `tray_image`,
  `tray_quote` × `defaults`, `all_on` × `100`, `150`; a submenu whose parent entry is hidden in
  that state is not captured (`not_captured` of the expected table). The `all_on` file
  is a JPEG named `file_basename` of `tests/qt/tray_expected_states.json`.
- Sidecar keys of the affordance checks, plus `size_hint` `[w, h]` for a menu
  (`QMenu.sizeHint()`, logical pixels; CS-05 compares it with `image_size`) and
  `device_pixel_ratio` (the ratio of the grab; the script exits 1 unless it equals the scale).
- In-process: `sidecar_widgets(top)` → the `widgets` list of a `QWidget` or `QMenu`.
The tests start the script through `tests/_harness/child.py` (guards armed in the child).

Interface CS-13 fixes (text size):
- `--text-scales A,B,...`: each from `TEXT_SWEEP` (1.0, 1.25, 1.5, 1.75, 2.0, 2.25; the top
  is `TEXT_SCALE_MAX`, `variety/platform/base.py`), default `1.0`; any other value exits 2
  before any child starts. One child per scale × text scale. The builder platform's
  `text_scale()` returns the child's value; the font is set by `Shell`.
- `--own-text-size P` (integer 100..225; any other value exits 2): the fixture options hold
  `text_size_system` False and `text_size_percent` P.
- File names: a screen whose effective text factor is 1.0 keeps its name; any other gains
  the suffix `_t<percent>` (`tray_main_defaults_100_t225.png`).
- Sidecar top-level keys for text size: `application_font` (`family`, `point_size`),
  `text_size` (`system`, `follow`, `percent`, `effective`), `text_scale_factor` (the host
  value as a percent in a native run; null offscreen).
- `tests/qt/_util.py` `offscreen_screen_args(config)` → `["-platform",
  "offscreen:configfile=<config>"]` for a `child.py` argv (the offscreen screen comes from a
  config file); a path that holds a colon raises `ValueError` (a drive-letter path in the
  platform argument kills the process).
  `tests/qt/fixtures/screen_640x312.json` is the 640 × 312 screen.

Interface CS-09 fixes (capture step `7_1`, dialogs):
- `--step 7_1`: per scale the screens `<dialog>_main_<state>` for the dialogs `about`,
  `welcome`, `privacy`, `add_configurable`, `add_wallhaven`, `edit_favorite_operations`.
  States: `defaults` (six), `all_on` (the two add dialogs: the state while `validate` runs,
  `message` and `spinner` shown) and `fit` (six; the top-level at `resize(640, 312)` on the
  640 × 312 offscreen screen from the config file; text factor 1.0 only, so a run with a text
  suffix writes no `fit` screen). In `defaults` and `all_on` a top-level is grabbed at
  `resize(sizeHint())`.
- Once per run: `tray_icon_<name>_<px>.png` for the six names of `variety.qt.tray.ICON_FILES`
  at the four sizes of `ICON_SIZES` (16, 24, 32, 48), 24 files.
- Widget keys of step `7_1`: `manifest_id` (the `objectName` when it is a Glade id or hand-row
  id of the dialog, else null), `tooltip`, `buddy_of`, `focus_index`, `in_viewport`,
  `text_clipped`. Top-level keys: `size_hint`, `minimum_size_hint` (`[w, h]`, logical) and
  `not_captured` (a list of `{"state", "rule"}`; it names `all_on` for a dialog with no
  such state); `screen` (`[w, h]`, the logical available size of the child's screen;
  `[640, 312]` on a `fit` sidecar offscreen), `color_scheme_requested` (the `--color-scheme`
  value) and `palette` (the eight roles of `PALETTE_71`, each `#rrggbb`).
- `scheme_void(platform, requested, reported)`: True when a `light` or `dark` request on
  `--platform windows` met another reported scheme; such a set exits 1 and keeps no file.
  Offscreen reports `Unknown` whatever the request and is never void.

Interface CS-14 fixes (color scheme and high contrast):
- `--color-scheme light|dark|system` (default light); `system` sets no scheme.
- Every sidecar holds `high_contrast` (bool; False offscreen).
- `--require-high-contrast`: a set whose `high_contrast` is False is void: exit 1, no file
  kept under `--out`.
"""

import ast
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
SCRIPT = CLONE / "scripts" / "qt" / "capture_screens.py"
HERE = Path(__file__).resolve().parent
STATES = ("defaults", "all_on")
SCALES = {"100": 1.0, "150": 1.5}
SWEEP = (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)
TIMEOUT_S = 120
FORBIDDEN = ("grabWindow", "ImageGrab", "showMessage", "clipboard", "QClipboard", "QScreen",
             "popup", "exec", "exec_")
FORBIDDEN_MODULES = ("variety.host", "variety.platform.windows")
# The one module of the package the script may import, in this spelling alone, for
# `text_scale()` on `--platform windows` (host read).
ALLOWED_IMPORT = "variety.platform.windows.display"
TOP_KEYS = {"image", "step", "dialog", "tab", "state", "scale", "platform", "style",
            "color_scheme", "qt_version", "image_size", "state_values", "widgets"}
WIDGET_KEYS = {"objectName", "text", "enabled", "geometry", "class", "kind", "checked"}


def _cli(step, out, *extra, qt_platform="offscreen", timeout=TIMEOUT_S):
    """Run the CLI through `child.py` into `out`; `qt_platform` None removes
    `QT_QPA_PLATFORM` from the child's starting environment."""
    assert SCRIPT.is_file(), "missing: %s" % SCRIPT
    env = dict(os.environ, VARIETY_PLATFORM="fake")
    for name in ("VARIETY_TEST_LIFT", "QT_SCALE_FACTOR", "QT_QPA_PLATFORM"):
        env.pop(name, None)
    if qt_platform is not None:
        env["QT_QPA_PLATFORM"] = qt_platform
    return subprocess.run([sys.executable, str(CHILD), str(SCRIPT), "--step", step, "--out",
                           str(out), *extra], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=str(CLONE), env=env,
                          timeout=timeout)


def _capture(step, out):
    """Run the CLI offscreen into `out`; returns {file name: Path}."""
    r = _cli(step, out, "--platform", "offscreen")
    assert r.returncode == 0, r.stdout + r.stderr
    return {p.name: p for p in sorted(out.iterdir())}


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _png_size(path):
    from PySide6.QtGui import QImage

    image = QImage(str(path))
    assert not image.isNull(), path
    return image.width(), image.height()


def _module():
    assert SCRIPT.is_file(), "missing: %s" % SCRIPT
    spec = importlib.util.spec_from_file_location("capture_screens_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def fixture_run(tmp_path_factory):
    """One `--step fixture` run (two scale children), read by CS-04."""
    return _capture("fixture", tmp_path_factory.mktemp("fixture_screens"))


# ---- CS-01 (zero), CS-02 (known-bad), CS-04 ---------------------------------------------------

@pytest.fixture(scope="module")
def about_run(tmp_path_factory):
    """One `--step 7_1` run at the default scales, shared by the two CS-01 cases:
    (the completed process, {file name: Path})."""
    out = tmp_path_factory.mktemp("about_screens")
    r = _cli("7_1", out, "--platform", "offscreen")
    return r, {p.name: p for p in sorted(out.iterdir())}


@pytest.mark.timeout(150)
@pytest.mark.parametrize("case", ["files", "sidecar"])
def test_cs01_about_capture(case, about_run):
    """CS-01 (zero; on About; `tests/qt/fixtures/about_stub.py` is the fixture of CS-02,
    CS-04, CS-06, CS-07 [bad_scale], CS-13 [bad] and CS-14). `--step 7_1` at the default
    scales → exit 0. [files] one image and one sidecar per scale for
    `about_main_defaults`: the four files `about_main_defaults_{100,150}.png` and
    `.widgets.json`. [sidecar] each of the two sidecars has the `TOP_KEYS` keys and lists
    each visible child with `objectName`, text, enabled and 4 geometry integers inside the
    image's logical rectangle; the hand-row widgets `about_close` (text Close, enabled) and
    `about_license_label` are among them."""
    r, files = about_run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    stems = ["about_main_defaults_%s" % scale for scale in SCALES]
    if case == "files":
        want = sorted([s + ".png" for s in stems] + [s + ".widgets.json" for s in stems])
        got = sorted(name for name in files if name.startswith("about_main_defaults_"))
        assert got == want, got
        return
    for stem in stems:
        side = _load(files[stem + ".widgets.json"])
        scale = SCALES[stem.rsplit("_", 1)[1]]
        assert TOP_KEYS <= set(side), sorted(TOP_KEYS - set(side))
        assert (side["image"], side["step"], side["dialog"], side["tab"], side["state"],
                side["scale"], side["platform"]) == (stem + ".png", "7_1", "about", "main",
                                                     "defaults", scale, "offscreen")
        size = _png_size(files[stem + ".png"])
        assert tuple(side["image_size"]) == size
        assert side["device_pixel_ratio"] == scale, side["device_pixel_ratio"]
        by_name = {w["objectName"]: w for w in side["widgets"] if w["objectName"]}
        assert {"about_close", "about_license_label"} <= set(by_name), sorted(by_name)
        for w in side["widgets"]:
            assert WIDGET_KEYS <= set(w), (w["objectName"], sorted(WIDGET_KEYS - set(w)))
            assert isinstance(w["enabled"], bool) and isinstance(w["text"], str), w
            assert len(w["geometry"]) == 4 and all(type(v) is int for v in w["geometry"]), w
            x, y, width, height = w["geometry"]
            assert x >= 0 and y >= 0 and width > 0 and height > 0, w
            assert x + width <= size[0] / scale + 1 and y + height <= size[1] / scale + 1, w
        close = by_name["about_close"]
        assert close["text"].replace("&", "") == "Close" and close["enabled"] is True, close
        assert close["checked"] is None, close


def test_cs02_hidden_widget_absent():
    """CS-02 (known-bad): `lbl_note` hidden with `setVisible(False)` → absent from the widget
    list; present when visible."""
    from PySide6.QtWidgets import QLabel

    from tests.qt.fixtures import about_stub

    module = _module()
    dialog = about_stub.build("defaults")
    names = [w["objectName"] for w in module.sidecar_widgets(dialog)]
    assert "lbl_note" in names, names
    dialog.findChild(QLabel, "lbl_note").setVisible(False)
    names = [w["objectName"] for w in module.sidecar_widgets(dialog)]
    assert "lbl_note" not in names, names
    assert sorted(names) == sorted(n for n in about_stub.VISIBLE if n != "lbl_note"), names


@pytest.mark.timeout(150)
def test_cs04_scale(fixture_run):
    """CS-04: the 150 image is 1.5 × the 100 image in each dimension ± 1 px; the 100 image is
    the fixture's logical size."""
    from tests.qt.fixtures import about_stub

    for state in STATES:
        w1, h1 = _png_size(fixture_run["fixture_main_%s_100.png" % state])
        w15, h15 = _png_size(fixture_run["fixture_main_%s_150.png" % state])
        assert (w1, h1) == about_stub.SIZE, (w1, h1)
        assert abs(w15 - 1.5 * w1) <= 1 and abs(h15 - 1.5 * h1) <= 1, (w1, h1, w15, h15)


# ---- CS-03 ------------------------------------------------------------------------------------

def _forbidden(path):
    """`<line>: <name>` per forbidden name, attribute or import in `path`,
    and the number of `.grab(` calls."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    hits, grabs = [], 0
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Name):
            names = [node.id]
        elif isinstance(node, ast.Attribute):
            names = [node.attr]
        elif isinstance(node, ast.Import):
            names = [a.name for a in node.names if a.name != ALLOWED_IMPORT]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] + [a.name for a in node.names]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "grab":
            grabs += 1
        for name in names:
            if name in FORBIDDEN or any(name == m or name.startswith(m + ".")
                                        for m in FORBIDDEN_MODULES):
                hits.append("%d: %s" % (node.lineno, name))
    return hits, grabs


def test_cs03_grab_only(tmp_path):
    """CS-03: control first, a planted `import variety.host`, `screen.grabWindow(0)` and
    `menu.popup()` → 3 hits; `import variety.platform.windows.display`
    → no hit, `import variety.platform.windows.backend` and `from variety.platform.windows
    import display` → 1 hit each; then the script: no `grabWindow`, `ImageGrab`,
    `showMessage`, `clipboard`, `QScreen`, `popup`, `exec`, `exec_`, no `variety.host` or
    `variety.platform.windows` but that one import, and at least one `.grab()` call."""
    planted = tmp_path / "planted.py"
    planted.write_text("import variety.host\nshot = screen.grabWindow(0)\nmenu.popup()\n",
                       encoding="utf-8")
    assert _forbidden(planted) == (["1: variety.host", "2: grabWindow", "3: popup"], 0)
    planted.write_text("import variety.platform.windows.display\n"
                       "import variety.platform.windows.backend\n"
                       "from variety.platform.windows import display\n", encoding="utf-8")
    assert _forbidden(planted) == (["2: variety.platform.windows.backend",
                                    "3: variety.platform.windows"], 0)
    assert SCRIPT.is_file(), "missing: %s" % SCRIPT
    hits, grabs = _forbidden(SCRIPT)
    assert hits == [], hits
    assert grabs >= 1, grabs


# ---- CS-05 ------------------------------------------------------------------------------------

def _uniform(path):
    from PySide6.QtGui import QImage

    image = QImage(str(path))
    first = image.pixel(0, 0)
    return all(image.pixel(x, y) == first
               for x in range(0, image.width(), 3) for y in range(0, image.height(), 3))


@pytest.mark.timeout(150)
def test_cs05_tray_capture(tmp_path):
    """CS-05: `--step 6_4` → one image + sidecar per captured menu × state × scale (10 of each;
    the menus not captured are the table's `not_captured`). Per sidecar:
    `platform` is `offscreen`; the visible non-separator entries, in order, equal the
    `tray_expected_states.json` rows of that menu and state with `visible` true (label, enabled,
    checked) in spec order; entry `y` strictly increasing, each `w` and `h` > 0, the last
    bottom ≤ the `size_hint` height; `image_size` = `size_hint` × scale ± 1 px = the PNG's
    size; the PNG is not one color; `state_values` equal the table's."""
    spec = _load(HERE / "indicator_menu_spec.json")
    table = _load(HERE / "tray_expected_states.json")
    files = _capture("6_4", tmp_path)
    menus = {"main": [], "image": ["&Image"], "quote": ["&Quote"]}
    skipped = {state: {tuple([row["menu"]]) for row in table["states"][state]["not_captured"]}
               for state in STATES}
    assert skipped == {"defaults": {("&Quote",)}, "all_on": set()}, skipped
    stems = ["tray_%s_%s_%s" % (tab, state, scale) for state in STATES for tab in menus
             for scale in SCALES if tuple(menus[tab]) not in skipped[state]]
    want = sorted([s + ".png" for s in stems] + [s + ".widgets.json" for s in stems])
    assert len(stems) == 10 and sorted(files) == want, sorted(files)
    for stem in stems:
        _tray, tab, rest = stem.split("_", 2)
        state, scale = rest.rsplit("_", 1)
        side = _load(files[stem + ".widgets.json"])
        assert side["platform"] == "offscreen", (stem, side["platform"])
        assert side["device_pixel_ratio"] == SCALES[scale], (stem, side["device_pixel_ratio"])
        expected = table["states"][state]
        rows = {r["id"]: r for r in expected["rows"]}
        ids = [e["id"] for e in spec["entries"] if e["path"] == menus[tab] and e["id"]]
        want_rows = [(rows[i]["label"], rows[i]["enabled"], rows[i]["checked"])
                     for i in ids if rows[i]["visible"]]
        got_rows = [(w["text"], w["enabled"], w["checked"]) for w in side["widgets"]
                    if w["kind"] != "separator"]
        assert got_rows == want_rows, (stem, got_rows, want_rows)
        geometry = [w["geometry"] for w in side["widgets"]]
        ys = [g[1] for g in geometry]
        assert all(a < b for a, b in zip(ys, ys[1:])), (stem, ys)
        assert all(g[2] > 0 and g[3] > 0 for g in geometry), (stem, geometry)
        assert geometry[-1][1] + geometry[-1][3] <= side["size_hint"][1], (stem, geometry[-1])
        values = dict(side["state_values"])
        want_values = dict(expected["state_values"])
        if want_values["file"]:
            assert os.path.basename(values["file"]) == table["file_basename"], values["file"]
            values.pop("file")
            want_values.pop("file")
        assert values == want_values, (stem, values)
        size = _png_size(files[stem + ".png"])
        assert tuple(side["image_size"]) == size, (stem, side["image_size"], size)
        for got, hint in zip(size, side["size_hint"]):
            assert abs(got - hint * SCALES[scale]) <= 1, (stem, size, side["size_hint"])
        assert not _uniform(files[stem + ".png"]), stem


# ---- CS-06 ------------------------------------------------------------------------------------

@pytest.mark.timeout(150)
@pytest.mark.parametrize("case", ["default", "refused", "argv"])
def test_cs06_platform_choice(case, tmp_path):
    """CS-06 [default] (zero) no `--platform`, `QT_QPA_PLATFORM` removed from the parent
    environment → exit 0, every sidecar at both scales reads `platform` `offscreen`; [refused]
    (known-bad) `--platform windows` under `child.py` → exit 2, stderr names
    `QT_QPA_PLATFORM`, the output folder holds no file; [argv] `child_argv("offscreen", ...)`
    holds the `child.py` path at index 1, `child_argv("windows", ...)` holds no `child.py`;
    for each sweep scale S, `scale_env(S)` holds 8 per-screen factors, none equal to 1,
    `float(QT_SCALE_FACTOR)` x that factor = S, and the rounding policy `PassThrough` (a
    per-screen factor of 1 passes offscreen and fails on a host at 150 %)."""
    out = tmp_path / "out"
    if case == "argv":
        module = _module()
        rest = ["--step", "fixture", "--out", str(out)]
        off = module.child_argv("offscreen", 1.5, rest)
        native = module.child_argv("windows", 1.5, rest)
        assert off[0] == sys.executable and Path(off[1]) == CHILD, off
        assert Path(off[2]) == SCRIPT and off[3:5] == ["--scale", "1.5"] and off[5:] == rest, off
        assert native[0] == sys.executable and Path(native[1]) == SCRIPT, native
        assert native[2:4] == ["--scale", "1.5"] and native[4:] == rest, native
        assert not any("child.py" in part for part in native), native
        for scale in SWEEP:
            env = module.scale_env(scale)
            factors = [float(f) for f in env["QT_SCREEN_SCALE_FACTORS"].split(";")]
            assert len(factors) == 8 and 1.0 not in factors, (scale, factors)
            products = [float(env["QT_SCALE_FACTOR"]) * f for f in factors]
            assert all(abs(p - scale) < 1e-9 for p in products), (scale, env)
            assert env["QT_SCALE_FACTOR_ROUNDING_POLICY"] == "PassThrough", (scale, env)
        return
    if case == "refused":
        r = _cli("fixture", out, "--platform", "windows")
        assert r.returncode == 2, (r.returncode, r.stdout, r.stderr)
        assert "QT_QPA_PLATFORM" in r.stderr, r.stderr
        assert not out.exists() or list(out.iterdir()) == [], list(out.iterdir())
        return
    r = _cli("fixture", out, qt_platform=None)
    assert r.returncode == 0, r.stdout + r.stderr
    sides = sorted(out.glob("*.widgets.json"))
    assert len(sides) == len(STATES) * len(SCALES), sides
    assert {_load(side)["platform"] for side in sides} == {"offscreen"}
    assert {_load(side)["scale"] for side in sides} == set(SCALES.values())


# ---- CS-07 (scale sweep) ----------------------------------------------------------------------

def _intersections(rects):
    """The number of pairs of `[x, y, w, h]` rectangles that share area."""
    count = 0
    for i, (ax, ay, aw, ah) in enumerate(rects):
        for bx, by, bw, bh in rects[i + 1:]:
            if ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah:
                count += 1
    return count


@pytest.mark.timeout(300)
def test_cs07_scale_sweep(tmp_path):
    """CS-07: control first, two planted overlapping rectangles -> 1 intersection (and two
    that share an edge -> 0). Then `--step 6_4 --scales <the seven>` offscreen -> exit 0; 35
    PNG + 35 sidecars (5 menus x 7 scales). Per sidecar: `device_pixel_ratio` = scale;
    `image_size` = the PNG size = `size_hint` x scale +- 1 px; every entry rectangle is
    non-empty and lies inside `[0, 0, size_hint]`; no two entry rectangles intersect; the
    visible non-separator entries equal the table rows of that menu and state (label, enabled,
    checked), in order; the PNG is not one color. Columns are allowed."""
    assert _intersections([[0, 0, 10, 10], [5, 5, 10, 10]]) == 1
    assert _intersections([[0, 0, 10, 10], [10, 0, 10, 10], [0, 10, 10, 10]]) == 0
    spec = _load(HERE / "indicator_menu_spec.json")
    table = _load(HERE / "tray_expected_states.json")
    r = _cli("6_4", tmp_path, "--scales", ",".join(str(s) for s in SWEEP),
             "--platform", "offscreen")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    files = {p.name: p for p in sorted(tmp_path.iterdir())}
    menus = {"main": [], "image": ["&Image"], "quote": ["&Quote"]}
    screens = [("main", "defaults"), ("image", "defaults"), ("main", "all_on"),
               ("image", "all_on"), ("quote", "all_on")]
    stems = {"tray_%s_%s_%d" % (tab, state, round(scale * 100)): (tab, state, scale)
             for tab, state in screens for scale in SWEEP}
    want = sorted([s + ".png" for s in stems] + [s + ".widgets.json" for s in stems])
    assert len(stems) == 35 and sorted(files) == want, sorted(files)
    for stem, (tab, state, scale) in stems.items():
        side = _load(files[stem + ".widgets.json"])
        assert side["scale"] == scale and side["device_pixel_ratio"] == scale, (
            stem, side["scale"], side["device_pixel_ratio"])
        size = _png_size(files[stem + ".png"])
        hint = side["size_hint"]
        assert tuple(side["image_size"]) == size, (stem, side["image_size"], size)
        assert all(abs(got - want_px * scale) <= 1 for got, want_px in zip(size, hint)), (
            stem, size, hint)
        geometry = [w["geometry"] for w in side["widgets"]]
        for x, y, width, height in geometry:
            assert width > 0 and height > 0, (stem, [x, y, width, height])
            assert x >= 0 and y >= 0 and x + width <= hint[0] and y + height <= hint[1], (
                stem, [x, y, width, height], hint)
        assert _intersections(geometry) == 0, (stem, "intersecting entries", geometry)
        rows = {row["id"]: row for row in table["states"][state]["rows"]}
        ids = [e["id"] for e in spec["entries"] if e["path"] == menus[tab] and e["id"]]
        want_rows = [(rows[i]["label"], rows[i]["enabled"], rows[i]["checked"])
                     for i in ids if rows[i]["visible"]]
        got_rows = [(w["text"], w["enabled"], w["checked"]) for w in side["widgets"]
                    if w["kind"] != "separator"]
        assert got_rows == want_rows, (stem, got_rows, want_rows)
        assert not _uniform(files[stem + ".png"]), stem


@pytest.mark.timeout(150)
def test_cs07_bad_scale(tmp_path):
    """CS-07 [bad_scale] (`scripts/qt/capture_screens.py` `_scales`): control first,
    `--step fixture --scales 1.0,1.25` → exit 0, 4 PNG + 4 sidecars at 100 and 125; then
    `--scales 1.0,1.1` → exit 2, stderr names the value, no file under `--out`."""
    good, bad = tmp_path / "good", tmp_path / "bad"
    r = _cli("fixture", good, "--scales", "1.0,1.25", "--platform", "offscreen")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    stems = ["fixture_main_%s_%d" % (state, scale) for state in STATES for scale in (100, 125)]
    want = sorted([s + ".png" for s in stems] + [s + ".widgets.json" for s in stems])
    assert sorted(p.name for p in good.iterdir()) == want, sorted(good.iterdir())
    r = _cli("fixture", bad, "--scales", "1.0,1.1", "--platform", "offscreen")
    assert r.returncode == 2, (r.returncode, r.stdout, r.stderr)
    assert "1.0,1.1" in r.stderr, r.stderr
    assert not bad.exists() or list(bad.iterdir()) == [], list(bad.iterdir())


# ---- CS-13 (text size) --------------------------------------------------------------------------

TRAY_SCREENS = [("main", "defaults"), ("image", "defaults"), ("main", "all_on"),
                ("image", "all_on"), ("quote", "all_on")]


def _menu_sweep(stem, side, png, scale):
    """The sweep assertions of CS-07 on one menu sidecar."""
    assert side["scale"] == scale and side["device_pixel_ratio"] == scale, stem
    size, hint = _png_size(png), side["size_hint"]
    assert tuple(side["image_size"]) == size, (stem, side["image_size"], size)
    assert all(abs(got - px * scale) <= 1 for got, px in zip(size, hint)), (stem, size, hint)
    geometry = [w["geometry"] for w in side["widgets"]]
    assert geometry, stem
    for x, y, width, height in geometry:
        assert width > 0 and height > 0, (stem, [x, y, width, height])
        assert x >= 0 and y >= 0 and x + width <= hint[0] and y + height <= hint[1], (
            stem, [x, y, width, height], hint)
    assert _intersections(geometry) == 0, (stem, "intersecting entries", geometry)
    assert not _uniform(png), stem


@pytest.mark.timeout(150)
@pytest.mark.parametrize("case", ["text_scale", "own", "bad", "config_path"])
def test_cs13_capture_arguments(case, tmp_path):
    """CS-13. [text_scale] `--step 6_4 --text-scales 2.25 --scales 1.0` → exit 0; 5
    PNG + 5 sidecars named `tray_<menu>_<state>_100_t225`; each sidecar holds `text_size`
    system 2.25, follow True, effective 2.25, `application_font.point_size` 20.25 and
    `text_scale_factor` null, and passes the sweep assertions; the main menu's `size_hint`
    is wider and taller than in a run at text factor 1.0. [own] `--own-text-size 225` →
    system 1.0, follow False, percent 225, effective 2.25, the same font and names.
    [bad] `--text-scales 3.0` (`TEXT_SCALE_MAX` + 0.75) and `--own-text-size 250` → exit 2,
    stderr names the value, no file under `--out`. [config_path] `offscreen_screen_args`
    raises `ValueError` on a drive-letter path (known-bad) and on any path that holds a
    colon; with `tests/qt/fixtures/screen_640x312.json` a `child.py` child reads
    `availableGeometry()` (0, 0, 640, 312)."""
    from variety.platform.base import TEXT_SCALE_MAX

    assert TEXT_SCALE_MAX == 2.25
    if case == "bad":
        for flag, value in (("--text-scales", str(TEXT_SCALE_MAX + 0.75)),
                            ("--text-scales", "1.0,1.1"), ("--own-text-size", "250"),
                            ("--own-text-size", "99")):
            out = tmp_path / ("bad_%s_%s" % (flag.strip("-"), value.replace(",", "_")))
            r = _cli("fixture", out, flag, value, "--scales", "1.0", "--platform", "offscreen")
            assert r.returncode == 2, (flag, value, r.returncode, r.stdout, r.stderr)
            assert value in r.stderr, r.stderr
            assert not out.exists() or list(out.iterdir()) == [], list(out.iterdir())
        return
    if case == "config_path":
        from tests.qt import _util

        config = "tests/qt/fixtures/screen_640x312.json"
        assert (CLONE / config).is_file()
        for bad in (str(CLONE / config), "C:/screen.json", "fixtures:screen.json"):
            with pytest.raises(ValueError):
                _util.offscreen_screen_args(bad)
        args = _util.offscreen_screen_args(config)
        assert args == ["-platform", "offscreen:configfile=" + config], args
        code = ("import sys\n"
                "from PySide6.QtWidgets import QApplication\n"
                "app = QApplication(sys.argv)\n"
                "s = app.primaryScreen()\n"
                "print('CS13', app.platformName(), s.geometry().getRect(),"
                " s.availableGeometry().getRect(), s.devicePixelRatio())\n")
        env = dict(os.environ)
        env.pop("VARIETY_TEST_LIFT", None)
        r = subprocess.run([sys.executable, str(CHILD), "-c", code, *args],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=str(CLONE), env=env, timeout=TIMEOUT_S)
        assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
        assert "CS13 offscreen (0, 0, 640, 312) (0, 0, 640, 312) 1.0" in r.stdout, r.stdout
        return
    extra = ["--text-scales", "2.25"] if case == "text_scale" else ["--own-text-size", "225"]
    want_size = ({"system": 2.25, "follow": True, "effective": 2.25} if case == "text_scale"
                 else {"system": 1.0, "follow": False, "percent": 225, "effective": 2.25})
    out, plain = tmp_path / "scaled", tmp_path / "plain"
    r = _cli("6_4", out, *extra, "--scales", "1.0", "--platform", "offscreen")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    files = {p.name: p for p in sorted(out.iterdir())}
    stems = ["tray_%s_%s_100_t225" % screen for screen in TRAY_SCREENS]
    want = sorted([s + ".png" for s in stems] + [s + ".widgets.json" for s in stems])
    assert sorted(files) == want, sorted(files)
    for stem in stems:
        side = _load(files[stem + ".widgets.json"])
        assert {k: side["text_size"][k] for k in want_size} == want_size, side["text_size"]
        assert set(side["text_size"]) == {"system", "follow", "percent", "effective"}
        font = side["application_font"]
        assert set(font) == {"family", "point_size"} and font["family"], font
        assert font["point_size"] == 20.25, font
        assert side["text_scale_factor"] is None, side["text_scale_factor"]
        _menu_sweep(stem, side, files[stem + ".png"], 1.0)
    r = _cli("6_4", plain, "--scales", "1.0", "--platform", "offscreen")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    small = _load(plain / "tray_main_defaults_100.widgets.json")
    assert small["text_size"]["effective"] == 1.0 and small["application_font"][
        "point_size"] == 9.0, (small["text_size"], small["application_font"])
    big = _load(files["tray_main_defaults_100_t225.widgets.json"])
    assert big["size_hint"][0] > small["size_hint"][0], (big["size_hint"], small["size_hint"])
    assert big["size_hint"][1] > small["size_hint"][1], (big["size_hint"], small["size_hint"])


@pytest.mark.timeout(150)
@pytest.mark.parametrize("case", ["system_scheme", "void"])
def test_cs14_contrast_arguments(case, tmp_path, capsys):
    """CS-14 (offscreen, no contrast switch). [system_scheme] control
    first: `--step fixture --scales 1.0` → `color_scheme` `Unknown` and `high_contrast` False
    in both sidecars (the offscreen platform reports `Unknown` after `setColorScheme(Light)`);
    then
    `--color-scheme system` → exit 0, `high_contrast` False and
    `color_scheme` one of Qt's three names in both; `--color-scheme sepia` → exit 2.
    [void] (known-bad) `--color-scheme system --require-high-contrast` → exit 1, stderr
    names `high_contrast`, no file under `--out`. Both cases: the child's stderr holds no
    `desktop backstop` line (no Win32 read offscreen). [void]
    also reads `_move_held(held, out)` in process, with `shutil.move`
    replaced: two `PermissionError` per file → 0, every file in `out`, three calls per file;
    a move that always raises for the last file → 1, stderr names that file, `out` holds
    no file."""
    stems = ["fixture_main_%s_100" % state for state in STATES]
    if case == "void":
        out = tmp_path / "void"
        r = _cli("fixture", out, "--color-scheme", "system", "--require-high-contrast",
                 "--scales", "1.0", "--platform", "offscreen")
        assert r.returncode == 1, (r.returncode, r.stdout, r.stderr)
        assert "desktop backstop" not in r.stderr, r.stderr
        assert "high_contrast" in r.stdout + r.stderr, (r.stdout, r.stderr)
        assert not out.exists() or list(out.iterdir()) == [], list(out.iterdir())
        capture = _module()
        names = ["a_100.png", "a_100.widgets.json", "b_100.png"]
        real, calls, plan = capture.shutil.move, {}, {"first": 2, "stuck": None}

        def move(source, target):
            name = os.path.basename(source)
            calls[name] = calls.get(name, 0) + 1
            if calls[name] <= plan["first"] or name == plan["stuck"]:
                raise PermissionError(13, "Access is denied")
            return real(source, target)

        capture.shutil.move = move
        try:
            for label, stuck, want in (("flaky", None, 0), ("stuck", "b_100.png", 1)):
                held, moved = tmp_path / (label + "_held"), tmp_path / (label + "_out")
                held.mkdir()
                for name in names:
                    (held / name).write_text(name, encoding="utf-8")
                calls.clear()
                plan["stuck"] = stuck
                capsys.readouterr()
                assert capture._move_held(str(held), str(moved)) == want, label
                kept = sorted(p.name for p in moved.iterdir()) if moved.is_dir() else []
                err = capsys.readouterr().err
                if stuck is None:
                    assert kept == sorted(names) and list(held.iterdir()) == [], (kept, label)
                    assert calls == {name: 3 for name in names}, calls
                    assert err == "", err
                else:
                    assert kept == [], kept
                    assert calls[stuck] >= 3 and stuck in err, (calls, err)
        finally:
            capture.shutil.move = real
        return
    light, system, bad = tmp_path / "light", tmp_path / "system", tmp_path / "bad"
    r = _cli("fixture", light, "--scales", "1.0", "--platform", "offscreen")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    for stem in stems:
        side = _load(light / (stem + ".widgets.json"))
        assert (side["color_scheme"], side["high_contrast"]) == ("Unknown", False), stem
    r = _cli("fixture", system, "--color-scheme", "system", "--scales", "1.0",
             "--platform", "offscreen")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert "desktop backstop" not in r.stderr, r.stderr
    assert sorted(p.name for p in system.iterdir()) == sorted(
        [s + ".png" for s in stems] + [s + ".widgets.json" for s in stems])
    for stem in stems:
        side = _load(system / (stem + ".widgets.json"))
        assert side["high_contrast"] is False, (stem, side["high_contrast"])
        assert side["color_scheme"] in ("Unknown", "Light", "Dark"), side["color_scheme"]
    r = _cli("fixture", bad, "--color-scheme", "sepia", "--scales", "1.0",
             "--platform", "offscreen")
    assert r.returncode == 2, (r.returncode, r.stdout, r.stderr)
    assert not bad.exists() or list(bad.iterdir()) == [], list(bad.iterdir())


# ---- CS-09 (capture step `7_1`) -----------------------------------------------------------------

DIALOGS_71 = ("about", "welcome", "privacy", "add_configurable", "add_wallhaven",
              "edit_favorite_operations")
ALL_ON_71 = ("add_configurable", "add_wallhaven")
FIT = (640, 312)
ICONS_71 = ("Light", "Dark", "1", "2", "3", "4")
# `GetSystemMetrics(SM_CXSMICON)` at 100, 150, 200 and 300 % (Qt asks Windows for
# this size, `qwindowssystemtrayicon.cpp:362` at `v6.12.1`)
ICON_SIZES_71 = (16, 24, 32, 48)
WIDGET_KEYS_71 = WIDGET_KEYS | {"manifest_id", "tooltip", "buddy_of", "focus_index",
                                "in_viewport", "text_clipped"}
TOP_KEYS_71 = TOP_KEYS | {"application_font", "text_size", "text_scale_factor", "high_contrast",
                          "size_hint", "minimum_size_hint", "device_pixel_ratio",
                          "not_captured", "screen", "color_scheme_requested", "palette"}
PALETTE_71 = ("window", "window_text", "base", "text", "button", "button_text", "highlight",
              "highlighted_text")


def _screens_71(fit=True):
    """The (dialog, state) pairs of one scale of a `--step 7_1` run."""
    screens = [(dialog, "defaults") for dialog in DIALOGS_71]
    screens += [(dialog, "all_on") for dialog in ALL_ON_71]
    if fit:
        screens += [(dialog, "fit") for dialog in DIALOGS_71]
    return screens


def _names_71(stems):
    icons = ["tray_icon_%s_%d.png" % (name, px) for name in ICONS_71 for px in ICON_SIZES_71]
    return sorted([s + ".png" for s in stems] + [s + ".widgets.json" for s in stems] + icons)


def _run_71(out, *extra, timeout=TIMEOUT_S):
    r = _cli("7_1", out, *extra, "--platform", "offscreen", timeout=timeout)
    files = {p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {}
    return r, files


def _inside(inner, outer, slack=0):
    return (inner[0] >= outer[0] - slack and inner[1] >= outer[1] - slack
            and inner[0] + inner[2] <= outer[0] + outer[2] + slack
            and inner[1] + inner[3] <= outer[1] + outer[3] + slack)


def _crossings(rects):
    """The pairs of `[x, y, w, h]` rectangles that share area while neither lies inside the
    other. The sidecar holds no parent key: a child lies inside its parent, two siblings
    share no area, so a pair that crosses is two siblings that intersect or a child that
    leaves its parent."""
    out = []
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            if _intersections([a, b]) and not _inside(a, b) and not _inside(b, a):
                out.append((a, b))
    return out


def _sweep_failures(side, png_size):
    """The sweep checks on one dialog sidecar; one line per defect."""
    out, scale = [], side["scale"]
    if side["device_pixel_ratio"] != scale:
        out.append("device_pixel_ratio %r" % side["device_pixel_ratio"])
    if tuple(side["image_size"]) != tuple(png_size):
        out.append("image_size %r, the PNG is %r" % (side["image_size"], png_size))
    top = [0, 0, side["image_size"][0] / scale, side["image_size"][1] / scale]
    in_view = []
    for w in side["widgets"]:
        name = w["objectName"] or w["class"]
        if w["text_clipped"] is not False:
            out.append("%s: text_clipped %r" % (name, w["text_clipped"]))
        if w["in_viewport"] is False:
            continue
        in_view.append(w["geometry"])
        if w["geometry"][2] <= 0 or w["geometry"][3] <= 0:
            out.append("%s: empty rectangle %r" % (name, w["geometry"]))
        elif not _inside(w["geometry"], top, slack=1):
            out.append("%s: %r outside the top-level %r" % (name, w["geometry"], top))
    out += ["crossing rectangles %r and %r" % pair for pair in _crossings(in_view)]
    if not side["widgets"]:
        out.append("no widget")
    return out


def _fit_failures(side, in_page=()):
    """The fit checks on one `fit` sidecar; one line per defect. A `QPushButton` entry
    is in view without scrolling: `in_viewport` True and its rectangle inside 640 × 312
    logical px, the image. `in_page` names the buttons that are controls of a scroll page:
    the rule covers the dialog's button row, below the scroll area, and a page control out
    of view is reached by the page's scroll bar."""
    out, scale = [], side["scale"]
    if side.get("screen") != list(FIT):
        out.append("screen %r is not %r" % (side.get("screen"), list(FIT)))
    hint = side["minimum_size_hint"]
    if hint[0] > FIT[0] or hint[1] > FIT[1]:
        out.append("minimum_size_hint %r over %r" % (hint, FIT))
    want = [FIT[0] * scale, FIT[1] * scale]
    if any(abs(got - px) > 1 for got, px in zip(side["image_size"], want)):
        out.append("image_size %r is not %r" % (side["image_size"], want))
    for w in side["widgets"]:
        if (w["class"] == "QPushButton" and w["in_viewport"] is not True
                and w["objectName"] not in in_page):
            out.append("%s: button outside the viewport" % (w["objectName"] or w["class"]))
        if w["in_viewport"] is False:
            continue
        if not _inside(w["geometry"], [0, 0, FIT[0], FIT[1]]):
            out.append("%s: %r outside %r" % (w["objectName"] or w["class"], w["geometry"], FIT))
        if w["text_clipped"] is not False:
            out.append("%s: text_clipped" % (w["objectName"] or w["class"]))
    return out


def _focus_failures(widgets):
    """Consecutive widgets of the focus chain against reading order. A widget
    comes later when it starts below the bottom of the one before, or shares rows with it
    and starts to its right. A pair is read only when both widgets are in view: the
    rectangle of a widget scrolled out of its viewport (`in_viewport` False) is no place on
    the screen, and the button row sits below the scroll area.
    Returns `(lines, skipped)`: one line per defect and the count of pairs not read."""
    chain = sorted((w for w in widgets if w["focus_index"] is not None),
                   key=lambda w: w["focus_index"])
    out, skipped = [], 0
    if [w["focus_index"] for w in chain] != list(range(len(chain))):
        out.append("focus_index values %r" % [w["focus_index"] for w in chain])
    for a, b in zip(chain, chain[1:]):
        if a.get("in_viewport") is False or b.get("in_viewport") is False:
            skipped += 1
            continue
        (ax, ay, _aw, ah), (bx, by, _bw, bh) = a["geometry"], b["geometry"]
        below = by >= ay + ah
        same_rows = by < ay + ah and ay < by + bh
        if not (below or (same_rows and bx > ax)):
            out.append("%s %r before %s %r" % (a["objectName"], a["geometry"],
                                               b["objectName"], b["geometry"]))
    return out, skipped


def _focus_skips(sides):
    """{stem: skipped pairs} over the `defaults` and `all_on` sidecars of `sides`
    ({stem: sidecar}) that skip a pair: at its natural size a dialog shows every widget
    of its focus chain, so each pair is read there."""
    return {stem: count for stem, side in sides.items()
            if side["state"] in ("defaults", "all_on")
            and (count := _focus_failures(side["widgets"])[1])}


@pytest.fixture(scope="module")
def sweep_71(tmp_path_factory):
    """One `--step 7_1 --scales <the seven>` run, shared by [sweep], [fit], [focus], [keys]
    and [tray_icons]: (the completed process, {file name: Path})."""
    return _run_71(tmp_path_factory.mktemp("step71_sweep"), "--scales",
                   ",".join(str(s) for s in SWEEP), timeout=300)


def _sides_71(run, states, scales=SWEEP, suffix="", fit=True, only=None):
    """{stem: (sidecar, PNG path, scale)} for `states` (at the scale `only`, when given) of
    a run over `scales` that exited 0. The run's file set is checked first: every screen of
    `_screens_71(fit)` at every scale, with the six tray icons, and no other file."""
    r, files = run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    stems = {"%s_main_%s_%d%s" % (dialog, state, round(scale * 100), suffix): (state, scale)
             for dialog, state in _screens_71(fit) for scale in scales}
    assert sorted(files) == _names_71(stems), sorted(set(files) ^ set(_names_71(stems)))
    return {stem: (_load(files[stem + ".widgets.json"]), files[stem + ".png"], scale)
            for stem, (state, scale) in stems.items()
            if state in states and only in (None, scale)}


def _fit_fixture(minimum):
    """The `fit` sidecar fields of a fixture dialog whose one child has `minimum` size."""
    from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout

    dialog = QDialog()
    label = QLabel("fixture", dialog)
    label.setMinimumSize(*minimum)
    QVBoxLayout(dialog).addWidget(label)
    dialog.resize(*FIT)
    pixmap, hint = dialog.grab(), dialog.minimumSizeHint()
    dialog.deleteLater()
    return {"scale": 1.0, "screen": list(FIT),
            "minimum_size_hint": [hint.width(), hint.height()],
            "image_size": [pixmap.width(), pixmap.height()], "widgets": []}


@pytest.mark.timeout(400)
@pytest.mark.parametrize("case", ["sweep", "fit", "focus", "keys", "tray_icons"])
def test_cs09_step_7_1(case, sweep_71):
    """CS-09, on one `--step 7_1` run over the seven sweep scales: per scale six
    `<dialog>_main_defaults`, the `all_on` state of the two add dialogs (the state while
    `validate` runs) and six `<dialog>_main_fit`, with 24 `tray_icon_<name>_<px>.png`.
    [sweep] control first on planted data (two crossing rectangles → 1 pair; a child inside
    its parent → 0; a clipped text and a rectangle outside the top-level → 2 lines); then
    the sweep checks on every `defaults` and `all_on` sidecar, and no PNG of one
    color. [fit] known-bad first: a fixture dialog with a 700 × 400 minimum, grabbed at
    `resize(640, 312)`, fails on `minimum_size_hint` and on the image size, one with a
    100 × 50 minimum passes and the same on an 800 × 800 screen fails on `screen`; then the
    fit checks on every `fit` sidecar, `screen` `[640, 312]` in each (the screen from the
    config file); planted entries: a `QPushButton` with `in_viewport` False → 1
    line, one that leaves 640 × 312 → 1 line, one inside and a label out of view → 0; every
    `fit` sidecar, six dialogs × seven scales, holds at least one `QPushButton` entry and
    each has `in_viewport` True and a rectangle inside the image. [focus]
    control first (a chain that goes up the screen → 1 line; with the first widget scrolled
    out of view → 0 lines and 1 skipped pair; with every widget in view → 1; with the
    middle widget out of view → 2 skipped pairs; a `defaults` fixture sidecar that skips
    a pair is named by `_focus_skips`, a `fit` one is not); then `focus_index` order
    equals reading order in every sidecar at 1.0, no `defaults` or `all_on` sidecar at
    1.0 skips a pair, and each dialog numbers at least one
    widget. [keys] every sidecar holds the top-level keys with `size_hint`,
    `minimum_size_hint` and `screen` as two positive integers, `color_scheme_requested`
    `light`, `palette` with the eight roles of `PALETTE_71` as `#rrggbb` and
    `not_captured` naming `all_on` for the
    four dialogs with no such state; every widget holds the six keys of `WIDGET_KEYS_71`,
    typed; `manifest_id` is the `objectName` for a name of the dialog's manifest entries and
    hand rows, else null; `internet_enabled` carries the manifest tooltip; `application_font`
    is Segoe UI 9.0 pt. [tray_icons] 24 PNG files, six names at 16, 24,
    32 and 48 px, each of its size and none of one color. [sweep] also: no
    `QScrollBar` entry lies inside `text` of Edit Favorite Operations."""
    if case == "sweep":
        assert len(_crossings([[0, 0, 10, 10], [5, 5, 10, 10]])) == 1
        assert _crossings([[0, 0, 100, 100], [5, 5, 10, 10], [50, 50, 10, 10]]) == []
        planted = {"scale": 1.0, "device_pixel_ratio": 1.0, "image_size": [100, 50], "widgets": [
            {"objectName": "a", "class": "QLabel", "geometry": [0, 0, 50, 20],
             "text_clipped": True, "in_viewport": True},
            {"objectName": "b", "class": "QLabel", "geometry": [60, 0, 50, 20],
             "text_clipped": False, "in_viewport": True},
            {"objectName": "c", "class": "QLabel", "geometry": [0, 900, 50, 20],
             "text_clipped": False, "in_viewport": False}]}
        assert len(_sweep_failures(planted, (100, 50))) == 2, _sweep_failures(planted, (100, 50))
        failures = {}
        for stem, (side, png, scale) in _sides_71(sweep_71, ("defaults", "all_on")).items():
            assert side["scale"] == scale, (stem, side["scale"])
            found = _sweep_failures(side, _png_size(png))
            if _uniform(png):
                found.append("one color")
            if side["dialog"] == "edit_favorite_operations":
                box = [w["geometry"] for w in side["widgets"] if w["objectName"] == "text"]
                assert len(box) == 1, (stem, box)
                found += ["scroll bar %r inside text" % w["geometry"] for w in side["widgets"]
                          if w["class"] == "QScrollBar" and _inside(w["geometry"], box[0])]
            if found:
                failures[stem] = found
        assert failures == {}, failures
        return
    if case == "fit":
        bad = _fit_failures(_fit_fixture((700, 400)))
        assert len(bad) == 2 and bad[0].startswith("minimum_size_hint"), bad
        assert _fit_failures(_fit_fixture((100, 50))) == []
        other = _fit_failures(dict(_fit_fixture((100, 50)), screen=[800, 800]))
        assert len(other) == 1 and other[0].startswith("screen"), other
        low = {"objectName": "low", "class": "QPushButton", "geometry": [500, 300, 80, 24],
               "in_viewport": True, "text_clipped": False}
        below = dict(low, objectName="below", geometry=[500, 400, 80, 24], in_viewport=False)
        planted = _fit_failures(dict(_fit_fixture((100, 50)), widgets=[
            below, low, dict(low, objectName="ok", geometry=[500, 280, 80, 24]),
            dict(below, objectName="label", **{"class": "QLabel"})]))
        assert planted == ["below: button outside the viewport",
                           "low: [500, 300, 80, 24] outside (640, 312)"], planted
        sides = _sides_71(sweep_71, ("fit",))
        failures = {stem: found for stem, (side, _png, _scale) in sides.items()
                    if (found := _fit_failures(side))}
        assert failures == {}, failures
        buttons = {stem: sum(w["class"] == "QPushButton" for w in side["widgets"])
                   for stem, (side, _png, _scale) in sides.items()}
        assert all(buttons.values()), buttons
        assert len(buttons) == len(DIALOGS_71) * len(SWEEP), len(buttons)
        return
    if case == "focus":
        up = [{"objectName": "low", "focus_index": 0, "geometry": [0, 100, 50, 20]},
              {"objectName": "high", "focus_index": 1, "geometry": [0, 0, 50, 20]},
              {"objectName": "right", "focus_index": 2, "geometry": [60, 0, 50, 20]},
              {"objectName": "label", "focus_index": None, "geometry": [0, 50, 50, 20]}]
        assert [len(_focus_failures(up)[0]), _focus_failures(up)[1]] == [1, 0], (
            _focus_failures(up))
        scrolled = [dict(w, in_viewport=w["objectName"] != "low") for w in up]
        assert _focus_failures(scrolled) == ([], 1), _focus_failures(scrolled)
        lines, skipped = _focus_failures([dict(w, in_viewport=True) for w in up])
        assert (len(lines), skipped) == (1, 0), (lines, skipped)
        middle = [dict(w, in_viewport=w["objectName"] != "high") for w in up]
        assert _focus_failures(middle) == ([], 2), _focus_failures(middle)
        planted = {"x_main_defaults_100": {"state": "defaults", "widgets": scrolled},
                   "x_main_all_on_100": {"state": "all_on", "widgets": up},
                   "x_main_fit_100": {"state": "fit", "widgets": middle}}
        assert _focus_skips(planted) == {"x_main_defaults_100": 1}, _focus_skips(planted)
        sides = _sides_71(sweep_71, ("defaults", "all_on", "fit"), only=1.0)
        failures = {stem: found for stem, (side, _png, _scale) in sides.items()
                    if (found := _focus_failures(side["widgets"])[0])}
        assert failures == {}, failures
        skips = _focus_skips({stem: side for stem, (side, _png, _scale) in sides.items()})
        assert skips == {}, skips
        numbered = {stem: sum(w["focus_index"] is not None for w in side["widgets"])
                    for stem, (side, _png, _scale) in sides.items() if "_defaults_" in stem}
        assert all(numbered.values()) and len(numbered) == len(DIALOGS_71), numbered
        return
    if case == "tray_icons":
        r, files = sweep_71
        assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
        assert _module().ICON_SIZES == ICON_SIZES_71, _module().ICON_SIZES
        icons = sorted(name for name in files if name.startswith("tray_icon_"))
        assert len(icons) == 24, icons
        for name in ICONS_71:
            for px in ICON_SIZES_71:
                path = files["tray_icon_%s_%d.png" % (name, px)]
                assert _png_size(path) == (px, px), (name, px, _png_size(path))
                assert not _uniform(path), (name, px)
        return
    from tests.qt import _dialogs

    types = {"manifest_id": (str, type(None)), "tooltip": (str, type(None)),
             "buddy_of": (str, type(None)), "focus_index": (int, type(None)),
             "in_viewport": (bool,), "text_clipped": (bool,)}
    tips = {}
    for stem, (side, _png, _scale) in _sides_71(sweep_71, ("defaults", "all_on", "fit")).items():
        assert TOP_KEYS_71 <= set(side), (stem, sorted(TOP_KEYS_71 - set(side)))
        assert (side["step"], side["tab"], side["high_contrast"]) == ("7_1", "main", False), stem
        assert side["color_scheme_requested"] == "light", (stem, side["color_scheme_requested"])
        assert side["application_font"] == {"family": "Segoe UI", "point_size": 9.0}, (
            stem, side["application_font"])
        assert sorted(side["palette"]) == sorted(PALETTE_71), (stem, side["palette"])
        wrong = {k: v for k, v in side["palette"].items()
                 if not (isinstance(v, str) and re.fullmatch("#[0-9a-f]{6}", v))}
        assert wrong == {}, (stem, wrong)
        for key in ("size_hint", "minimum_size_hint", "screen"):
            assert len(side[key]) == 2 and all(type(v) is int and v > 0 for v in side[key]), (
                stem, key, side[key])
        skipped = [row["state"] for row in side["not_captured"]]
        assert skipped == ([] if side["dialog"] in ALL_ON_71 else ["all_on"]), (stem, skipped)
        ids = {row["id"] for row in _dialogs.entries(side["dialog"])}
        for w in side["widgets"]:
            assert WIDGET_KEYS_71 <= set(w), (stem, sorted(WIDGET_KEYS_71 - set(w)))
            wrong = {k: w[k] for k, allowed in types.items() if type(w[k]) not in allowed}
            assert wrong == {}, (stem, w["objectName"], wrong)
            want = w["objectName"] if w["objectName"] in ids else None
            assert w["manifest_id"] == want, (stem, w["objectName"], w["manifest_id"])
            if w["objectName"] == "internet_enabled":
                tips[stem] = w["tooltip"]
    manifest = {row["id"]: row for row in _dialogs.entries("privacy")}
    assert len(tips) == 2 * len(SWEEP), sorted(tips)
    assert set(tips.values()) == {manifest["internet_enabled"]["tooltip"]}, set(tips.values())


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", ["text_sweep", "dark", "text_route"])
def test_cs09_step_7_1_runs(case, tmp_path):
    """CS-09, one run or two per case. [text_sweep] `--text-scales 1.5,2.25 --scales
    1.0,3.0` → exit 0; the eight `defaults` and `all_on` screens per child named with
    `_t150` and `_t225`, no `fit` screen (the fit checks run at text factor 1.0); the sweep
    checks on each; `application_font.point_size` = 9 × the factor and
    `text_size.effective` = the factor; at text factor 2.25 and scale 1.0 every sidecar's
    `minimum_size_hint` lies within 640 × 312 (the button row of
    `BaseDialog.footer` at 20.25 pt). [dark] `--color-scheme dark --scales
    1.0` → exit 0, the file set of one scale, every sidecar `color_scheme_requested` `dark`
    and `color_scheme` `Unknown` (the offscreen platform reports no scheme; a native Dark
    set shows the scheme); the script's `scheme_void` is True for
    (`windows`, `dark`, `Light`) and False for (`offscreen`, `dark`, `Unknown`) and
    (`windows`, `system`, `Light`). [text_route] `--text-scales 2.25` and
    `--own-text-size 225`, both at `--scales 1.0`: `about_main_defaults_100_t225` lists the
    same widgets with equal `geometry` in both, and at least one."""
    if case == "dark":
        run = _run_71(tmp_path / "dark", "--color-scheme", "dark", "--scales", "1.0")
        sides = _sides_71(run, ("defaults", "all_on", "fit"), scales=(1.0,))
        schemes = {stem: (side["color_scheme_requested"], side["color_scheme"])
                   for stem, (side, _png, _scale) in sides.items()}
        assert set(schemes.values()) == {("dark", "Unknown")}, schemes
        void = _module().scheme_void
        assert void("windows", "dark", "Light") is True
        assert void("offscreen", "dark", "Unknown") is False
        assert void("windows", "system", "Light") is False
        return
    if case == "text_route":
        got = {}
        for label, extra in (("system", ["--text-scales", "2.25"]),
                             ("own", ["--own-text-size", "225"])):
            r, files = _run_71(tmp_path / label, *extra, "--scales", "1.0")
            assert r.returncode == 0, (label, r.returncode, r.stdout[-2000:], r.stderr[-2000:])
            side = _load(files["about_main_defaults_100_t225.widgets.json"])
            assert side["text_size"]["effective"] == 2.25, (label, side["text_size"])
            got[label] = [(w["objectName"], w["class"], w["geometry"]) for w in side["widgets"]]
        assert got["system"] and got["system"] == got["own"], got
        return
    run = _run_71(tmp_path / "text", "--text-scales", "1.5,2.25", "--scales", "1.0,3.0",
                  timeout=240)
    failures, over = {}, {}
    for factor in (1.5, 2.25):
        sides = _sides_71((run[0], {n: p for n, p in run[1].items()
                                    if "_t%d." % round(factor * 100) in n
                                    or n.startswith("tray_icon_")}),
                          ("defaults", "all_on"), scales=(1.0, 3.0),
                          suffix="_t%d" % round(factor * 100), fit=False)
        for stem, (side, png, _scale) in sides.items():
            found = _sweep_failures(side, _png_size(png))
            if side["application_font"]["point_size"] != 9 * factor:
                found.append("application_font %r" % side["application_font"])
            if side["text_size"]["effective"] != factor:
                found.append("text_size %r" % side["text_size"])
            hint = side["minimum_size_hint"]
            if (factor, _scale) == (2.25, 1.0) and (hint[0] > FIT[0] or hint[1] > FIT[1]):
                over[stem] = hint
            if found:
                failures[stem] = found
    assert failures == {}, failures
    assert len(run[1]) == (2 * 2 * 2 * len(_screens_71(fit=False))
                           + len(ICONS_71) * len(ICON_SIZES_71)), len(run[1])
    assert over == {}, over  # `minimum_size_hint` within 640 × 312 at text factor 2.25


# ---- CS-10 (capture step `7_2`, Wallpaper page) -------------------------------------------------
# Interface CS-10 fixes:
# - `--step 7_2` writes, per scale, `preferences_wallpaper_defaults`, `preferences_wallpaper_
#   all_on` and `preferences_wallpaper_fit` (PNG and sidecar), `dialog` `preferences`, `tab`
#   `wallpaper`. The dialog is built by `tests/qt/_builder.py` `build_prefs` with the
#   slideshow capability (11 pages) and the Wallpaper page current. `defaults`: the options
#   of a new profile. `all_on`: `wallpaper_auto_rotate` and every filter check box checked.
#   `fit`: the dialog at `resize(640, 312)` on the 640 x 312 screen from the config file, with
#   a status message of at most 60 characters set, so `status_message` is in the picture.
#   CS-10 reads the files whose name starts with `preferences_wallpaper_` and no other file
#   of the run; CS-11 fixes the rest of the step's set.
# - Sidecar: the keys of step `7_1`; `manifest_id` is the `objectName` for an id of
#   `_prefs.entries(DONE_TABS)` and for a filter check box.

PREFS_STATES = ("defaults", "all_on", "fit")


@pytest.fixture(scope="module")
def sweep_72(tmp_path_factory):
    """One `--step 7_2 --scales <the seven>` run, shared by CS-10 [sweep] and [fit]."""
    out = tmp_path_factory.mktemp("step72_sweep")
    r = _cli("7_2", out, "--scales", ",".join(str(s) for s in SWEEP), "--platform",
             "offscreen", timeout=300)
    return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})


def _sides_72(run, state):
    """{stem: (sidecar, PNG path, scale)} of the Preferences Wallpaper screens of `state`."""
    r, files = run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    out = {}
    for scale in SWEEP:
        stem = "preferences_wallpaper_%s_%d" % (state, round(scale * 100))
        assert stem + ".png" in files and stem + ".widgets.json" in files, (
            stem, sorted(n for n in files if n.startswith("preferences_")))
        out[stem] = (_load(files[stem + ".widgets.json"]), files[stem + ".png"], scale)
    return out


def _entry_72(side, name):
    found = [w for w in side["widgets"] if w["objectName"] == name]
    assert len(found) == 1, (side["image"], name, len(found))
    return found[0]


@pytest.mark.timeout(400)
@pytest.mark.parametrize("case", ["sweep", "fit"])
def test_cs10_step_7_2_preferences(case, sweep_72):
    """CS-10, on one `--step 7_2` run over the seven sweep scales. [sweep]
    `preferences_wallpaper_defaults` and `_all_on` at each scale: the sweep checks, no
    PNG of one color, `dialog` `preferences`, `tab` `wallpaper`, the top-level keys of
    step `7_1`;
    `wallpaper_auto_rotate`, `wallpaper_display_mode`, `save` and at least seven filter
    check boxes are listed with their `manifest_id`; in `defaults` no filter box is checked
    and `status_message` is not listed; in `all_on` `wallpaper_auto_rotate` and every filter
    box are checked; in both no widget entry has `in_viewport` False (the natural size
    shows the whole Wallpaper page). [fit] `preferences_wallpaper_fit` at
    each scale: the fit checks
    (`minimum_size_hint` within 640 x 312, the image 640 x 312 x scale, `screen` `[640,
    312]`, every `QPushButton` in view); `save`, `status_message` and the `QTabBar` lie
    inside 640 x 312 with `in_viewport` True, and so do the tab bar's `ScrollLeftButton` and
    `ScrollRightButton`, each listed once (the route to the tabs out of view); every listed
    Wallpaper control that is in view lies inside the rectangle of the page `effects_box`,
    and the page lies inside 640 x 312 between the tab bar and `status_message`."""
    if case == "sweep":
        failures = {}
        for state in ("defaults", "all_on"):
            for stem, (side, png, scale) in _sides_72(sweep_72, state).items():
                assert TOP_KEYS_71 <= set(side), (stem, sorted(TOP_KEYS_71 - set(side)))
                assert (side["step"], side["dialog"], side["tab"], side["state"],
                        side["scale"]) == ("7_2", "preferences", "wallpaper", state, scale), stem
                found = _sweep_failures(side, _png_size(png))
                if _uniform(png):
                    found.append("one color")
                filters = [w for w in side["widgets"] if w["class"] == "QCheckBox"
                           and w["objectName"].startswith("filter_")]
                rotate = _entry_72(side, "wallpaper_auto_rotate")
                for w in filters + [rotate, _entry_72(side, "wallpaper_display_mode"),
                                    _entry_72(side, "save")]:
                    if w["manifest_id"] != w["objectName"]:
                        found.append("%s: manifest_id %r" % (w["objectName"], w["manifest_id"]))
                if len(filters) < 7:
                    found.append("%d filter check boxes" % len(filters))
                found += ["%s: in_viewport False" % (w["objectName"] or w["class"])
                          for w in side["widgets"] if w["in_viewport"] is False]
                checked = [w["checked"] for w in filters]
                if state == "defaults":
                    if any(checked) or rotate["checked"] is not True:
                        found.append("defaults: %r, rotate %r" % (checked, rotate["checked"]))
                    if any(w["objectName"] == "status_message" for w in side["widgets"]):
                        found.append("status_message listed with no message")
                elif not all(checked) or rotate["checked"] is not True:
                    found.append("all_on: %r, rotate %r" % (checked, rotate["checked"]))
                if found:
                    failures[stem] = found
        assert failures == {}, failures
        return
    failures = {}
    for stem, (side, _png, _scale) in _sides_72(sweep_72, "fit").items():
        found = _fit_failures(side)
        whole = [0, 0, FIT[0], FIT[1]]
        bars = [w for w in side["widgets"] if w["class"] == "QTabBar"]
        if len(bars) != 1:
            found.append("%d QTabBar entries" % len(bars))
        outside = bars + [_entry_72(side, "save"), _entry_72(side, "status_message")]
        for name in ("ScrollLeftButton", "ScrollRightButton"):  # the route to hidden tabs
            buttons = [w for w in side["widgets"] if w["objectName"] == name]
            if len(buttons) != 1:
                found.append("%d %s entries" % (len(buttons), name))
            outside += buttons
        for w in outside:
            if w["in_viewport"] is not True or not _inside(w["geometry"], whole):
                found.append("%s: %r not in view" % (w["objectName"] or w["class"],
                                                    w["geometry"]))
        page = _entry_72(side, "effects_box")
        if not _inside(page["geometry"], whole):
            found.append("effects_box: %r outside %r" % (page["geometry"], FIT))
        if bars and not (bars[0]["geometry"][1] + bars[0]["geometry"][3] <= page["geometry"][1]
                         and page["geometry"][1] + page["geometry"][3]
                         <= _entry_72(side, "status_message")["geometry"][1]):
            found.append("effects_box %r is not between the tab bar and status_message"
                         % page["geometry"])
        controls = [w for w in side["widgets"]
                    if w["objectName"].startswith(("wallpaper_", "filter_"))]
        if not controls:
            found.append("no Wallpaper control listed")
        found += ["%s: %r outside the page %r" % (w["objectName"], w["geometry"],
                                                  page["geometry"])
                  for w in controls
                  if w["in_viewport"] and not _inside(w["geometry"], page["geometry"], slack=1)]
        if found:
            failures[stem] = found
    assert failures == {}, failures


# ---- CS-11 (capture step `7_2` whole) -----------------------------------------------------------
# Interface CS-11 fixes:
# - The file set of a `--step 7_2` run, per scale: the set of `--step 7_1` (the screens of
#   `_screens_71` and, once a run, the 24 tray icon files) and `preferences_<tab>_<state>` for
#   the tabs `general` and `wallpaper` in the states `defaults`, `all_on` and `fit`; no other
#   file. A text-size child writes no `fit` screen.
# - `preferences_general_*`: the dialog of CS-10 with the General page current, `tab`
#   `general`. `defaults`: a new profile, no `sources` row selected. `all_on`: `autostart`,
#   `change_enabled`, `change_on_start` and `internet_enabled` checked, every `sources` row
#   enabled and the first row selected. `state_values` holds the four check states by id,
#   `sources` (one `[enabled, type]` per row) and `sources_selected` (row numbers).
# - Sidecar: `manifest_id` is the `objectName` for an id of `_prefs.entries(DONE_TABS)`; the
#   four text size ids carry null. `not_captured` of each `preferences_general_*` sidecar is
#   empty: each menu is a screen.
# - `_capture_preferences` loops over the pages of `STEP_TABS[step]`:
#   `all_on` checks every `QCheckBox` of the page but those of `ALL_ON_OFF`
#   (`text_size_system`) and every check cell of an item view of the page, on a
#   dialog no grab has painted.
# Menu screens and size keys:
# - The file set gains `preferences_general_<state>` for the four states of `MENUS_72`, per
#   scale, from each child that takes `defaults`: `QMenu.grab()` of `add_menu` with
#   `internet_enabled` checked and unchecked, and of `remove_menu` with the row of the type
#   `online` and with the Favorites row selected. `widgets`: one entry per menu entry with
#   `objectName`, `text`, `tooltip` and `enabled`. `state_values`: `internet_enabled`, or
#   `sources_selected` and `selected_type`. The rig's file holds one `online` row.
# - Sidecar keys: `size` and `requested_size` (`[w, h]`, logical; equal offscreen),
#   `resize_log` on a dialog (`_sized(app, top, size)`: `requested_size`, `created`, `first`,
#   `settled` and, after a capped first resize, `second`); per widget `orientation`
#   (`horizontal` or `vertical` on a `QScrollBar`, else null) and `cells_clipped` (on an
#   item view, else null).
# Clipped cells, menu state and quote source ids:
# - `_cells_clipped(view)` reads the paint: a cell with display text, outside the stretched
#   last section, is listed when the delegate's paint into the cell's rectangle differs,
#   inside the cell's width, from its paint into a rectangle twice as wide.
# - A menu sidecar carries `menu_enabled` (`QMenu.isEnabled()`), and a menu entry's `enabled`
#   is `menu.isEnabled() and action.isEnabled()`. The rig's file holds a fourth row, of the
#   type `folder`; the screen `preferences_general_remove_menu_local` (that row selected)
#   stands where `_remove_menu_favorites` stood.
# - `manifest_id` is the `objectName` for a `quote_source_<name>` check box.

TABS_72 = ("general", "wallpaper")
GENERAL_CHECKS = ("autostart", "change_enabled", "change_on_start", "internet_enabled")
GENERAL_CONTROLS = GENERAL_CHECKS + (
    "change_interval_text", "change_interval_time_unit", "sources", "add_button",
    "open_folder", "edit_source", "remove_sources", "use_button", "favorites_folder_chooser")
TEXT_SIZE_72 = ("text_size_system", "text_size_label", "text_size_percent", "text_size_value")
SELECTION_BUTTONS = ("open_folder", "edit_source", "remove_sources", "use_button")
# The menu screens of the General page, taken by each child that takes
# `defaults`; state -> (the entries listed, the entries disabled)
ADD_ENTRIES = ("add_menu_Images", "add_menu_Folders", "add_menu_Sequential Albums (order by "
               "filename)", "add_menu_Sequential Albums (order by date)", "add_menu_separator",
               "add_menu_Local", "add_menu_Online")
REMOVE_ENTRIES = ("remove_menu_keep_files", "remove_menu_delete_files")
MENUS_72 = {"add_menu_on": (ADD_ENTRIES, ()),
            "add_menu_off": (ADD_ENTRIES, ("add_menu_Online",)),
            "remove_menu_editable": (REMOVE_ENTRIES, ()),
            # a selection with no editable type: `remove_menu_delete_files` is disabled
            # (`glade_manifest.json` `sensitivity`, `selection_holds_no_editable_type`);
            # the row of the type `folder`, which leaves `remove_sources` enabled
            "remove_menu_local": (REMOVE_ENTRIES, ("remove_menu_delete_files",))}
STEP_TABS_72 = ("general_tab_box", "effects_box")  # the pages of `--step 7_2`


def _short_hint(parent):
    """A delegate whose size hint is half the base hint's width: the column a header in
    `ResizeToContents` sizes from it is narrower than the text its paint needs (the form of
    the defect a size-hint compare cannot see)."""
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QStyledItemDelegate

    class ShortHint(QStyledItemDelegate):
        def sizeHint(self, option, index):
            hint = super().sizeHint(option, index)
            return QSize(hint.width() // 2, hint.height())

    return ShortHint(parent)


def _cells_controls(clipped, view, column=1):
    """The clipped-cell controls on `view`, whose header is in `ResizeToContents`
    with a stretched last section; `clipped` is the capture script's `_cells_clipped`.
    Returns `(whole, half, short, wanted, after)`: the key as the view stands; with `column`
    fixed at half the larger of its two hints; with a `_short_hint` delegate on `column`
    and the sections sized again; the `[row, column]` cells whose text is wider than
    `column` then is; and the key with the first delegate back. The view ends as it began."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHeaderView

    header, model = view.horizontalHeader(), view.model()
    contents = QHeaderView.ResizeMode.ResizeToContents
    header.resizeSections(contents)
    whole = clipped(view)
    hint = max(header.sectionSizeHint(column), view.sizeHintForColumn(column))
    header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
    header.resizeSection(column, hint // 2)
    half = clipped(view)
    header.setSectionResizeMode(column, contents)
    delegate = _short_hint(view)
    view.setItemDelegateForColumn(column, delegate)
    header.resizeSections(contents)
    short = clipped(view)
    metrics = view.fontMetrics()
    wanted = [[row, column] for row in range(model.rowCount())
              if metrics.horizontalAdvance(str(model.index(row, column).data(
                  Qt.ItemDataRole.DisplayRole) or "")) > view.columnWidth(column)]
    view.setItemDelegateForColumn(column, None)
    delegate.deleteLater()
    header.resizeSections(contents)
    return whole, half, short, wanted, clipped(view)


def _styles():
    """The styles the clipped-cell controls run under: the application's (None; `fusion`
    offscreen) and, where the host has it, `windows11`, the style of a named run and of
    `QT_STYLE_OVERRIDE=windows11`, set on the view and its header."""
    from PySide6.QtWidgets import QStyleFactory

    return [None] + [QStyleFactory.create(key) for key in QStyleFactory.keys()
                     if key.lower() == "windows11"]


def _cells_table():
    """An unshown `QTableView` of three rows in the form of the `sources` view: a check
    cell, a type, a location; the header in `ResizeToContents`, the last section
    stretched."""
    from PySide6.QtGui import QStandardItem, QStandardItemModel
    from PySide6.QtWidgets import QHeaderView, QTableView

    view = QTableView()
    model = QStandardItemModel(0, 3, view)
    model.setHorizontalHeaderLabels(["Enabled", "Type", "Location"])
    for kind in ("favorites", "fetched", "online"):
        check = QStandardItem()
        check.setCheckable(True)
        model.appendRow([check, QStandardItem(kind), QStandardItem("The %s folder" % kind)])
    view.setModel(model)
    view.verticalHeader().hide()
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    view.horizontalHeader().setStretchLastSection(True)
    view.resize(480, 200)
    return view


def _page_bar_failures(side, page_id, controls):
    """The page scroll bar check on one Preferences `fit` sidecar, any page: the scroll bar
    rules of `_scroll_failures`, and the page's vertical bar is in view when an entry of
    `controls` (the page's controls as listed) is out of view."""
    below = [w for w in controls if w["in_viewport"] is False]
    return _scroll_failures(side, page_id, needs_bar=bool(below))


def _names_72(scales, suffix="", fit=True):
    """The sorted file names of a `--step 7_2` run over `scales`."""
    states = PREFS_STATES if fit else STATES
    stems = ["preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
             for tab in TABS_72 for state in states for scale in scales]
    stems += ["preferences_general_%s_%d%s" % (state, round(scale * 100), suffix)
              for state in MENUS_72 for scale in scales]
    stems += ["%s_main_%s_%d%s" % (dialog, state, round(scale * 100), suffix)
              for dialog, state in _screens_71(fit) for scale in scales]
    return _names_71(stems)


def _sides_prefs(run, states, scales=SWEEP, suffix="", fit=True, tabs=TABS_72, only=None):
    """{stem: (sidecar, PNG path, scale)} of the Preferences screens of `tabs` in `states`
    (at the scale `only`, when given) of a `7_2` run over `scales` that exited 0. The run's
    file set is checked first against `_names_72`."""
    r, files = run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    names = _names_72(scales, suffix, fit)
    assert sorted(files) == names, sorted(set(files) ^ set(names))[:12]
    out = {}
    for tab in tabs:
        for state in states:
            for scale in scales:
                if only not in (None, scale):
                    continue
                stem = "preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
                out[stem] = (_load(files[stem + ".widgets.json"]), files[stem + ".png"], scale)
    return out


# tab -> (page id, the headings of the page) for the indent check
HEADINGS_72 = {"general": ("general_tab_box", ("label4", "label_images", "label6")),
               "wallpaper": ("effects_box", ("label58", "label14"))}


def _indent_failures(side, tab, pages=None):
    """Every control of the page of `tab` starts right of the heading above it. A control is
    an entry inside the page's rectangle with a `manifest_id` or a text size id; the page
    and its headings are no controls. `pages`: the table of the step, `HEADINGS_72` by
    default."""
    page_id, headings = (HEADINGS_72 if pages is None else pages)[tab]
    page = _entry_72(side, page_id)["geometry"]
    heads = sorted((_entry_72(side, name)["geometry"] for name in headings),
                   key=lambda g: g[1])
    out = []
    for w in side["widgets"]:
        name, rect = w["objectName"], w["geometry"]
        if (name == page_id or name in headings or not _inside(rect, page, slack=1)
                or not (w["manifest_id"] or name in TEXT_SIZE_72)):
            continue
        above = [g for g in heads if g[1] <= rect[1]]
        if not above:
            out.append("%s: no heading above %r" % (name, rect))
        elif rect[0] <= above[-1][0]:
            out.append("%s: x %d is not right of its heading at x %d"
                       % (name, rect[0], above[-1][0]))
    return out


def _general_failures(side, state):
    """The General rules of CS-11 [sweep] on one `defaults` or `all_on` sidecar."""
    out = []
    for name in GENERAL_CONTROLS:
        if _entry_72(side, name)["manifest_id"] != name:
            out.append("%s: manifest_id %r" % (name, _entry_72(side, name)["manifest_id"]))
    out += ["%s: manifest_id %r" % (name, _entry_72(side, name)["manifest_id"])
            for name in TEXT_SIZE_72 if _entry_72(side, name)["manifest_id"] is not None]
    out += ["%s: in_viewport False" % (w["objectName"] or w["class"])
            for w in side["widgets"] if w["in_viewport"] is False]
    checks = {name: _entry_72(side, name)["checked"] for name in GENERAL_CHECKS}
    buttons = {name: _entry_72(side, name)["enabled"] for name in SELECTION_BUTTONS}
    values = side["state_values"]
    if {name: values.get(name) for name in GENERAL_CHECKS} != checks:
        out.append("state_values %r, the check boxes %r" % (values, checks))
    if state == "defaults":
        want = dict.fromkeys(GENERAL_CHECKS, False)
        want.update(change_enabled=True, internet_enabled=True)
        if checks != want or any(buttons.values()) or values.get("sources_selected") != []:
            out.append("defaults: %r, buttons %r, selected %r"
                       % (checks, buttons, values.get("sources_selected")))
    else:
        rows = values.get("sources") or []
        if (not all(checks.values()) or not rows or not all(row[0] for row in rows)
                or values.get("sources_selected") != [0]
                or not (buttons["open_folder"] and buttons["use_button"])):
            out.append("all_on: %r, rows %r, selected %r, buttons %r"
                       % (checks, rows, values.get("sources_selected"), buttons))
    # `all_on` leaves `text_size_system` unchecked, the slider enabled
    system = _entry_72(side, "text_size_system")["checked"]
    slider = _entry_72(side, "text_size_percent")["enabled"]
    if (system, slider, values.get("text_size_system")) != (
            state == "defaults", state != "defaults", state == "defaults"):
        out.append("%s: text_size_system %r (state_values %r), text_size_percent enabled %r"
                   % (state, system, values.get("text_size_system"), slider))
    # one row of an editable type and one of the type `folder`; no cell of the view is
    # clipped
    for kind in ("online", "folder"):
        if kind not in [row[1] for row in values.get("sources") or []]:
            out.append("no row of the type %s: %r" % (kind, values.get("sources")))
    if _entry_72(side, "sources").get("cells_clipped") != []:
        out.append("sources: cells_clipped %r" % _entry_72(side, "sources").get("cells_clipped"))
    return out


def _scroll_failures(side, page_id, needs_bar=True):
    """The scroll bar check on one Preferences `fit` sidecar: each `QScrollBar` entry names
    its orientation, none is horizontal, and with `needs_bar` a vertical one of the page
    `page_id` is in view (the route to the page's controls below the fold)."""
    page = _entry_72(side, page_id)["geometry"]
    out, vertical = [], []
    for w in side["widgets"]:
        if w["class"] != "QScrollBar":
            continue
        if w.get("orientation") not in ("horizontal", "vertical"):
            out.append("QScrollBar at %r: orientation %r" % (w["geometry"], w.get("orientation")))
        elif w["orientation"] == "horizontal":
            out.append("horizontal scroll bar at %r" % w["geometry"])
        elif (w["in_viewport"] is True and _inside(w["geometry"], page)
              and w["geometry"][3] >= page[3] - 4):
            vertical.append(w)
    if needs_bar and not vertical:
        out.append("%s: no vertical scroll bar of the page in view" % page_id)
    return out


def _size_failures(side):
    """The top-level has the size the capture asked for."""
    if side.get("requested_size") is None or side.get("size") != side["requested_size"]:
        return ["size %r, requested_size %r" % (side.get("size"), side.get("requested_size"))]
    return []


def _menu_failures(side, state):
    """The menu checks on the sidecar of one menu screen of `MENUS_72`. The menu itself is
    enabled (a menu whose parent button is disabled draws every
    entry disabled, and no user opens it)."""
    names, disabled = MENUS_72[state]
    out, entries = [], side["widgets"]
    if side.get("menu_enabled") is not True:
        out.append("menu_enabled %r" % side.get("menu_enabled"))
    if [e["objectName"] for e in entries] != list(names):
        out.append("entries %r" % [e["objectName"] for e in entries])
    for e in entries:
        if e["kind"] == "separator":
            continue
        if not e["text"] or "tooltip" not in e:
            out.append("%s: text %r, tooltip %r" % (e["objectName"], e["text"], e.get("tooltip")))
        if e["enabled"] is not (e["objectName"] not in disabled):
            out.append("%s: enabled %r" % (e["objectName"], e["enabled"]))
        if state.startswith("add_menu") and e.get("tooltip") in (None, "", e["text"]):
            out.append("%s: tooltip %r" % (e["objectName"], e.get("tooltip")))
    return out


@pytest.mark.timeout(400)
@pytest.mark.parametrize("case", ["sweep", "fit", "focus"])
def test_cs11_step_7_2(case, sweep_72):
    """CS-11, on the `--step 7_2` run over the seven sweep scales that CS-10 reads.
    The file set is `_names_72`: per scale the screens of `7_1` and six Preferences
    screens, with the 24 tray icon files. [sweep] `preferences_general_defaults` and
    `_all_on` at each scale: the sweep checks, no PNG of one color, `dialog`
    `preferences`, `tab` `general`, the top-level keys of step `7_1`; the 13 upstream
    controls are
    listed with their `manifest_id`, the four text size ids with null; no widget entry has
    `in_viewport` False; `defaults`: `change_enabled` and `internet_enabled` checked,
    `autostart` and `change_on_start` not, no row selected, the four selection buttons
    disabled; `all_on`: the four checked, every `sources` row enabled, row 0 selected,
    `open_folder` and `use_button` enabled; `text_size_system` checked and
    `text_size_percent` disabled in `defaults`, unchecked and enabled in `all_on`; a row
    of the type `online` and one of the type `folder`; `cells_clipped`
    of `sources` empty, the key reading the paint (controls
    under the application style and `windows11`: the Type column at half its hint lists its
    cells, and so does a column sized from a hint under its text); each menu sidecar has
    `menu_enabled` True (a planted False gives one line) and the second remove-menu
    screen is `remove_menu_local`, the `folder` row selected;
    `size` equals `requested_size` (control: `_sized` on a top-level whose first
    resize is capped resizes once more); `not_captured` empty and the four menu screens of
    `MENUS_72` at each scale with their entries, texts, tooltips and enabled states;
    `STEP_TABS["7_2"]` is the two pages, `_prefs_state` loops over
    `STEP_TABS[args.step]` and the script holds no `DONE_TABS` name. Control:
    a planted `defaults` sidecar with `autostart` checked gives one line. On the General
    and the Wallpaper sidecars each control starts right of the heading above it
    (control: a planted control at its heading's x gives one line). [fit]
    `preferences_general_fit` at each scale: the fit checks, where a button of
    `GENERAL_CONTROLS` may be out of view inside the page (control: a planted sidecar with
    `use_button` out of view gives no line with `in_page` and one without; `save` out of
    view gives one line); `save`, `status_message`
    and the `QTabBar` in view inside 640 x 312; the page `general_tab_box` inside 640 x
    312 between the tab bar and `status_message`; every General control in view lies
    inside the page; each `QScrollBar` entry of both pages names its `orientation`, none is
    horizontal, a page with a control out of view shows its vertical bar (both pages have
    one at 640 x 312; planted control), and `text_size_value` is
    in view with `text_clipped` False (planted control). [focus] the
    Preferences sidecars of both tabs and three states at
    1.0: `focus_index` order equals reading order; no `defaults` or `all_on` sidecar skips
    a pair; each numbers at least two widgets."""
    if case == "sweep":
        def entry(name, **over):
            return dict({"objectName": name, "class": "QWidget", "manifest_id": name,
                         "in_viewport": True, "checked": False, "enabled": False,
                         "cells_clipped": []}, **over)

        widgets = [entry(name) for name in GENERAL_CONTROLS]
        widgets += [entry(name, manifest_id=None) for name in TEXT_SIZE_72]
        on = ("change_enabled", "internet_enabled", "text_size_system")
        for w in widgets:
            w["checked"] = w["objectName"] in on
        values = {name: name in on for name in GENERAL_CHECKS + ("text_size_system",)}
        planted = {"image": "planted", "widgets": widgets,
                   "state_values": dict(values, sources=[[True, "fetched"], [False, "online"],
                                                         [False, "folder"]],
                                        sources_selected=[])}
        assert _general_failures(planted, "defaults") == []
        del planted["state_values"]["sources"][2]  # the `folder` row
        assert _general_failures(planted, "defaults") == [
            "no row of the type folder: [[True, 'fetched'], [False, 'online']]"]
        planted["state_values"]["sources"].append([False, "folder"])
        widgets[0]["checked"] = planted["state_values"]["autostart"] = True
        bad = _general_failures(planted, "defaults")
        assert len(bad) == 1 and bad[0].startswith("defaults:"), bad
        widgets[0]["checked"] = planted["state_values"]["autostart"] = False
        _entry_72(planted, "sources")["cells_clipped"] = [[0, 1]]
        assert _general_failures(planted, "defaults") == ["sources: cells_clipped [[0, 1]]"]
        del _entry_72(planted, "sources")["cells_clipped"]
        assert _general_failures(planted, "defaults") == ["sources: cells_clipped None"]
        _entry_72(planted, "sources")["cells_clipped"] = []
        _entry_72(planted, "text_size_percent")["enabled"] = True
        assert _general_failures(planted, "defaults")[0].startswith("defaults: text_size_system")
        assert _size_failures({"size": [640, 400], "requested_size": [640, 400]}) == []
        assert len(_size_failures({"size": [533, 400], "requested_size": [640, 400]})) == 1
        assert len(_size_failures({"size": [640, 400]})) == 1
        capture = _module()
        # The key reads the paint. Under each style: whole text → [];
        # the Type column at half its hint → its three cells; the column sized from a hint
        # under the text (a size-hint compare reads [] there) → each cell whose text is wider
        # than the column; the first delegate back → []
        for style in _styles():
            view = _cells_table()
            if style is not None:
                view.setStyle(style)
                view.horizontalHeader().setStyle(style)
            whole, half, short, wanted, after = _cells_controls(capture._cells_clipped, view)
            name = view.style().name()
            assert (whole, after) == ([], []), (name, whole, after)
            assert half == [[0, 1], [1, 1], [2, 1]], (name, half)
            assert wanted and all(cell in short for cell in wanted), (name, short, wanted)
            assert all(cell[1] == 1 for cell in short), (name, short)
            view.deleteLater()
        # a menu sidecar whose menu is disabled gives one line
        menu = {"menu_enabled": True, "widgets": [
            {"objectName": name, "kind": "action", "text": "t", "tooltip": None,
             "enabled": name != "remove_menu_delete_files"} for name in REMOVE_ENTRIES]}
        assert _menu_failures(menu, "remove_menu_local") == []
        menu["menu_enabled"] = False
        assert _menu_failures(menu, "remove_menu_local") == ["menu_enabled False"]
        del menu["menu_enabled"]
        assert _menu_failures(menu, "remove_menu_local") == ["menu_enabled None"]
        # `--step 7_2` reads its own two pages, whatever `DONE_TABS` holds
        assert capture.STEP_TABS["7_2"] == STEP_TABS_72
        assert "DONE_TABS" not in SCRIPT.read_text(encoding="utf-8")
        assert "STEP_TABS[args.step]" in inspect.getsource(capture._prefs_state)

        class Capped:  # a top-level whose first resize the screen caps
            def __init__(self):
                self.sizes = []

            def testAttribute(self, _attribute):
                return False

            def resize(self, width, height):
                self.sizes.append((width if self.sizes else min(width, 533), height))

            def width(self):
                return self.sizes[-1][0]

            def height(self):
                return self.sizes[-1][1]

            def grab(self):
                return None

        class Passes:
            @staticmethod
            def processEvents():
                return None

        top = Capped()
        log = capture._sized(Passes, top, (700, 400))
        assert log == {"requested_size": [700, 400], "created": False, "first": [533, 400],
                       "settled": [533, 400], "second": [700, 400]}, log
        assert (top.width(), top.height()) == (700, 400)

        def placed(name, x, y, manifest_id=True):
            return {"objectName": name, "geometry": [x, y, 80, 20],
                    "manifest_id": name if manifest_id else None}

        page = dict(placed("general_tab_box", 0, 0), geometry=[0, 0, 600, 400])
        indent = {"widgets": [page, placed("label4", 20, 10), placed("autostart", 44, 40),
                              placed("label_images", 20, 100), placed("label6", 20, 300),
                              placed("text_size_value", 300, 70, False)]}
        assert _indent_failures(indent, "general") == []
        indent["widgets"][2]["geometry"][0] = 20
        assert _indent_failures(indent, "general") == [
            "autostart: x 20 is not right of its heading at x 20"]
        failures = {}
        for state in ("defaults", "all_on"):
            sides = _sides_prefs(sweep_72, (state,), tabs=("general",))
            assert len(sides) == len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                assert TOP_KEYS_71 <= set(side), (stem, sorted(TOP_KEYS_71 - set(side)))
                assert (side["step"], side["dialog"], side["tab"], side["state"],
                        side["scale"]) == ("7_2", "preferences", "general", state, scale), stem
                found = _sweep_failures(side, _png_size(png))
                if _uniform(png):
                    found.append("one color")
                found += _general_failures(side, state)
                found += _indent_failures(side, "general") + _size_failures(side)
                if side["not_captured"] != []:  # each menu is a screen
                    found.append("not_captured %r" % side["not_captured"])
                if found:
                    failures[stem] = found
            for stem, (side, _png, _scale) in _sides_prefs(sweep_72, (state,),
                                                           tabs=("wallpaper",)).items():
                found = _indent_failures(side, "wallpaper") + _size_failures(side)
                if found:
                    failures[stem] = found
        for state in MENUS_72:
            sides = _sides_prefs(sweep_72, (state,), tabs=("general",))
            assert len(sides) == len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                found = _menu_failures(side, state) + _size_failures(side)
                if tuple(side["image_size"]) != tuple(_png_size(png)) or _uniform(png):
                    found.append("image_size %r or one color" % side["image_size"])
                if (side["dialog"], side["tab"], side["state"], side["scale"]) != (
                        "preferences", "general", state, scale):
                    found.append("named %r" % [side["dialog"], side["tab"], side["state"]])
                if found:
                    failures[stem] = found
        assert failures == {}, failures
        one = {state: _sides_prefs(sweep_72, (state,), tabs=("general",), only=1.0)[
            "preferences_general_%s_100" % state][0] for state in MENUS_72}
        assert one["add_menu_on"]["state_values"] == {"internet_enabled": True}
        assert one["add_menu_off"]["state_values"] == {"internet_enabled": False}
        picked = [one[state]["state_values"] for state in ("remove_menu_editable",
                                                           "remove_menu_local")]
        assert [p["selected_type"] for p in picked] == ["online", "folder"], picked
        return
    if case == "fit":
        def button(name, in_viewport):
            return {"objectName": name, "class": "QPushButton", "in_viewport": in_viewport,
                    "geometry": [0, 0, 80, 24], "text_clipped": False}

        planted = {"scale": 1.0, "screen": list(FIT), "minimum_size_hint": [100, 100],
                   "image_size": list(FIT),
                   "widgets": [button("save", True), button("use_button", False)]}
        assert _fit_failures(planted, in_page=GENERAL_CONTROLS) == []
        assert _fit_failures(planted) == ["use_button: button outside the viewport"]
        planted["widgets"][0]["in_viewport"] = False
        assert _fit_failures(planted, in_page=GENERAL_CONTROLS) == [
            "save: button outside the viewport"]

        def bar(orientation, geometry):
            return {"objectName": "", "class": "QScrollBar", "orientation": orientation,
                    "in_viewport": True, "geometry": geometry}

        page = {"objectName": "p", "class": "Page", "geometry": [10, 40, 600, 200]}
        scrolled = {"widgets": [page, bar("vertical", [594, 41, 15, 198])]}
        assert _scroll_failures(scrolled, "p") == []
        scrolled["widgets"].append(bar("horizontal", [11, 224, 583, 15]))
        assert _scroll_failures(scrolled, "p") == ["horizontal scroll bar at [11, 224, 583, 15]"]
        scrolled["widgets"][1:] = [bar(None, [594, 41, 15, 198])]
        assert _scroll_failures(scrolled, "p") == [
            "QScrollBar at [594, 41, 15, 198]: orientation None",
            "p: no vertical scroll bar of the page in view"]
        # any page with a control out of view shows its vertical bar
        hidden = dict(button("wallpaper_display_mode", False), **{"class": "QComboBox"})
        cut = {"widgets": [page, hidden]}
        assert _page_bar_failures(cut, "p", [hidden]) == [
            "p: no vertical scroll bar of the page in view"]
        cut["widgets"].append(bar("vertical", [594, 41, 15, 198]))
        assert _page_bar_failures(cut, "p", [hidden]) == []
        assert _page_bar_failures({"widgets": [page]}, "p", [button("save", True)]) == []
        failures, below = {}, 0
        for stem, (side, _png, _scale) in _sides_prefs(sweep_72, ("fit",),
                                                       tabs=("wallpaper",)).items():
            controls = [w for w in side["widgets"]
                        if w["objectName"].startswith(("wallpaper_", "filter_"))]
            below += any(w["in_viewport"] is False for w in controls)
            if _page_bar_failures(side, "effects_box", controls):
                failures[stem] = _page_bar_failures(side, "effects_box", controls)
        assert below == len(SWEEP), below  # the Wallpaper page scrolls at 640 x 312
        sides = _sides_prefs(sweep_72, ("fit",), tabs=("general",))
        assert len(sides) == len(SWEEP)
        for stem, (side, _png, _scale) in sides.items():
            found = _fit_failures(side, in_page=GENERAL_CONTROLS)
            whole = [0, 0, FIT[0], FIT[1]]
            bars = [w for w in side["widgets"] if w["class"] == "QTabBar"]
            if len(bars) != 1:
                found.append("%d QTabBar entries" % len(bars))
            status = _entry_72(side, "status_message")
            outside = bars + [_entry_72(side, "save"), status]
            for name in ("ScrollLeftButton", "ScrollRightButton"):  # the route to hidden tabs
                buttons = [w for w in side["widgets"] if w["objectName"] == name]
                if len(buttons) != 1:
                    found.append("%d %s entries" % (len(buttons), name))
                outside += buttons
            if side["not_captured"] != []:
                found.append("not_captured %r" % side["not_captured"])
            listed = [w for w in side["widgets"] if w["objectName"] in GENERAL_CONTROLS]
            if not any(w["in_viewport"] is False for w in listed):
                found.append("no General control out of view at 640 x 312")
            found += _page_bar_failures(side, "general_tab_box", listed)
            value = _entry_72(side, "text_size_value")
            if (value["in_viewport"], value["text_clipped"]) != (True, False):
                found.append("text_size_value: in_viewport %r, text_clipped %r"
                             % (value["in_viewport"], value["text_clipped"]))
            for w in outside:
                if w["in_viewport"] is not True or not _inside(w["geometry"], whole):
                    found.append("%s: %r not in view" % (w["objectName"] or w["class"],
                                                        w["geometry"]))
            page = _entry_72(side, "general_tab_box")["geometry"]
            if not _inside(page, whole):
                found.append("general_tab_box: %r outside %r" % (page, FIT))
            if bars and not (bars[0]["geometry"][1] + bars[0]["geometry"][3] <= page[1]
                             and page[1] + page[3] <= status["geometry"][1]):
                found.append("general_tab_box %r is not between the tab bar and "
                             "status_message" % page)
            controls = [w for w in side["widgets"] if w["objectName"] in GENERAL_CONTROLS]
            if len(controls) != len(GENERAL_CONTROLS):
                found.append("%d of the 13 General controls listed" % len(controls))
            found += ["%s: %r outside the page %r" % (w["objectName"], w["geometry"], page)
                      for w in controls
                      if w["in_viewport"] and not _inside(w["geometry"], page, slack=1)]
            if found:
                failures[stem] = found
        assert failures == {}, failures
        return
    sides = _sides_prefs(sweep_72, PREFS_STATES, only=1.0)
    assert len(sides) == len(TABS_72) * len(PREFS_STATES), sorted(sides)
    failures = {stem: found for stem, (side, _png, _scale) in sides.items()
                if (found := _focus_failures(side["widgets"])[0])}
    assert failures == {}, failures
    skips = _focus_skips({stem: side for stem, (side, _png, _scale) in sides.items()})
    assert skips == {}, skips
    numbered = {stem: sum(w["focus_index"] is not None for w in side["widgets"])
                for stem, (side, _png, _scale) in sides.items()}
    assert all(count >= 2 for count in numbered.values()), numbered


@pytest.mark.timeout(400)
@pytest.mark.parametrize("case", ["text_sweep", "dark"])
def test_cs11_step_7_2_runs(case, tmp_path):
    """CS-11, one run per case. [text_sweep] `--text-scales 1.5,2.25 --scales
    1.0,3.0` → exit 0; per child the `defaults` and `all_on` screens of both Preferences
    tabs and of `7_1`, named with `_t150` and `_t225`, and no `fit` screen; on each
    Preferences sidecar the sweep checks, `application_font.point_size` = 9 × the
    factor and `text_size.effective` = the factor; `text_size_value` reads the factor as a
    percent in both states; at text factor 2.25 and scale 1.0 each
    `minimum_size_hint` lies within 640 × 312 (the tab bar scrolls and each page scrolls).
    [dark] `--color-scheme dark --scales 1.0` → exit 0, the file set of one scale, and
    every Preferences sidecar reads `color_scheme_requested` `dark` and `color_scheme`
    `Unknown` (the dark check offscreen)."""
    def run(out, *extra, timeout=TIMEOUT_S):
        r = _cli("7_2", out, *extra, "--platform", "offscreen", timeout=timeout)
        return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})

    if case == "dark":
        sides = _sides_prefs(run(tmp_path / "dark", "--color-scheme", "dark", "--scales", "1.0",
                                 timeout=240), PREFS_STATES, scales=(1.0,))
        schemes = {stem: (side["color_scheme_requested"], side["color_scheme"])
                   for stem, (side, _png, _scale) in sides.items()}
        assert len(schemes) == 6 and set(schemes.values()) == {("dark", "Unknown")}, schemes
        return
    r, files = run(tmp_path / "text", "--text-scales", "1.5,2.25", "--scales", "1.0,3.0",
                   timeout=360)
    failures, over, count = {}, {}, 0
    for factor in (1.5, 2.25):
        suffix = "_t%d" % round(factor * 100)
        part = {n: p for n, p in files.items()
                if suffix + "." in n or n.startswith("tray_icon_")}
        sides = _sides_prefs((r, part), STATES, scales=(1.0, 3.0), suffix=suffix, fit=False)
        count += len(part) - len(ICONS_71) * len(ICON_SIZES_71)
        for stem, (side, png, scale) in sides.items():
            found = _sweep_failures(side, _png_size(png))
            if side["application_font"]["point_size"] != 9 * factor:
                found.append("application_font %r" % side["application_font"])
            if side["text_size"]["effective"] != factor:
                found.append("text_size %r" % side["text_size"])
            if side["tab"] == "general":  # the slider shows the child's factor
                shown = _entry_72(side, "text_size_value")["text"]
                if shown != "%d %%" % round(factor * 100):
                    found.append("text_size_value %r" % shown)
            hint = side["minimum_size_hint"]
            if (factor, scale) == (2.25, 1.0) and (hint[0] > FIT[0] or hint[1] > FIT[1]):
                over[stem] = hint
            if found:
                failures[stem] = found
    assert failures == {}, failures
    assert len(files) == count + len(ICONS_71) * len(ICON_SIZES_71), len(files)
    assert over == {}, over


# ---- CS-12: capture step `7_3` (Quotes and Clock pages) -----------------------------------------

TABS_73 = TABS_72 + ("quotes", "clock")
NEW_73 = ("quotes", "clock")
CHECKS_73 = {"quotes": ("quotes_enabled", "quotes_change_enabled", "quotes_text_shadow"),
             "clock": ("clock_enabled",)}
CONTROLS_73 = {
    "quotes": CHECKS_73["quotes"] + (
        "quotes_change_interval_text", "quotes_change_interval_time_unit",
        "quotes_text_color", "quotes_font", "quotes_bg_color", "quotes_bg_opacity",
        "quotes_hpos", "quotes_width", "quotes_vpos", "quotes_authors", "quotes_tags"),
    "clock": CHECKS_73["clock"] + ("clock_font", "clock_date_font"),
}
# the `QPushButton` controls of the two pages: page controls for the fit checks
PAGE_BUTTONS_73 = ("quotes_text_color", "quotes_font", "quotes_bg_color", "clock_font",
                   "clock_date_font")
VALUE_LABELS_73 = tuple(name + "_value" for name in (
    "quotes_bg_opacity", "quotes_hpos", "quotes_width", "quotes_vpos"))


# tab -> (page id, the headings of the page): `.ui:979`, `:1098`, `:1315`, `:1549` (children
# of `quotes_box`, their boxes at `margin-left` 15) and `:1811`, `:1852`
HEADINGS_73 = dict(HEADINGS_72,
                   quotes=("quotes_box", ("label37", "label41", "label43", "label42")),
                   clock=("clock_box", ("label28", "label52")))
SWATCHES_73 = ("quotes_text_color", "quotes_bg_color")
# the check boxes of the rig's quote sources (`_prefs.QuoteJumble`)
QUOTE_SOURCES_73 = ("quote_source_Fixture A", "quote_source_Fixture B",
                    "quote_source_UNIX fortune program")
STEP_TABS_73 = STEP_TABS_72 + ("quotes_box", "clock_box")
# the rows that share their columns
SLIDERS_73 = ("quotes_bg_opacity", "quotes_hpos", "quotes_width", "quotes_vpos")
FONT_BUTTONS_73 = ("clock_font", "clock_date_font")


def _column_failures(side, tab):
    """The column rules, from the `geometry` of one Quotes or Clock sidecar: the four
    sliders of `SLIDERS_73` share x and right edge and their `<id>_value` labels share x;
    the two font buttons of `FONT_BUTTONS_73` share x. One line per group that does not."""
    listed = {w["objectName"]: w["geometry"] for w in side["widgets"]}
    out = []

    def shared(names, what, key):
        got = {name: key(listed[name]) for name in names if name in listed}
        if len(got) != len(names) or len(set(got.values())) != 1:
            out.append("%s: %r" % (what, got))

    if tab == "quotes":
        shared(SLIDERS_73, "slider x and right edge", lambda g: (g[0], g[0] + g[2]))
        shared(VALUE_LABELS_73, "value label x", lambda g: g[0])
    else:
        shared(FONT_BUTTONS_73, "font button x", lambda g: g[0])
    return out


def _names_73(scales, suffix="", fit=True):
    """The sorted file names of a `--step 7_3` run over `scales`: those of `7_2` (the four
    menu screens of `MENUS_72` with them) and the screens of the Quotes
    and Clock pages."""
    states = PREFS_STATES if fit else STATES
    stems = ["preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
             for tab in TABS_73 for state in states for scale in scales]
    stems += ["preferences_general_%s_%d%s" % (state, round(scale * 100), suffix)
              for state in MENUS_72 for scale in scales]
    stems += ["%s_main_%s_%d%s" % (dialog, state, round(scale * 100), suffix)
              for dialog, state in _screens_71(fit) for scale in scales]
    return _names_71(stems)


def _sides_73(run, states, scales=SWEEP, suffix="", fit=True, tabs=NEW_73, only=None):
    """`_sides_prefs` for a `7_3` run: the file set is checked against `_names_73`."""
    r, files = run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    names = _names_73(scales, suffix, fit)
    assert sorted(files) == names, sorted(set(files) ^ set(names))[:12]
    out = {}
    for tab in tabs:
        for state in states:
            for scale in scales:
                if only not in (None, scale):
                    continue
                stem = "preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
                out[stem] = (_load(files[stem + ".widgets.json"]), files[stem + ".png"], scale)
    return out


def _tab_failures_73(side, tab, state):
    """The page rules of CS-12 [sweep] on one `defaults` or `all_on` sidecar of `tab`."""
    out = []
    listed = {w["objectName"]: w for w in side["widgets"]}
    for name in CONTROLS_73[tab]:
        if name not in listed:
            out.append("%s: not listed" % name)
        elif listed[name]["manifest_id"] != name:
            out.append("%s: manifest_id %r" % (name, listed[name]["manifest_id"]))
    if tab == "quotes":
        out += ["%s: %s" % (name, "not listed" if name not in listed else "manifest_id %r"
                            % listed[name]["manifest_id"])
                for name in VALUE_LABELS_73
                if name not in listed or listed[name]["manifest_id"] is not None]
        # each color swatch is a named push button with a rectangle
        out += ["%s: class %r, geometry %r" % (name, listed[name]["class"],
                                               listed[name]["geometry"])
                for name in SWATCHES_73
                if name in listed and (listed[name]["class"] != "QPushButton"
                                       or min(listed[name]["geometry"][2:]) < 8)]
        # each quote source box carries its hand-row id
        sources = [w for w in side["widgets"] if w["objectName"].startswith("quote_source_")]
        if len(sources) != len(QUOTE_SOURCES_73):
            out.append("%d quote source boxes" % len(sources))
        out += ["%s: manifest_id %r" % (w["objectName"], w["manifest_id"])
                for w in sources if w["manifest_id"] != w["objectName"]]
    out += ["%s: in_viewport False" % (w["objectName"] or w["class"])
            for w in side["widgets"] if w["in_viewport"] is False]
    if out:
        return out
    checks = {name: listed[name]["checked"] for name in CHECKS_73[tab]}
    values = side["state_values"]
    if {name: values.get(name) for name in CHECKS_73[tab]} != checks:
        out.append("state_values %r, the check boxes %r" % (values, checks))
    want = state == "all_on"
    if checks != dict.fromkeys(CHECKS_73[tab], want):
        out.append("%s: %r" % (state, checks))
    if tab == "quotes":
        for name in ("quotes_change_interval_text", "quotes_change_interval_time_unit"):
            if listed[name]["enabled"] is not want:
                out.append("%s: %s enabled %r" % (state, name, listed[name]["enabled"]))
    return out


@pytest.fixture(scope="module")
def sweep_73(tmp_path_factory):
    """One `--step 7_3 --scales <the seven>` run, shared by CS-12 [sweep], [fit], [focus]."""
    out = tmp_path_factory.mktemp("step73_sweep")
    r = _cli("7_3", out, "--scales", ",".join(str(s) for s in SWEEP), "--platform",
             "offscreen", timeout=420)
    return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})


@pytest.mark.timeout(520)
@pytest.mark.parametrize("case", ["sweep", "fit", "focus"])
def test_cs12_step_7_3(case, sweep_73):
    """CS-12, on one `--step 7_3` run over the seven sweep scales. The file set is
    `_names_73`: the files of `7_2` and, per scale, `preferences_quotes_*` and
    `preferences_clock_*` in the three states. [sweep] the `defaults` and `all_on` screens
    of both pages at each scale: the sweep checks, no PNG of one color, `step` `7_3`,
    `dialog` `preferences`, `tab` `quotes` or `clock`, the top-level keys of step `7_1`; each
    control of `CONTROLS_73` is listed with its `manifest_id`, the four value labels with
    null; no widget entry has `in_viewport` False; `defaults`: each check box of
    `CHECKS_73` unchecked (and the Quotes interval pair disabled); `all_on`: each checked
    (and the pair enabled); `state_values` holds the same. Control: a planted Clock
    `defaults` sidecar with `clock_enabled` checked gives one line. The General and
    Wallpaper screens of the run pass the sweep checks. The file set holds the four menu
    screens of `MENUS_72` per scale, each with the entries of CS-11 and `step` `7_3`;
    `STEP_TABS["7_3"]` is the four pages; on each of the four tabs `size` equals
    `requested_size`, each control starts right of the heading above it (`HEADINGS_73`),
    no item view has a clipped cell (the General rules of CS-11 hold on the General
    sidecars) and `not_captured` is empty; the two color swatches of
    `SWATCHES_73` are `QPushButton` entries at least 8 px wide and high, in view (control:
    a planted swatch 0 px wide gives one line); the three `quote_source_<name>` boxes of
    `QUOTE_SOURCES_73` carry their name as `manifest_id` (control: a
    planted null gives one line); by `_column_failures`: on each Quotes
    sidecar the four sliders share x and right edge and the four value labels share x, on
    each Clock sidecar the two font buttons share x (controls: a planted slider 1 px
    shorter, a value label 1 px to the right, a font button 6 px to the left and a missing
    font button give one line each). [fit] `preferences_quotes_fit`
    and `preferences_clock_fit` at each scale: the fit checks with the five buttons
    of `PAGE_BUTTONS_73` as page controls; `save`, `status_message` and the `QTabBar` in
    view inside 640 x 312; every page control in view lies inside the page; each
    `QScrollBar` entry names its orientation, none is horizontal, and a page with a control
    out of view shows its vertical bar (the rules of `_scroll_failures`). [focus] the
    sidecars of the four tabs and three states at 1.0: `focus_index` order equals reading
    order; no `defaults` or `all_on` sidecar skips a pair; each numbers at least two
    widgets."""
    if case == "sweep":
        def entry(name, checked):
            return {"objectName": name, "class": "QWidget", "manifest_id": name,
                    "in_viewport": True, "checked": checked, "enabled": True}

        planted = {"widgets": [entry(name, False) for name in CONTROLS_73["clock"]],
                   "state_values": {"clock_enabled": False}}
        assert _tab_failures_73(planted, "clock", "defaults") == []
        planted["widgets"][0]["checked"] = planted["state_values"]["clock_enabled"] = True
        assert _tab_failures_73(planted, "clock", "defaults") == [
            "defaults: {'clock_enabled': True}"]
        swatch = {"widgets": [dict(entry(name, False), enabled=False, geometry=[0, 0, 40, 20],
                                   **{"class": "QPushButton"})
                              for name in CONTROLS_73["quotes"]]
                  + [dict(entry(name, None), manifest_id=None) for name in VALUE_LABELS_73]
                  + [entry(name, True) for name in QUOTE_SOURCES_73],
                  "state_values": dict.fromkeys(CHECKS_73["quotes"], False)}
        assert _tab_failures_73(swatch, "quotes", "defaults") == []
        swatch["widgets"][-1]["manifest_id"] = None  # a quote source box with no id
        assert _tab_failures_73(swatch, "quotes", "defaults") == [
            "quote_source_UNIX fortune program: manifest_id None"]
        swatch["widgets"][-1]["manifest_id"] = QUOTE_SOURCES_73[-1]
        swatch["widgets"][5]["geometry"] = [0, 0, 0, 20]
        assert swatch["widgets"][5]["objectName"] == "quotes_text_color"
        assert _tab_failures_73(swatch, "quotes", "defaults") == [
            "quotes_text_color: class 'QPushButton', geometry [0, 0, 0, 20]"]
        # controls of the column rules
        columns = {"widgets": [{"objectName": name, "geometry": [200, 20 * i, 300, 18]}
                               for i, name in enumerate(SLIDERS_73)]
                   + [{"objectName": name, "geometry": [506, 20 * i, 21, 18]}
                      for i, name in enumerate(VALUE_LABELS_73)]}
        assert _column_failures(columns, "quotes") == []
        columns["widgets"][1]["geometry"] = [200, 20, 299, 18]
        columns["widgets"][6]["geometry"] = [507, 40, 21, 18]
        assert _column_failures(columns, "quotes") == [
            "slider x and right edge: {'quotes_bg_opacity': (200, 500), 'quotes_hpos': "
            "(200, 499), 'quotes_width': (200, 500), 'quotes_vpos': (200, 500)}",
            "value label x: {'quotes_bg_opacity_value': 506, 'quotes_hpos_value': 506, "
            "'quotes_width_value': 507, 'quotes_vpos_value': 506}"]
        fonts = {"widgets": [{"objectName": "clock_font", "geometry": [111, 96, 130, 24]},
                             {"objectName": "clock_date_font", "geometry": [111, 126, 128, 24]}]}
        assert _column_failures(fonts, "clock") == []
        fonts["widgets"][1]["geometry"][0] = 105
        assert _column_failures(fonts, "clock") == [
            "font button x: {'clock_font': 111, 'clock_date_font': 105}"]
        assert _column_failures({"widgets": fonts["widgets"][:1]}, "clock") == [
            "font button x: {'clock_font': 111}"]
        capture = _module()
        # the two Preferences steps of this test; `8_1` adds its own key (CS-15)
        assert {step: capture.STEP_TABS[step] for step in ("7_2", "7_3")} == {
            "7_2": STEP_TABS_72, "7_3": STEP_TABS_73}
        failures = {}
        for state in STATES:
            sides = _sides_73(sweep_73, (state,), tabs=TABS_73)
            assert len(sides) == len(TABS_73) * len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                assert TOP_KEYS_71 <= set(side), (stem, sorted(TOP_KEYS_71 - set(side)))
                assert (side["step"], side["dialog"], side["state"], side["scale"]) == (
                    "7_3", "preferences", state, scale), stem
                assert side["tab"] in TABS_73 and "_%s_" % side["tab"] in stem, stem
                found = _sweep_failures(side, _png_size(png))
                if _uniform(png):
                    found.append("one color")
                if side["tab"] in NEW_73:
                    found += _tab_failures_73(side, side["tab"], state)
                    found += _column_failures(side, side["tab"])
                elif side["tab"] == "general":  # `cells_clipped` of `sources` with them
                    found += _general_failures(side, state)
                # the size asked for, the indent under each heading,
                # no clipped cell of an item view, each menu a screen
                found += _size_failures(side) + _indent_failures(side, side["tab"], HEADINGS_73)
                found += ["%s: cells_clipped %r" % (w["objectName"], w["cells_clipped"])
                          for w in side["widgets"] if w["cells_clipped"] not in (None, [])]
                if side["not_captured"] != []:
                    found.append("not_captured %r" % side["not_captured"])
                if found:
                    failures[stem] = found
        for state in MENUS_72:
            sides = _sides_73(sweep_73, (state,), tabs=("general",))
            assert len(sides) == len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                found = _menu_failures(side, state) + _size_failures(side)
                if tuple(side["image_size"]) != tuple(_png_size(png)) or _uniform(png):
                    found.append("image_size %r or one color" % side["image_size"])
                if (side["step"], side["dialog"], side["tab"], side["state"], side["scale"]) != (
                        "7_3", "preferences", "general", state, scale):
                    found.append("named %r" % [side["dialog"], side["tab"], side["state"]])
                if found:
                    failures[stem] = found
        assert failures == {}, failures
        return
    if case == "fit":
        failures = {}
        sides = _sides_73(sweep_73, ("fit",))
        assert len(sides) == len(NEW_73) * len(SWEEP)
        whole = [0, 0, FIT[0], FIT[1]]
        for stem, (side, _png, _scale) in sides.items():
            tab = side["tab"]
            found = _fit_failures(side, in_page=PAGE_BUTTONS_73)
            bars = [w for w in side["widgets"] if w["class"] == "QTabBar"]
            if len(bars) != 1:
                found.append("%d QTabBar entries" % len(bars))
            for w in bars + [_entry_72(side, "save"), _entry_72(side, "status_message")]:
                if w["in_viewport"] is not True or not _inside(w["geometry"], whole):
                    found.append("%s: %r not in view" % (w["objectName"] or w["class"],
                                                        w["geometry"]))
            page = _entry_72(side, tab + "_box")["geometry"]
            if not _inside(page, whole):
                found.append("%s_box: %r outside %r" % (tab, page, FIT))
            controls = [w for w in side["widgets"] if w["objectName"] in CONTROLS_73[tab]]
            if len(controls) != len(CONTROLS_73[tab]):
                found.append("%d of the %d controls listed"
                             % (len(controls), len(CONTROLS_73[tab])))
            found += ["%s: %r outside the page %r" % (w["objectName"], w["geometry"], page)
                      for w in controls
                      if w["in_viewport"] and not _inside(w["geometry"], page, slack=1)]
            # each scroll bar names its orientation, none is horizontal, and a page with a
            # control out of view shows its vertical bar (the one rule of every page)
            found += _page_bar_failures(side, tab + "_box", controls)
            if found:
                failures[stem] = found
        assert failures == {}, failures
        return
    sides = _sides_73(sweep_73, PREFS_STATES, tabs=TABS_73, only=1.0)
    assert len(sides) == len(TABS_73) * len(PREFS_STATES), sorted(sides)
    failures = {stem: found for stem, (side, _png, _scale) in sides.items()
                if (found := _focus_failures(side["widgets"])[0])}
    assert failures == {}, failures
    skips = _focus_skips({stem: side for stem, (side, _png, _scale) in sides.items()})
    assert skips == {}, skips
    numbered = {stem: sum(w["focus_index"] is not None for w in side["widgets"])
                for stem, (side, _png, _scale) in sides.items()}
    assert all(count >= 2 for count in numbered.values()), numbered


@pytest.mark.timeout(520)
@pytest.mark.parametrize("case", ["text_sweep", "dark"])
def test_cs12_step_7_3_runs(case, tmp_path):
    """CS-12, one run per case. [text_sweep] `--step 7_3 --text-scales 1.5,2.25
    --scales 1.0,3.0` → exit 0; the `defaults` and `all_on` screens of the four Preferences
    tabs and of `7_1`, named with `_t150` and `_t225`, and no `fit` screen; on each Quotes
    and Clock sidecar the sweep checks, `application_font.point_size` = 9 × the
    factor, `text_size.effective` = the factor and the column rules of `_column_failures`;
    at text factor 2.25 and scale 1.0 each
    `minimum_size_hint` lies within 640 × 312. [dark] `--color-scheme dark --scales 1.0` →
    exit 0, the file set of one scale, and each of the 12 Preferences sidecars reads
    `color_scheme_requested` `dark` and `color_scheme` `Unknown` (the dark check
    offscreen)."""
    def run(out, *extra, timeout=TIMEOUT_S):
        r = _cli("7_3", out, *extra, "--platform", "offscreen", timeout=timeout)
        return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})

    if case == "dark":
        sides = _sides_73(run(tmp_path / "dark", "--color-scheme", "dark", "--scales", "1.0",
                              timeout=300), PREFS_STATES, scales=(1.0,), tabs=TABS_73)
        schemes = {stem: (side["color_scheme_requested"], side["color_scheme"])
                   for stem, (side, _png, _scale) in sides.items()}
        assert len(schemes) == 12 and set(schemes.values()) == {("dark", "Unknown")}, schemes
        return
    r, files = run(tmp_path / "text", "--text-scales", "1.5,2.25", "--scales", "1.0,3.0",
                   timeout=480)
    failures, over, count = {}, {}, 0
    for factor in (1.5, 2.25):
        suffix = "_t%d" % round(factor * 100)
        part = {n: p for n, p in files.items()
                if suffix + "." in n or n.startswith("tray_icon_")}
        sides = _sides_73((r, part), STATES, scales=(1.0, 3.0), suffix=suffix, fit=False)
        count += len(part) - len(ICONS_71) * len(ICON_SIZES_71)
        for stem, (side, png, scale) in sides.items():
            found = _sweep_failures(side, _png_size(png))
            found += _column_failures(side, side["tab"])
            if side["application_font"]["point_size"] != 9 * factor:
                found.append("application_font %r" % side["application_font"])
            if side["text_size"]["effective"] != factor:
                found.append("text_size %r" % side["text_size"])
            hint = side["minimum_size_hint"]
            if (factor, scale) == (2.25, 1.0) and (hint[0] > FIT[0] or hint[1] > FIT[1]):
                over[stem] = hint
            if found:
                failures[stem] = found
    assert failures == {}, failures
    assert len(files) == count + len(ICONS_71) * len(ICON_SIZES_71), len(files)
    assert over == {}, over


# ---- CS-15: capture step `8_1` (Slideshow and Downloading pages) --------------------------------
# Interface: `--step 8_1` is the set of `7_3` and the Slideshow and
# Downloading pages (`tab` `slideshow`, `downloading`; pages `slideshow_box`, `fetch_box`) in
# the three states; `STEP_TABS["8_1"]` names the six pages; `STEPS` and `DIALOG_STEPS` hold
# `8_1`. A value label `<id>_value` has a null `manifest_id`.

TABS_81 = TABS_73 + ("slideshow", "downloading")
NEW_81 = ("slideshow", "downloading")
PAGES_81 = {"slideshow": "slideshow_box", "downloading": "fetch_box"}
STEP_TABS_81 = STEP_TABS_73 + ("slideshow_box", "fetch_box")
# check box -> its state on a new profile (`variety/Options.py:698-699`, `:760-763`)
CHECKS_81 = {
    "slideshow": {"slideshow_favorites_enabled": True, "slideshow_sources_enabled": True,
                  "slideshow_downloads_enabled": False, "slideshow_custom_enabled": False},
    "downloading": {"clipboard_enabled": False, "clipboard_use_whitelist": True}}
SLIDERS_81 = ("slideshow_fade", "slideshow_zoom", "slideshow_pan")
VALUE_LABELS_81 = tuple(name + "_value" for name in SLIDERS_81)
CONTROLS_81 = {
    "slideshow": tuple(CHECKS_81["slideshow"]) + (
        "slideshow_custom_chooser", "slideshow_sort_order", "slideshow_monitor",
        "slideshow_mode", "slideshow_seconds") + SLIDERS_81 + (
            "btn_slideshow_reset", "btn_slideshow_start"),
    "downloading": ("fetched_folder_chooser",) + tuple(CHECKS_81["downloading"]) + (
        "clipboard_hosts",)}
PAGE_BUTTONS_81 = ("slideshow_custom_chooser", "btn_slideshow_reset", "btn_slideshow_start",
                   "fetched_folder_chooser")
# tab -> (page id, the headings of the page): `.ui:2020`, `:2217`, `:2340`; `:2687`, `:2764`,
# `:2818`
HEADINGS_81 = dict(HEADINGS_73,
                   slideshow=("slideshow_box", ("Folders", "label76", "label78")),
                   downloading=("fetch_box", ("label12", "label16", "label18")))


def _names_81(scales, suffix="", fit=True):
    """The sorted file names of a `--step 8_1` run over `scales`: those of `7_3` and the
    screens of the Slideshow and Downloading pages."""
    states = PREFS_STATES if fit else STATES
    stems = ["preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
             for tab in TABS_81 for state in states for scale in scales]
    stems += ["preferences_general_%s_%d%s" % (state, round(scale * 100), suffix)
              for state in MENUS_72 for scale in scales]
    stems += ["%s_main_%s_%d%s" % (dialog, state, round(scale * 100), suffix)
              for dialog, state in _screens_71(fit) for scale in scales]
    return _names_71(stems)


def _sides_81(run, states, scales=SWEEP, suffix="", fit=True, tabs=NEW_81, only=None):
    """`_sides_prefs` for an `8_1` run: the file set is checked against `_names_81`."""
    r, files = run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    names = _names_81(scales, suffix, fit)
    assert sorted(files) == names, sorted(set(files) ^ set(names))[:12]
    out = {}
    for tab in tabs:
        for state in states:
            for scale in scales:
                if only not in (None, scale):
                    continue
                stem = "preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
                out[stem] = (_load(files[stem + ".widgets.json"]), files[stem + ".png"], scale)
    return out


def _column_failures_81(side, tab):
    """The column rules of one sidecar: `_column_failures` on a Quotes or Clock sidecar; on
    a Slideshow sidecar the three sliders of `SLIDERS_81` share x and right edge and their
    `<id>_value` labels share x. One line per group that does not."""
    if tab in NEW_73:
        return _column_failures(side, tab)
    if tab != "slideshow":
        return []
    listed = {w["objectName"]: w["geometry"] for w in side["widgets"]}
    out = []
    for names, what, key in ((SLIDERS_81, "slider x and right edge",
                              lambda g: (g[0], g[0] + g[2])),
                             (VALUE_LABELS_81, "value label x", lambda g: g[0])):
        got = {name: key(listed[name]) for name in names if name in listed}
        if len(got) != len(names) or len(set(got.values())) != 1:
            out.append("%s: %r" % (what, got))
    return out


def _tab_failures_81(side, tab, state):
    """The page rules of CS-15 [sweep] on one `defaults` or `all_on` sidecar of `tab`."""
    out = []
    listed = {w["objectName"]: w for w in side["widgets"]}
    for name in CONTROLS_81[tab]:
        if name not in listed:
            out.append("%s: not listed" % name)
        elif listed[name]["manifest_id"] != name:
            out.append("%s: manifest_id %r" % (name, listed[name]["manifest_id"]))
    if tab == "slideshow":
        out += ["%s: %s" % (name, "not listed" if name not in listed else "manifest_id %r"
                            % listed[name]["manifest_id"])
                for name in VALUE_LABELS_81
                if name not in listed or listed[name]["manifest_id"] is not None]
    out += ["%s: in_viewport False" % (w["objectName"] or w["class"])
            for w in side["widgets"] if w["in_viewport"] is False]
    if out:
        return out
    checks = {name: listed[name]["checked"] for name in CHECKS_81[tab]}
    values = side["state_values"]
    if {name: values.get(name) for name in CHECKS_81[tab]} != checks:
        out.append("state_values %r, the check boxes %r" % (values, checks))
    want = dict.fromkeys(CHECKS_81[tab], True) if state == "all_on" else CHECKS_81[tab]
    if checks != want:
        out.append("%s: %r" % (state, checks))
    if tab == "downloading":
        # upstream `:1221-1224`: the whitelist box follows `clipboard_enabled`; the hosts
        # edit stays enabled
        for name, enabled in (("clipboard_use_whitelist", state == "all_on"),
                              ("clipboard_hosts", True)):
            if listed[name]["enabled"] is not enabled:
                out.append("%s: %s enabled %r" % (state, name, listed[name]["enabled"]))
    return out


@pytest.fixture(scope="module")
def sweep_81(tmp_path_factory):
    """One `--step 8_1 --scales <the seven>` run, shared by CS-15 [sweep], [fit], [focus]."""
    out = tmp_path_factory.mktemp("step81_sweep")
    r = _cli("8_1", out, "--scales", ",".join(str(s) for s in SWEEP), "--platform",
             "offscreen", timeout=600)
    return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})


@pytest.mark.timeout(700)
@pytest.mark.parametrize("case", ["sweep", "fit", "focus"])
def test_cs15_step_8_1(case, sweep_81):
    """CS-15, on one `--step 8_1` run over the seven sweep scales. The file set is
    `_names_81`: the files of `7_3` and, per scale, `preferences_slideshow_*` and
    `preferences_downloading_*` in the three states. [sweep] controls first: a planted
    Slideshow sidecar passes, one with `slideshow_downloads_enabled` checked in `defaults`
    gives one line, a slider 1 px shorter and a value label 1 px to the right give one
    line each, a value label with a `manifest_id` gives one line, a Downloading `defaults`
    sidecar with the whitelist box enabled gives one line. `STEPS` and `DIALOG_STEPS` hold
    `8_1` and `STEP_TABS["8_1"]` is the six pages. Then the `defaults` and `all_on`
    screens of the six pages at each scale: the sweep checks, no PNG of one color,
    `step` `8_1`, `dialog` `preferences`, the top-level keys of step `7_1`; on the two new
    pages
    each control of `CONTROLS_81` is listed with its `manifest_id` and the three value
    labels with null, no entry has `in_viewport` False, the check boxes hold the new
    profile's states in `defaults` and are all checked in `all_on`, `state_values` holds
    the same, `clipboard_use_whitelist` is disabled in `defaults` and enabled in `all_on`,
    `clipboard_hosts` is enabled in both; on every page `size` equals `requested_size`,
    each control starts right of the heading above it (`HEADINGS_81`), no item view has a
    clipped cell, `not_captured` is empty and the column rules of `_column_failures_81`
    hold (the three Slideshow sliders share x and right edge, their value labels share
    x). The four menu screens of `MENUS_72` are in the file set with `step` `8_1`. [fit]
    `preferences_slideshow_fit` and `preferences_downloading_fit` at each scale: the
    fit checks with the buttons of `PAGE_BUTTONS_81` as page controls; `save`,
    `status_message` and the `QTabBar` in view inside 640 x 312; every page control in
    view lies inside the page; the scroll bar rules of `_page_bar_failures`. [focus] the
    sidecars of the six tabs and three states at 1.0: `focus_index` order equals reading
    order; no `defaults` or `all_on` sidecar skips a pair; each numbers at least two
    widgets."""
    if case == "sweep":
        def entry(name, checked, **more):
            return dict({"objectName": name, "class": "QWidget", "manifest_id": name,
                         "in_viewport": True, "checked": checked, "enabled": True,
                         "geometry": [200, 0, 300, 18]}, **more)

        def planted(tab, state="defaults"):
            checks = (dict.fromkeys(CHECKS_81[tab], True) if state == "all_on"
                      else dict(CHECKS_81[tab]))
            widgets = [entry(name, checks.get(name)) for name in CONTROLS_81[tab]]
            if tab == "slideshow":
                widgets += [entry(name, None, manifest_id=None, geometry=[506, 0, 21, 18])
                            for name in VALUE_LABELS_81]
            return {"widgets": widgets, "state_values": checks}

        side = planted("slideshow")
        assert _tab_failures_81(side, "slideshow", "defaults") == []
        assert _column_failures_81(side, "slideshow") == []
        assert _tab_failures_81(planted("slideshow", "all_on"), "slideshow", "all_on") == []
        named = {w["objectName"]: w for w in side["widgets"]}
        named["slideshow_zoom"]["geometry"] = [200, 0, 299, 18]
        named["slideshow_pan_value"]["geometry"] = [507, 0, 21, 18]
        assert _column_failures_81(side, "slideshow") == [
            "slider x and right edge: {'slideshow_fade': (200, 500), 'slideshow_zoom': "
            "(200, 499), 'slideshow_pan': (200, 500)}",
            "value label x: {'slideshow_fade_value': 506, 'slideshow_zoom_value': 506, "
            "'slideshow_pan_value': 507}"]
        named["slideshow_downloads_enabled"]["checked"] = True
        side["state_values"]["slideshow_downloads_enabled"] = True
        assert len(_tab_failures_81(side, "slideshow", "defaults")) == 1
        named["slideshow_fade_value"]["manifest_id"] = "slideshow_fade_value"
        assert _tab_failures_81(side, "slideshow", "defaults") == [
            "slideshow_fade_value: manifest_id 'slideshow_fade_value'"]
        down = planted("downloading")
        assert _tab_failures_81(down, "downloading", "defaults") == [
            "defaults: clipboard_use_whitelist enabled True"]
        assert down["widgets"][2]["objectName"] == "clipboard_use_whitelist"
        down["widgets"][2]["enabled"] = False
        assert _tab_failures_81(down, "downloading", "defaults") == []
        capture = _module()
        assert "8_1" in capture.STEPS and "8_1" in capture.DIALOG_STEPS
        assert capture.STEP_TABS["8_1"] == STEP_TABS_81, capture.STEP_TABS
        failures = {}
        for state in STATES:
            sides = _sides_81(sweep_81, (state,), tabs=TABS_81)
            assert len(sides) == len(TABS_81) * len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                assert TOP_KEYS_71 <= set(side), (stem, sorted(TOP_KEYS_71 - set(side)))
                assert (side["step"], side["dialog"], side["state"], side["scale"]) == (
                    "8_1", "preferences", state, scale), stem
                tab = side["tab"]
                assert tab in TABS_81 and "_%s_" % tab in stem, stem
                found = _sweep_failures(side, _png_size(png))
                if _uniform(png):
                    found.append("one color")
                if tab in NEW_81:
                    found += _tab_failures_81(side, tab, state)
                elif tab in NEW_73:
                    found += _tab_failures_73(side, tab, state)
                elif tab == "general":
                    found += _general_failures(side, state)
                found += _column_failures_81(side, tab)
                found += _size_failures(side) + _indent_failures(side, tab, HEADINGS_81)
                found += ["%s: cells_clipped %r" % (w["objectName"], w["cells_clipped"])
                          for w in side["widgets"] if w["cells_clipped"] not in (None, [])]
                if side["not_captured"] != []:
                    found.append("not_captured %r" % side["not_captured"])
                if found:
                    failures[stem] = found
        for state in MENUS_72:
            sides = _sides_81(sweep_81, (state,), tabs=("general",))
            assert len(sides) == len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                found = _menu_failures(side, state) + _size_failures(side)
                if (side["step"], side["dialog"], side["tab"], side["state"], side["scale"]) != (
                        "8_1", "preferences", "general", state, scale):
                    found.append("named %r" % [side["dialog"], side["tab"], side["state"]])
                if found:
                    failures[stem] = found
        assert failures == {}, failures
        return
    if case == "fit":
        failures = {}
        sides = _sides_81(sweep_81, ("fit",))
        assert len(sides) == len(NEW_81) * len(SWEEP)
        whole = [0, 0, FIT[0], FIT[1]]
        for stem, (side, _png, _scale) in sides.items():
            tab = side["tab"]
            found = _fit_failures(side, in_page=PAGE_BUTTONS_81)
            bars = [w for w in side["widgets"] if w["class"] == "QTabBar"]
            if len(bars) != 1:
                found.append("%d QTabBar entries" % len(bars))
            for w in bars + [_entry_72(side, "save"), _entry_72(side, "status_message")]:
                if w["in_viewport"] is not True or not _inside(w["geometry"], whole):
                    found.append("%s: %r not in view" % (w["objectName"] or w["class"],
                                                        w["geometry"]))
            page = _entry_72(side, PAGES_81[tab])["geometry"]
            if not _inside(page, whole):
                found.append("%s: %r outside %r" % (PAGES_81[tab], page, FIT))
            controls = [w for w in side["widgets"] if w["objectName"] in CONTROLS_81[tab]]
            if len(controls) != len(CONTROLS_81[tab]):
                found.append("%d of the %d controls listed"
                             % (len(controls), len(CONTROLS_81[tab])))
            found += ["%s: %r outside the page %r" % (w["objectName"], w["geometry"], page)
                      for w in controls
                      if w["in_viewport"] and not _inside(w["geometry"], page, slack=1)]
            found += _page_bar_failures(side, PAGES_81[tab], controls)
            if found:
                failures[stem] = found
        assert failures == {}, failures
        return
    sides = _sides_81(sweep_81, PREFS_STATES, tabs=TABS_81, only=1.0)
    assert len(sides) == len(TABS_81) * len(PREFS_STATES), sorted(sides)
    failures = {stem: found for stem, (side, _png, _scale) in sides.items()
                if (found := _focus_failures(side["widgets"])[0])}
    assert failures == {}, failures
    skips = _focus_skips({stem: side for stem, (side, _png, _scale) in sides.items()})
    assert skips == {}, skips
    numbered = {stem: sum(w["focus_index"] is not None for w in side["widgets"])
                for stem, (side, _png, _scale) in sides.items()}
    assert all(count >= 2 for count in numbered.values()), numbered


@pytest.mark.timeout(700)
@pytest.mark.parametrize("case", ["text_sweep", "dark"])
def test_cs15_step_8_1_runs(case, tmp_path):
    """CS-15, one run per case. [text_sweep] `--step 8_1 --text-scales 1.5,2.25
    --scales 1.0,3.0` → exit 0; the `defaults` and `all_on` screens of the six Preferences
    tabs and of `7_1`, named with `_t150` and `_t225`, and no `fit` screen; on each
    Slideshow and Downloading sidecar the sweep checks, `application_font.point_size`
    = 9 × the factor, `text_size.effective` = the factor and, on Slideshow, the column
    rules of `_column_failures_81`; at text factor 2.25 and scale 1.0 each
    `minimum_size_hint` lies within 640 × 312. [dark] `--color-scheme dark --scales 1.0` →
    exit 0, the file set of one scale, and each of the 18 Preferences sidecars reads
    `color_scheme_requested` `dark` and `color_scheme` `Unknown` (the dark check
    offscreen)."""
    def run(out, *extra, timeout=TIMEOUT_S):
        r = _cli("8_1", out, *extra, "--platform", "offscreen", timeout=timeout)
        return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})

    if case == "dark":
        sides = _sides_81(run(tmp_path / "dark", "--color-scheme", "dark", "--scales", "1.0",
                              timeout=400), PREFS_STATES, scales=(1.0,), tabs=TABS_81)
        schemes = {stem: (side["color_scheme_requested"], side["color_scheme"])
                   for stem, (side, _png, _scale) in sides.items()}
        assert len(schemes) == 18 and set(schemes.values()) == {("dark", "Unknown")}, schemes
        return
    r, files = run(tmp_path / "text", "--text-scales", "1.5,2.25", "--scales", "1.0,3.0",
                   timeout=640)
    failures, over, count = {}, {}, 0
    for factor in (1.5, 2.25):
        suffix = "_t%d" % round(factor * 100)
        part = {n: p for n, p in files.items()
                if suffix + "." in n or n.startswith("tray_icon_")}
        sides = _sides_81((r, part), STATES, scales=(1.0, 3.0), suffix=suffix, fit=False)
        count += len(part) - len(ICONS_71) * len(ICON_SIZES_71)
        for stem, (side, png, scale) in sides.items():
            found = _sweep_failures(side, _png_size(png))
            found += _column_failures_81(side, side["tab"])
            if side["application_font"]["point_size"] != 9 * factor:
                found.append("application_font %r" % side["application_font"])
            if side["text_size"]["effective"] != factor:
                found.append("text_size %r" % side["text_size"])
            hint = side["minimum_size_hint"]
            if (factor, scale) == (2.25, 1.0) and (hint[0] > FIT[0] or hint[1] > FIT[1]):
                over[stem] = hint
            if found:
                failures[stem] = found
    assert failures == {}, failures
    assert len(files) == count + len(ICONS_71) * len(ICON_SIZES_71), len(files)
    assert over == {}, over


def test_cs15_menu_screens_leave_no_preview(tmp_path, monkeypatch):
    """`_menu_screens` on the `8_1` rig in this process, with the preview delay
    (`variety/qt/preferences/sources.py` `PREVIEW_MS`) at 0 ms: a preview handle is then due
    at the first event pass after a selection, as when that pass runs past 300 ms. Control:
    a row selection and one event pass open the thumbnail window. Zero: after the menu
    screens, `_preview_failures` gives no line and no preview handle is pending. Known-bad
    (`preview_live`): a selection whose handle is not canceled before the next event pass
    opens the thumbnail window during the menu screens."""
    import types

    from PySide6.QtWidgets import QApplication

    from variety.Options import Options
    from variety.qt.preferences import sources as sources_module

    capture = _module()
    for name in ("CONFIGURABLE_IMAGE_SOURCES", "IMAGE_SOURCES",
                 "CONFIGURABLE_IMAGE_SOURCES_MAP"):
        monkeypatch.setattr(Options, name, getattr(Options, name))
    monkeypatch.setattr(sources_module, "PREVIEW_MS", 0)
    monkeypatch.setattr(capture, "_write", lambda *args, **kwargs: None)
    app = QApplication.instance()
    font = app.font()
    args = types.SimpleNamespace(own_text_size=None, text_scale=1.0, step="8_1",
                                 platform="offscreen")
    rig = capture._text_rig(args, str(tmp_path / "profile"))
    try:
        view = rig.prefs.sources.view
        capture._select_row(view, 0)
        app.processEvents()
        assert rig.shell._windows.get("thumbs") is not None, "control: no thumbnail window"
        capture._select_row(view)
        rig.shell.thumbs_hide()
        app.processEvents()
        assert capture._preview_failures(rig, "control") == []
        failures = capture._menu_screens(app, tmp_path, args, rig.prefs)
        assert failures == [None] * 4, failures
        assert capture._preview_failures(rig, "remove_menu") == []
    finally:
        rig.close()
        app.setFont(font)


# ---- CS-16: capture step `8_2` (Filtering, Customize, Tips, Changelog, Donate) ------------------
# Interface: `--step 8_2` is the set of `8_1` and the Filtering,
# Customize, Tips, Changelog and Donate pages (`tab` `filtering`, `customize`, `tips`,
# `changelog`, `donate`) in the three states: 51 screens a scale. `STEP_TABS["8_2"]` names
# the 11 pages; `STEPS` and `DIALOG_STEPS` hold `8_2`. The `all_on` rig: the platform
# reports `lock_screen` True, `icon` is at index 7, `favorites_operations` at index 3,
# `copyto_enabled` is on and `customize.copyto_state` gives (True, False, True) (an
# encrypted home, a folder that cannot be written). The `defaults` and `fit` rigs: the
# platform reports `lock_screen` False and `copyto_state` is not asked. `icon_chooser_browse`
# has a null `manifest_id`. A widget that is not visible is in no sidecar (CS-02).

NEW_82 = ("filtering", "customize", "tips", "changelog", "donate")
TABS_82 = TABS_81 + NEW_82
PAGES_82 = {"filtering": "filtering_box", "customize": "customize_box",
            "tips": "tips_and_tricks_box", "changelog": "changelog_box", "donate": "donate_box"}
STEP_TABS_82 = STEP_TABS_81 + tuple(PAGES_82.values())
# check box -> its state on a new profile (`variety/Options.py:711-721`, `:731`)
CHECKS_82 = {
    "filtering": {"landscape_enabled": True, "min_size_enabled": False,
                  "lightness_enabled": False, "desired_color_enabled": False,
                  "min_rating_enabled": False, "name_regex_enabled": False},
    "customize": {"copyto_enabled": False},
    "tips": {}, "changelog": {}, "donate": {}}
LOCK_BOX_82 = "change_lock_screen_box"  # listed and checked in `all_on` alone (LS-01)
# the controls of a page listed in every state; then per state
CONTROLS_82 = {
    "filtering": tuple(CHECKS_82["filtering"]) + (
        "min_size", "lightness", "desired_color", "min_rating", "name_regex"),
    "customize": ("icon", "favorites_operations", "edit_favorites_operations",
                  "copyto_enabled", "copyto_folder_chooser", "copyto_use_default"),
    "tips": ("textview1", "linkbutton3", "linkbutton1", "linkbutton5"),
    "changelog": ("textview2", "linkbutton6", "linkbutton7", "linkbutton9"),
    "donate": ("linkbutton4", "donate_bitcoin_address")}
# Customize: the visibility dependents a state lists and the ones it does not
# (`_prefs.copyto_visible`; upstream `:1238-1271`)
SHOWN_82 = {"defaults": ("copyto_faq_link",),
            "all_on": ("icon_chooser", LOCK_BOX_82, "copyto_encrypted_note",
                       "copyto_write_permissions_warning", "copyto_fix_permissions")}
HIDDEN_82 = {"defaults": ("icon_chooser", "icon_chooser_browse", LOCK_BOX_82,
                          "copyto_encrypted_note", "copyto_write_permissions_warning",
                          "copyto_read_permissions_warning", "copyto_fix_permissions"),
             "all_on": ("copyto_faq_link", "copyto_read_permissions_warning")}
SHOWN_82["fit"], HIDDEN_82["fit"] = SHOWN_82["defaults"], HIDDEN_82["defaults"]
NO_ENTRY_82 = ("icon_chooser_browse",)  # listed in `all_on` with a null `manifest_id`
# the controls a check box enables: enabled in `all_on`, disabled in `defaults`
FOLLOW_82 = {"filtering": ("min_size", "lightness", "desired_color", "min_rating",
                           "name_regex"),
             "customize": ("copyto_folder_chooser",)}
PAGE_BUTTONS_82 = ("desired_color", "edit_favorites_operations", "copyto_folder_chooser",
                   "copyto_use_default")
# `.ui:2938`, `:2962`, `:3073`, `:3214`, `:3295`; `:3398`, `:3516`, `:3615`
HEADINGS_82 = dict(HEADINGS_81,
                   filtering=("filtering_box", ("label8", "label13", "label36", "label32",
                                                "label68")),
                   customize=("customize_box", ("label66", "label69", "label10")),
                   donate=("donate_box", ("label30",)))  # Donate heading (`.ui:4297`)
CAPABILITY_KEYS_82 = {"lock_screen", "slideshow"}


def _caps_failures(side):
    """The capabilities check on one Preferences sidecar: `capabilities` holds the two booleans of
    the rig's platform, and `change_lock_screen_box` is listed exactly when `lock_screen`
    is true and the sidecar is a Customize one."""
    caps = side.get("capabilities")
    if not (isinstance(caps, dict) and set(caps) == CAPABILITY_KEYS_82
            and all(isinstance(value, bool) for value in caps.values())):
        return ["capabilities %r" % (caps,)]
    listed = any(w["objectName"] == LOCK_BOX_82 for w in side["widgets"])
    if listed is not (caps["lock_screen"] and side["tab"] == "customize"):
        return ["%s listed %r, capabilities lock_screen %r" % (LOCK_BOX_82, listed,
                                                              caps["lock_screen"])]
    return []


def _tab_view_failures(side):
    """The current-tab check on one Preferences sidecar: `current_tab_rect` lies inside the part
    of the `QTabBar` entry that the rectangles of `tab_scroll_buttons` leave free. A
    button in the left half of the bar moves the start of that span, one in the right half
    its end (Qt `qtabbar.cpp:594-650`, `normalizedScrollRect`)."""
    bars = [w["geometry"] for w in side["widgets"] if w["class"] == "QTabBar"]
    rect, buttons = side.get("current_tab_rect"), side.get("tab_scroll_buttons")
    if len(bars) != 1 or rect is None or buttons is None:
        return ["current_tab_rect %r, tab_scroll_buttons %r, %d QTabBar entries"
                % (rect, buttons, len(bars))]
    bar = bars[0]
    start, end = bar[0], bar[0] + bar[2]
    for button in buttons:
        if button[0] + button[2] / 2 < bar[0] + bar[2] / 2:
            start = max(start, button[0] + button[2])
        else:
            end = min(end, button[0])
    if rect[0] < start or rect[0] + rect[2] > end:
        return ["current tab %r outside the span %r" % (rect, [start, end])]
    return []


def _names_82(scales, suffix="", fit=True):
    """The sorted file names of a `--step 8_2` run over `scales`: 51 screens a scale with
    `fit`, 34 without."""
    states = PREFS_STATES if fit else STATES
    stems = ["preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
             for tab in TABS_82 for state in states for scale in scales]
    stems += ["preferences_general_%s_%d%s" % (state, round(scale * 100), suffix)
              for state in MENUS_72 for scale in scales]
    stems += ["%s_main_%s_%d%s" % (dialog, state, round(scale * 100), suffix)
              for dialog, state in _screens_71(fit) for scale in scales]
    return _names_71(stems)


def _sides_82(run, states, scales=SWEEP, suffix="", fit=True, tabs=NEW_82, only=None):
    """`_sides_81` for an `8_2` run: the file set is checked against `_names_82`."""
    r, files = run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    names = _names_82(scales, suffix, fit)
    assert sorted(files) == names, sorted(set(files) ^ set(names))[:12]
    out = {}
    for tab in tabs:
        for state in states:
            for scale in scales:
                if only not in (None, scale):
                    continue
                stem = "preferences_%s_%s_%d%s" % (tab, state, round(scale * 100), suffix)
                out[stem] = (_load(files[stem + ".widgets.json"]), files[stem + ".png"], scale)
    return out


def _controls_82(tab, state):
    """`(names listed with their `manifest_id`, names listed with null, names in no
    sidecar)` of one page and state."""
    if tab != "customize":
        return CONTROLS_82[tab], (), ()
    return (CONTROLS_82[tab] + SHOWN_82[state],
            NO_ENTRY_82 if state == "all_on" else (), HIDDEN_82[state])


def _tab_failures_82(side, tab, state):
    """The page rules of CS-16 [sweep] on one sidecar of `tab`."""
    out = []
    listed = {w["objectName"]: w for w in side["widgets"]}
    with_id, without_id, absent = _controls_82(tab, state)
    for name in with_id + without_id:
        want = name if name in with_id else None
        if name not in listed:
            out.append("%s: not listed" % name)
        elif listed[name]["manifest_id"] != want:
            out.append("%s: manifest_id %r" % (name, listed[name]["manifest_id"]))
    out += ["%s: listed" % name for name in absent if name in listed]
    out += ["%s: in_viewport False" % (w["objectName"] or w["class"])
            for w in side["widgets"] if w["in_viewport"] is False]
    if out or state == "fit":
        return out
    want = dict(CHECKS_82[tab])
    if state == "all_on":
        want = dict.fromkeys(want, True)
        if tab == "customize":
            want[LOCK_BOX_82] = True
    checks = {name: listed[name]["checked"] for name in want}
    values = side["state_values"]
    if {name: values.get(name) for name in want} != checks:
        out.append("state_values %r, the check boxes %r" % (values, checks))
    if checks != want:
        out.append("%s: %r" % (state, checks))
    out += ["%s: %s enabled %r" % (state, name, listed[name]["enabled"])
            for name in FOLLOW_82.get(tab, ()) if listed[name]["enabled"] is not (
                state == "all_on")]
    return out


@pytest.fixture(scope="module")
def sweep_82(tmp_path_factory):
    """One `--step 8_2 --scales <the seven>` run, shared by CS-16 [sweep], [fit], [focus]."""
    out = tmp_path_factory.mktemp("step82_sweep")
    r = _cli("8_2", out, "--scales", ",".join(str(s) for s in SWEEP), "--platform",
             "offscreen", timeout=900)
    return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})


@pytest.mark.timeout(1000)
@pytest.mark.parametrize("case", ["sweep", "fit", "focus"])
def test_cs16_step_8_2(case, sweep_82):
    """CS-16, on one `--step 8_2` run over the seven sweep scales. The file set is
    `_names_82`: 51 screens a scale, the files of `8_1` and `preferences_<tab>_*` for the
    five tabs of `NEW_82` in the three states. [sweep] controls first: a planted Filtering
    sidecar passes in both states, one with `min_size` enabled in `defaults` gives one
    line; a planted Customize sidecar passes in both states, a `defaults` one that lists
    `change_lock_screen_box` gives one line, an `all_on` one that lists `copyto_faq_link`
    gives one line, and one whose `icon_chooser_browse` has a `manifest_id` gives one
    line. `STEPS` and `DIALOG_STEPS` hold `8_2` and `STEP_TABS["8_2"]` is the 11 pages.
    Then the `defaults` and `all_on` screens of the 11 pages at each scale: the sweep
    checks, no PNG of one color, `step` `8_2`, `dialog` `preferences`, the top-level
    keys of step `7_1`; on the five new pages each control of `_controls_82` is listed with its
    `manifest_id` (`icon_chooser_browse` with null), no entry has `in_viewport` False, the
    check boxes hold the new profile's states in `defaults` and are all checked in
    `all_on`, `state_values` holds the same, and each control of `FOLLOW_82` is disabled
    in `defaults` and enabled in `all_on`; on Customize the visibility dependents of
    `SHOWN_82` are listed and those of `HIDDEN_82` are in no sidecar, so each dependent
    that can show is in the `defaults` or the `all_on` sidecar and
    `copyto_read_permissions_warning` in neither; `change_lock_screen_box` is listed and
    checked in `all_on` alone. On every page `size` equals `requested_size`, no item view
    has a clipped cell, `not_captured` is empty and the column rules of
    `_column_failures_81` hold; on the pages of `HEADINGS_82` each control starts right
    of the heading above it (Donate under `label30`); each sidecar
    holds `capabilities` with the booleans `lock_screen` and `slideshow`, and
    `change_lock_screen_box` is listed exactly when `lock_screen` is true on a Customize
    sidecar (`_caps_failures`, after its planted sidecars). The four menu screens
    of `MENUS_72` are in the file set with `step` `8_2`. [fit] `preferences_<tab>_fit` of
    the five new tabs at each scale: the fit checks with the buttons of
    `PAGE_BUTTONS_82` as page controls; `save`, `status_message` and the `QTabBar` in view
    inside 640 x 312; every page control in view lies inside the page; the scroll bar
    rules of `_page_bar_failures`; `current_tab_rect` lies between the rectangles of
    `tab_scroll_buttons` (`_tab_view_failures`, after its planted sidecars). [focus] the
    sidecars of the 11 tabs and three states at 1.0: `focus_index` order equals reading
    order; no `defaults` or `all_on` sidecar skips a pair; each numbers at least two
    widgets."""
    if case == "sweep":
        def planted(tab, state="defaults"):
            with_id, without_id, _absent = _controls_82(tab, state)
            checks = dict(CHECKS_82[tab])
            if state == "all_on":
                checks = dict.fromkeys(checks, True)
                if tab == "customize":
                    checks[LOCK_BOX_82] = True
            widgets = [{"objectName": name, "class": "QWidget",
                        "manifest_id": name if name in with_id else None,
                        "in_viewport": True, "checked": checks.get(name),
                        "enabled": state == "all_on" or name not in FOLLOW_82.get(tab, ()),
                        "geometry": [200, 0, 300, 18]} for name in with_id + without_id]
            return {"widgets": widgets, "state_values": checks}

        for tab in NEW_82:
            for state in STATES:
                assert _tab_failures_82(planted(tab, state), tab, state) == [], (tab, state)
        side = planted("filtering")
        named = {w["objectName"]: w for w in side["widgets"]}
        named["min_size"]["enabled"] = True
        assert _tab_failures_82(side, "filtering", "defaults") == [
            "defaults: min_size enabled True"]
        side = planted("customize")
        side["widgets"].append(dict(side["widgets"][0], objectName=LOCK_BOX_82))
        assert _tab_failures_82(side, "customize", "defaults") == [
            "change_lock_screen_box: listed"]
        side = planted("customize", "all_on")
        side["widgets"].append(dict(side["widgets"][0], objectName="copyto_faq_link"))
        assert _tab_failures_82(side, "customize", "all_on") == ["copyto_faq_link: listed"]
        side = planted("customize", "all_on")
        named = {w["objectName"]: w for w in side["widgets"]}
        named["icon_chooser_browse"]["manifest_id"] = "icon_chooser_browse"
        assert _tab_failures_82(side, "customize", "all_on") == [
            "icon_chooser_browse: manifest_id 'icon_chooser_browse'"]
        # the planted sidecars of the `capabilities` rule
        for tab, state, lock in (("customize", "all_on", True), ("customize", "defaults", False),
                                 ("filtering", "all_on", True)):
            side = dict(planted(tab, state), tab=tab,
                        capabilities={"lock_screen": lock, "slideshow": True})
            if tab == "filtering":
                assert LOCK_BOX_82 not in [w["objectName"] for w in side["widgets"]]
            assert _caps_failures(side) == [], (tab, state)
        side = dict(planted("customize"), tab="customize")
        assert _caps_failures(side) == ["capabilities None"]
        side["capabilities"] = {"lock_screen": True, "slideshow": True}
        assert _caps_failures(side) == [
            "change_lock_screen_box listed False, capabilities lock_screen True"]
        side = dict(planted("customize", "all_on"), tab="customize",
                    capabilities={"lock_screen": False, "slideshow": True})
        assert _caps_failures(side) == [
            "change_lock_screen_box listed True, capabilities lock_screen False"]
        side["capabilities"] = {"lock_screen": 1, "slideshow": True}
        assert _caps_failures(side) == ["capabilities {'lock_screen': 1, 'slideshow': True}"]
        capture = _module()
        assert "8_2" in capture.STEPS and "8_2" in capture.DIALOG_STEPS
        assert capture.STEP_TABS["8_2"] == STEP_TABS_82, capture.STEP_TABS
        failures = {}
        for state in STATES:
            sides = _sides_82(sweep_82, (state,), tabs=TABS_82)
            assert len(sides) == len(TABS_82) * len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                assert TOP_KEYS_71 <= set(side), (stem, sorted(TOP_KEYS_71 - set(side)))
                assert (side["step"], side["dialog"], side["state"], side["scale"]) == (
                    "8_2", "preferences", state, scale), stem
                tab = side["tab"]
                assert tab in TABS_82 and "_%s_" % tab in stem, stem
                found = _sweep_failures(side, _png_size(png))
                if _uniform(png):
                    found.append("one color")
                if tab in NEW_82:
                    found += _tab_failures_82(side, tab, state)
                elif tab in NEW_81:
                    found += _tab_failures_81(side, tab, state)
                elif tab in NEW_73:
                    found += _tab_failures_73(side, tab, state)
                elif tab == "general":
                    found += _general_failures(side, state)
                found += _column_failures_81(side, tab) + _size_failures(side)
                if tab in HEADINGS_82:
                    found += _indent_failures(side, tab, HEADINGS_82)
                found += _caps_failures(side)
                found += ["%s: cells_clipped %r" % (w["objectName"], w["cells_clipped"])
                          for w in side["widgets"] if w["cells_clipped"] not in (None, [])]
                if side["not_captured"] != []:
                    found.append("not_captured %r" % side["not_captured"])
                if found:
                    failures[stem] = found
        for state in MENUS_72:
            sides = _sides_82(sweep_82, (state,), tabs=("general",))
            assert len(sides) == len(SWEEP)
            for stem, (side, png, scale) in sides.items():
                found = _menu_failures(side, state) + _size_failures(side)
                if (side["step"], side["dialog"], side["tab"], side["state"], side["scale"]) != (
                        "8_2", "preferences", "general", state, scale):
                    found.append("named %r" % [side["dialog"], side["tab"], side["state"]])
                if found:
                    failures[stem] = found
        assert failures == {}, failures
        return
    if case == "fit":
        # the planted sidecars of the current-tab rule. The bar is at
        # x 9, 622 wide; its two scroll buttons are at its right end, or one at each end
        def tabbed(rect, buttons=([600, 12, 16, 24], [616, 12, 15, 24])):
            return {"widgets": [{"class": "QTabBar", "geometry": [9, 9, 622, 30]}],
                    "current_tab_rect": rect, "tab_scroll_buttons": buttons}

        assert _tab_view_failures(tabbed([504, 9, 96, 30])) == []
        assert _tab_view_failures(tabbed([9, 9, 108, 30], [])) == []
        assert _tab_view_failures(tabbed([1185, 9, 96, 30])) == [
            "current tab [1185, 9, 96, 30] outside the span [9, 600]"]
        assert _tab_view_failures(tabbed([520, 9, 96, 30])) == [
            "current tab [520, 9, 96, 30] outside the span [9, 600]"]
        assert _tab_view_failures(tabbed([9, 9, 30, 30], [[9, 12, 16, 24], [615, 12, 16, 24]])
                                  ) == ["current tab [9, 9, 30, 30] outside the span [25, 615]"]
        side = tabbed([504, 9, 96, 30])
        del side["current_tab_rect"]
        assert len(_tab_view_failures(side)) == 1
        failures = {}
        sides = _sides_82(sweep_82, ("fit",))
        assert len(sides) == len(NEW_82) * len(SWEEP)
        whole = [0, 0, FIT[0], FIT[1]]
        for stem, (side, _png, _scale) in sides.items():
            tab = side["tab"]
            found = _fit_failures(side, in_page=PAGE_BUTTONS_82) + _tab_view_failures(side)
            bars = [w for w in side["widgets"] if w["class"] == "QTabBar"]
            if len(bars) != 1:
                found.append("%d QTabBar entries" % len(bars))
            for w in bars + [_entry_72(side, "save"), _entry_72(side, "status_message")]:
                if w["in_viewport"] is not True or not _inside(w["geometry"], whole):
                    found.append("%s: %r not in view" % (w["objectName"] or w["class"],
                                                        w["geometry"]))
            page = _entry_72(side, PAGES_82[tab])["geometry"]
            if not _inside(page, whole):
                found.append("%s: %r outside %r" % (PAGES_82[tab], page, FIT))
            with_id, _without_id, absent = _controls_82(tab, "fit")
            controls = [w for w in side["widgets"] if w["objectName"] in with_id]
            if len(controls) != len(with_id):
                found.append("%d of the %d controls listed" % (len(controls), len(with_id)))
            found += ["%s: listed" % w["objectName"] for w in side["widgets"]
                      if w["objectName"] in absent]
            found += ["%s: %r outside the page %r" % (w["objectName"], w["geometry"], page)
                      for w in controls
                      if w["in_viewport"] and not _inside(w["geometry"], page, slack=1)]
            found += _page_bar_failures(side, PAGES_82[tab], controls)
            if found:
                failures[stem] = found
        assert failures == {}, failures
        return
    sides = _sides_82(sweep_82, PREFS_STATES, tabs=TABS_82, only=1.0)
    assert len(sides) == len(TABS_82) * len(PREFS_STATES), sorted(sides)
    failures = {stem: found for stem, (side, _png, _scale) in sides.items()
                if (found := _focus_failures(side["widgets"])[0])}
    assert failures == {}, failures
    skips = _focus_skips({stem: side for stem, (side, _png, _scale) in sides.items()})
    assert skips == {}, skips
    numbered = {stem: sum(w["focus_index"] is not None for w in side["widgets"])
                for stem, (side, _png, _scale) in sides.items()}
    assert all(count >= 2 for count in numbered.values()), numbered


@pytest.mark.timeout(1000)
@pytest.mark.parametrize("case", ["text_sweep", "dark"])
def test_cs16_step_8_2_runs(case, tmp_path):
    """CS-16, one run per case. [text_sweep] `--step 8_2 --text-scales 1.5,2.25
    --scales 1.0,3.0` → exit 0; the `defaults` and `all_on` screens of the 11 Preferences
    tabs and of `7_1`, named with `_t150` and `_t225`, and no `fit` screen (34 screens a
    scale and factor); on each sidecar of the five new tabs the sweep checks,
    `application_font.point_size` = 9 × the factor and `text_size.effective` = the
    factor; at text factor 2.25 and scale 1.0 each `minimum_size_hint` lies within 640 ×
    312. [dark] `--color-scheme dark --scales 1.0` → exit 0, the file set of one scale,
    and each of the 33 Preferences sidecars reads `color_scheme_requested` `dark` and
    `color_scheme` `Unknown` (the dark check offscreen)."""
    def run(out, *extra, timeout=TIMEOUT_S):
        r = _cli("8_2", out, *extra, "--platform", "offscreen", timeout=timeout)
        return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})

    if case == "dark":
        sides = _sides_82(run(tmp_path / "dark", "--color-scheme", "dark", "--scales", "1.0",
                              timeout=600), PREFS_STATES, scales=(1.0,), tabs=TABS_82)
        schemes = {stem: (side["color_scheme_requested"], side["color_scheme"])
                   for stem, (side, _png, _scale) in sides.items()}
        assert len(schemes) == 33 and set(schemes.values()) == {("dark", "Unknown")}, schemes
        return
    r, files = run(tmp_path / "text", "--text-scales", "1.5,2.25", "--scales", "1.0,3.0",
                   timeout=900)
    failures, over, count = {}, {}, 0
    for factor in (1.5, 2.25):
        suffix = "_t%d" % round(factor * 100)
        part = {n: p for n, p in files.items()
                if suffix + "." in n or n.startswith("tray_icon_")}
        sides = _sides_82((r, part), STATES, scales=(1.0, 3.0), suffix=suffix, fit=False)
        count += len(part) - len(ICONS_71) * len(ICON_SIZES_71)
        for stem, (side, png, scale) in sides.items():
            found = _sweep_failures(side, _png_size(png))
            if side["application_font"]["point_size"] != 9 * factor:
                found.append("application_font %r" % side["application_font"])
            if side["text_size"]["effective"] != factor:
                found.append("text_size %r" % side["text_size"])
            hint = side["minimum_size_hint"]
            if (factor, scale) == (2.25, 1.0) and (hint[0] > FIT[0] or hint[1] > FIT[1]):
                over[stem] = hint
            if found:
                failures[stem] = found
    assert failures == {}, failures
    assert len(files) == count + len(ICONS_71) * len(ICON_SIZES_71), len(files)
    assert over == {}, over


# ---- CS-17 (capture step `8_3`, thumbnail strip) -----------------------------------------------

POSITIONS_83 = ("bottom", "top", "left", "right")
# (kind, position) of the thumbnail screens of one scale, each in `defaults` and `all_on`
WINDOWS_83 = tuple(("history", p) for p in POSITIONS_83) + (("downloads", "bottom"),
                                                           ("selector", "bottom"))
FIT_BREADTHS_83 = (120, 300)
MENUS_83 = ("main", "position", "size", "limit", "rating")
TRAY_83 = ("main", "image", "rating")
THUMB_FILES_83 = tuple("capture-thumb-%02d.png" % i for i in range(12))
MISSING_83 = 5  # the fixture file that is not on disk: a row of size 0
ACTIVE_83 = 1  # `all_on`: the mark on row 2
THUMB_KEYS_83 = {"kind", "position", "breadth", "screen", "rows", "scroll", "geometry",
                 "title"}  # `title`: the window title of the kind
ROW_KEYS_83 = {"file", "geometry", "pixmap_size", "active", "in_viewport"}
CHECKED_83 = {"position": ["Bottom"], "size": ["120"], "limit": ["200"]}
VIEWPORT_83 = "qt_scrollarea_viewport"  # the `widgets` entry of the list view's viewport
# `tray_main` in the two other one-window states
TRAY_KINDS_83 = ("selector", "downloads")


def _tray_stems_83(tail):
    return (["tray_%s_thumbs_history_%s" % (tab, tail) for tab in TRAY_83]
            + ["tray_main_thumbs_%s_%s" % (kind, tail) for kind in TRAY_KINDS_83])


def _names_83(scales, suffix="", fit=True, windows=True):
    """The sorted file names of a `--step 8_3` run over `scales`: the set of `8_2`, and per
    scale 12 thumbnail screens, eight `fit` screens, five menu screens and five tray
    screens (three of `thumbs_history`, `tray_main` of `thumbs_selector` and
    `thumbs_downloads`): 30 stems. A text run (`windows` False) holds no thumbnail and no
    `fit` screen."""
    stems = []
    for scale in scales:
        tail = "%d%s" % (round(scale * 100), suffix)
        if windows:
            stems += ["thumbs_%s_%s_%s_%s" % (kind, position, state, tail)
                      for kind, position in WINDOWS_83 for state in STATES]
        if windows and fit:
            stems += ["thumbs_history_%s_fit%d_%s" % (position, breadth, tail)
                      for position in POSITIONS_83 for breadth in FIT_BREADTHS_83]
        stems += ["thumbs_menu_%s_%s" % (state, tail) for state in MENUS_83]
        stems += _tray_stems_83(tail)
    names =[s + ".png" for s in stems] + [s + ".widgets.json" for s in stems]
    return sorted(_names_82(scales, suffix, fit and windows) + names)


def _strip_failures(side, state):
    """The strip rules (rows, window placement, mark, scroll bar) and the strip fit rule on
    one thumbnail sidecar. The title is the one of the kind, and a decoded row lies inside the
    viewport across the strip, the viewport read from its `widgets` entry."""
    from tests.qt import _thumbs

    out = []
    missing = THUMB_KEYS_83 - set(side)
    if missing:
        return ["keys missing %r" % sorted(missing)]
    position, screen, window = side["position"], side["screen"], side["geometry"]
    rows = side["rows"]
    horizontal = position in ("bottom", "top")
    along, across = (0, 1) if horizontal else (1, 0)
    if side["title"] != _thumbs.TITLES.get(side["kind"]):
        out.append("title %r for kind %r" % (side["title"], side["kind"]))
    ports = [w["geometry"] for w in side["widgets"] if w["objectName"] == VIEWPORT_83]
    if len(ports) != 1:
        return out + ["%d viewport entries" % len(ports)]
    port = ports[0]
    if not _inside(window, screen):
        out.append("window %r outside the screen %r" % (window, screen))
    flush = {"bottom": window[1] + window[3] == screen[1] + screen[3],
             "top": window[1] == screen[1], "left": window[0] == screen[0],
             "right": window[0] + window[2] == screen[0] + screen[2]}
    if not flush[position]:
        out.append("window %r not flush with the %s edge of %r" % (window, position, screen))
    before = window[along] - screen[along]
    after = screen[along] + screen[along + 2] - window[along] - window[along + 2]
    if abs(before - after) > 1:
        out.append("window %r not centered along the edge of %r" % (window, screen))
    if [os.path.basename(r["file"]) for r in rows] != list(THUMB_FILES_83):
        out.append("rows %r" % [os.path.basename(r["file"]) for r in rows])
        return out
    if any(set(r) != ROW_KEYS_83 for r in rows):
        out.append("row keys %r" % sorted(set(rows[0])))
        return out
    starts = [r["geometry"][along] for r in rows]
    if starts != sorted(starts):
        out.append("row order along the strip %r" % starts)
    for i, r in enumerate(rows):
        g = r["geometry"]
        decoded = i != MISSING_83
        if decoded is (g[along + 2] == 0) or decoded is (r["pixmap_size"][along] == 0):
            out.append("row %d: geometry %r, pixmap_size %r" % (i, g, r["pixmap_size"]))
        # a strip whose breadth and scroll bar exceed the screen is as wide across as the
        # screen (`strip_rect` clamps: breadth 300 and a 14 px bar on the 312 px `fit`
        # screen), and the bar then takes its extent from the rows
        clamped = window[across + 2] == screen[across + 2]
        if decoded and not clamped and (
                g[across] < port[across]
                or g[across] + g[across + 2] > port[across] + port[across + 2]):
            out.append("row %d cut across the strip: %r in the viewport %r" % (i, g, port))
        if decoded and abs(r["pixmap_size"][across] - g[across + 2] * side["scale"]) > 1:
            out.append("row %d: pixmap_size %r for %r at scale %r" % (
                i, r["pixmap_size"], g, side["scale"]))
    scroll = side["scroll"]
    if scroll["orientation"] != ("horizontal" if horizontal else "vertical"):
        out.append("scroll %r" % scroll)
    if any(r["in_viewport"] is False for r in rows) and not scroll["maximum"] > 0:
        out.append("a row out of view and scroll.maximum %r" % scroll["maximum"])
    bars = [w for w in side["widgets"] if w["class"] == "QScrollBar"]
    if len(bars) != (1 if scroll["visible"] else 0):
        out.append("%d scroll bars listed, scroll.visible %r" % (len(bars), scroll["visible"]))
    active = [i for i, r in enumerate(rows) if r["active"]]
    if active != ([ACTIVE_83] if state == "all_on" else []):
        out.append("active rows %r in %s" % (active, state))
    return out


def _seam_failures(png, side):
    """The seam rule of the thumbnail strip: no
    device pixel line across the strip between the first and the last painted line of the
    image holds the palette's `Base` color alone. A line is read over the viewport's
    extent across the strip; seven probes come before the full read."""
    import math

    from PySide6.QtGui import QColor, QImage

    ports = [w["geometry"] for w in side["widgets"] if w["objectName"] == VIEWPORT_83]
    if len(ports) != 1:
        return []  # `_strip_failures` holds the line
    image = QImage(str(png))
    base = QColor(side["palette"]["base"]).rgb()
    horizontal = side["position"] in ("bottom", "top")
    start, extent = (ports[0][1], ports[0][3]) if horizontal else (ports[0][0], ports[0][2])
    low = math.ceil(start * side["scale"])
    high = min(math.floor((start + extent) * side["scale"]),
               image.height() if horizontal else image.width())
    if high <= low:
        return ["seam: no viewport extent across the strip (%d, %d)" % (low, high)]
    probes = sorted({low + (high - low) * k // 8 for k in range(1, 8)})

    def pixel(line, at):
        return image.pixel(line, at) if horizontal else image.pixel(at, line)

    def bare(line):
        return (all(pixel(line, at) == base for at in probes)
                and all(pixel(line, at) == base for at in range(low, high)))

    lines = [bare(line) for line in range(image.width() if horizontal else image.height())]
    painted = [n for n, is_bare in enumerate(lines) if not is_bare]
    if not painted:
        return ["seam: no painted line"]
    inside = [n for n in range(painted[0], painted[-1]) if lines[n]]
    return ["%d base-color lines across the strip, first at %d" % (len(inside), inside[0])] \
        if inside else []


def _planted_83(position="bottom", state="defaults"):
    """A thumbnail sidecar that passes `_strip_failures`: 12 rows of 100 on a 1920 x 1032
    screen at breadth 120, the missing file's row of size 0; the viewport fills the
    window."""
    horizontal = position in ("bottom", "top")
    total, screen = 1100, [0, 0, 1920, 1032]
    window = {"bottom": [410, 912, total, 120], "top": [410, 0, total, 120],
              "left": [0, 0, 223, 1032], "right": [1697, 0, 223, 1032]}[position]
    rows, at = [], 0
    for i, name in enumerate(THUMB_FILES_83):
        size = 0 if i == MISSING_83 else 100
        g = [at, 0, size, 120] if horizontal else [0, at, 223, size]
        pixmap = [size, 120] if horizontal else [223, size]
        rows.append({"file": "C:\\capture\\" + name, "geometry": g,
                     "pixmap_size": pixmap if size else [0, 0],
                     "active": state == "all_on" and i == ACTIVE_83,
                     "in_viewport": at < window[2 if horizontal else 3]})
        at += size
    return {"kind": "history", "position": position, "breadth": 120, "screen": screen,
            "geometry": window, "rows": rows, "scale": 1.0, "title": "Variety History",
            "palette": {"base": "#ffffff"},
            "widgets": [{"objectName": VIEWPORT_83, "class": "QWidget",
                         "geometry": [0, 0, window[2], window[3]]}],
            "scroll": {"orientation": "horizontal" if horizontal else "vertical", "value": 0,
                       "maximum": 0 if horizontal else 68, "visible": False}}


@pytest.fixture(scope="module")
def sweep_83(tmp_path_factory):
    """One `--step 8_3 --scales <the seven>` run, shared by CS-17 [sweep], [fit], [menu]
    and [tray_states]."""
    out = tmp_path_factory.mktemp("step83_sweep")
    r = _cli("8_3", out, "--scales", ",".join(str(s) for s in SWEEP), "--platform",
             "offscreen", timeout=1200)
    return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})


def _sides_83(run, stems_of, scales=SWEEP, suffix="", fit=True, windows=True):
    """{stem: (sidecar, png, scale)} for the stems `stems_of(tail)` gives per scale; the
    run's exit code and file set are checked first."""
    r, files = run
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    names = _names_83(scales, suffix, fit, windows)
    assert sorted(files) == names, sorted(set(files) ^ set(names))[:12]
    out = {}
    for scale in scales:
        for stem in stems_of("%d%s" % (round(scale * 100), suffix)):
            out[stem] = (_load(files[stem + ".widgets.json"]), files[stem + ".png"], scale)
    return out


def _window_stems(tail):
    return ["thumbs_%s_%s_%s_%s" % (kind, position, state, tail)
            for kind, position in WINDOWS_83 for state in STATES]


def _fit_stems(tail):
    return ["thumbs_history_%s_fit%d_%s" % (position, breadth, tail)
            for position in POSITIONS_83 for breadth in FIT_BREADTHS_83]


def _menu_stems(tail):
    return ["thumbs_menu_%s_%s" % (state, tail) for state in MENUS_83] + _tray_stems_83(tail)


def _menu_rows(side):
    return [(w["text"], w["enabled"], w["checked"]) for w in side["widgets"]
            if w["kind"] != "separator"]


@pytest.mark.timeout(1300)
@pytest.mark.parametrize("case", ["sweep", "fit", "menu", "tray_states"])
def test_cs17_step_8_3(case, sweep_83, tmp_path):
    """CS-17, on one `--step 8_3` run over the seven sweep scales. The file set is
    `_names_83`. [sweep] controls first: a planted sidecar passes `_strip_failures` at
    each position in both states; one with two active rows, one whose window is 10 px off
    its edge and one whose missing file has a pixmap give one line each. `STEPS` holds
    `8_3`. Then the 12 thumbnail screens a scale: `step` `8_3`, `dialog` `thumbs`, the
    kind, position and breadth 120 of the name; `size` equals `requested_size`;
    `image_size` is the PNG's size and `size` × scale ± 1 px; no PNG of one color; the
    rules of `_strip_failures` (12 rows in fixture order, the missing file's row of size
    0, no row cut across the strip, the window flush with its edge of `screen`, centered
    and inside it, the mark on row 2 in `all_on` alone, one scroll bar listed when
    `scroll.visible`). [fit] the eight `fit` screens a scale on the 640 x 312 screen: the
    rules of `_strip_failures`, `breadth` of the name, and the extent across the strip at
    most the screen's. [menu] the five menu screens a scale: the sweep rules of a menu
    sidecar (`image_size` = `size_hint` × scale ± 1 px); `main` lists the spec's
    top-level labels for the captured file, the three option submenus their values with
    one checked entry (Bottom, 120, 200), `rating` the five star rows, Unrated and
    Rejected. [tray_states] `tests/qt/tray_expected_states.json` holds the state
    `thumbs_history` with History visible and checked and Wallpaper
    Selector and Recent Downloads visible and unchecked, and no state `thumbs_on`; the
    `tray_main_thumbs_history` and `tray_image_thumbs_history` sidecars equal the
    table's visible rows of that state (label, enabled, checked) in spec order at each
    scale, and `tray_rating_thumbs_history` lists the rating rows.
    [sweep] and [fit] also read the sidecar `title` and hold each
    decoded row inside the viewport entry of `widgets` across the strip, and run the seam
    rule `_seam_failures` on each strip image; [sweep] holds five more planted controls (a
    viewport 12 px short, a wrong title, no viewport entry, a `Base` line on a planted
    image, the child's `_preview_failures` lines); [tray_states] also reads the states
    `thumbs_selector` and `thumbs_downloads` and their `tray_main` sidecars."""
    from tests.qt import _thumbs

    if case == "sweep":
        for position in POSITIONS_83:
            for state in STATES:
                assert _strip_failures(_planted_83(position, state), state) == [], (position,
                                                                                    state)
        side = _planted_83(state="all_on")
        side["rows"][3]["active"] = True
        assert _strip_failures(side, "all_on") == ["active rows [1, 3] in all_on"]
        side = _planted_83()
        side["geometry"][1] -= 10
        assert _strip_failures(side, "defaults") == [
            "window [410, 902, 1100, 120] not flush with the bottom edge of [0, 0, 1920, 1032]"]
        side = _planted_83()
        side["rows"][MISSING_83]["pixmap_size"] = [100, 120]
        assert len(_strip_failures(side, "defaults")) == 1
        # a viewport 12 px short across the strip (the scroll bar inside
        # the breadth) gives one line for each decoded row; a wrong title
        # one line; a sidecar with no viewport entry one line
        side = _planted_83()
        side["widgets"][0]["geometry"][3] -= 12
        short = _strip_failures(side, "defaults")
        assert len(short) == 11 and all("cut across the strip" in line for line in short), short
        side = _planted_83()
        side["title"] = "Variety Images"
        assert _strip_failures(side, "defaults") == [
            "title 'Variety Images' for kind 'history'"]
        side = _planted_83()
        side["widgets"] = []
        assert _strip_failures(side, "defaults") == ["0 viewport entries"]
        # the seam rule on a planted image, one `Base` line between two
        # painted spans; `Base` lines before the first and after the last painted line pass
        from PySide6.QtGui import QColor, QImage

        side, planted = _planted_83(), tmp_path / "seam.png"
        image = QImage(1100, 120, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        for x in range(100, 900):
            for y in range(120):
                image.setPixelColor(x, y, QColor(210, 86, 86))
        assert image.save(str(planted))
        assert _seam_failures(planted, side) == []
        for y in range(120):
            image.setPixelColor(571, y, QColor("#ffffff"))
        assert image.save(str(planted))
        assert _seam_failures(planted, side) == [
            "1 base-color lines across the strip, first at 571"]
        capture = _module()
        assert "8_3" in capture.STEPS, capture.STEPS
        # known-bad `preview_live`: a pending preview handle or a thumbnail window after a
        # Preferences screen is a failure line of the child
        import types

        def planted_rig(handle, windows):
            return types.SimpleNamespace(
                prefs=types.SimpleNamespace(sources=types.SimpleNamespace(_preview=handle)),
                shell=types.SimpleNamespace(_windows=windows))

        assert capture._preview_failures(planted_rig(None, {}), "p") == []
        assert capture._preview_failures(planted_rig(object(), {}), "p") == [
            "p: a sources preview is pending"]
        assert capture._preview_failures(planted_rig(None, {"thumbs": object()}), "p") == [
            "p: a thumbnail window exists after a Preferences screen"]
        failures = {}
        sides = _sides_83(sweep_83, _window_stems)
        assert len(sides) == 12 * len(SWEEP)
        for stem, (side, png, scale) in sides.items():
            parts = stem.split("_")
            kind, position, state = parts[1], parts[2], "_".join(parts[3:-1])
            found = _size_failures(side)
            named = [side["step"], side["dialog"], side["scale"], side.get("kind"),
                     side.get("position"), side.get("breadth")]
            if named != ["8_3", "thumbs", scale, kind, position, 120]:
                found.append("named %r" % named)
            size = _png_size(png)
            if tuple(side["image_size"]) != size or any(
                    abs(px - logical * scale) > 1 for px, logical in zip(size, side["size"])):
                found.append("image_size %r, PNG %r, size %r" % (side["image_size"], size,
                                                                 side["size"]))
            if _uniform(png):
                found.append("one color")
            found += _strip_failures(side, state)
            found += _seam_failures(png, side)
            if found:
                failures[stem] = found
        assert failures == {}, failures
        return
    if case == "fit":
        failures = {}
        sides = _sides_83(sweep_83, _fit_stems)
        assert len(sides) == 8 * len(SWEEP)
        for stem, (side, png, _scale) in sides.items():
            position, breadth = stem.split("_")[2], int(stem.split("_")[3][3:])
            found = _strip_failures(side, "defaults") + _seam_failures(png, side)
            across = 3 if position in ("bottom", "top") else 2
            if (side.get("position"), side.get("breadth")) != (position, breadth):
                found.append("named %r" % [side.get("position"), side.get("breadth")])
            if "screen" in side and (side["screen"][2:] != list(FIT)
                                     or side["geometry"][across] > side["screen"][across]):
                found.append("screen %r, window %r" % (side["screen"], side["geometry"]))
            if found:
                failures[stem] = found
        assert failures == {}, failures
        return
    sides = _sides_83(sweep_83, _menu_stems)
    assert len(sides) == (len(MENUS_83) + len(TRAY_83) + len(TRAY_KINDS_83)) * len(SWEEP)
    if case == "menu":
        spec = _thumbs.spec()
        for stem, (side, png, scale) in sides.items():
            if not stem.startswith("thumbs_menu_"):
                continue
            _menu_sweep(stem, side, png, scale)
            state, texts = stem.split("_")[2], [row[0] for row in _menu_rows(side)]
            values = side["state_values"]
            if state == "main":
                # the captured file's operation is `both`, the one that shows the copy and
                # the move entry; `_thumbs.expected` holds the tray's label rule
                assert values["favorites"] == "both", (stem, values)
                want = [label for path, label, kind in _thumbs.expected(
                    spec, values["file"], origin=values.get("origin"),
                    operation=values["favorites"])
                    if path == () and kind != "separator"]
                assert texts == want, (stem, texts)
            elif state == "rating":
                assert texts == _thumbs.STARS + ["Unrated", "Rejected"], (stem, texts)
            else:
                want = [e["label"] for e in spec["entries"]
                        if e["id"] and e["id"].startswith(state + "_")]
                assert texts == want, (stem, texts)
                assert [row[0] for row in _menu_rows(side) if row[2]] == CHECKED_83[state], stem
        return
    spec = _load(HERE / "indicator_menu_spec.json")
    table = _load(HERE / "tray_expected_states.json")
    # one window exists, so one kind is checked (`ThumbsManager.py:479-480`)
    assert "thumbs_history" in table["states"], sorted(table["states"])
    assert "thumbs_on" not in table["states"]
    # the two other one-window states, each with its one
    # entry checked, on `tray_main`
    by_state = {}
    for name in ("history",) + TRAY_KINDS_83:
        assert "thumbs_" + name in table["states"], sorted(table["states"])
        state = table["states"]["thumbs_" + name]
        assert state["thumbs_showing"] == name, (name, state["thumbs_showing"])
        by_state[name] = {r["id"]: r for r in state["rows"]}
        kinds = {i: (by_state[name][i]["visible"], by_state[name][i]["checked"])
                 for i in ("history", "selector", "downloads")}
        assert kinds == {i: (True, i == name) for i in kinds}, (name, kinds)
    menus = {"main": [], "image": ["&Image"]}
    seen = set()
    for stem, (side, png, scale) in sides.items():
        if not stem.startswith("tray_"):
            continue
        _menu_sweep(stem, side, png, scale)
        tab, got = stem.split("_")[1], _menu_rows(side)
        rows = by_state[stem.split("_")[3]]
        seen.add((tab, stem.split("_")[3]))
        assert side["state_values"]["thumbs_showing"] == stem.split("_")[3], stem
        if tab == "rating":
            assert [row[0] for row in got] == _thumbs.STARS + ["Unrated", "Rejected"], stem
            continue
        ids = [e["id"] for e in spec["entries"] if e["path"] == menus[tab] and e["id"]]
        want = [(rows[i]["label"], rows[i]["enabled"], rows[i]["checked"])
                for i in ids if rows[i]["visible"]]
        assert got == want, (stem, got, want)
    assert seen == {(tab, "history") for tab in TRAY_83} | {
        ("main", kind) for kind in TRAY_KINDS_83}, sorted(seen)


@pytest.mark.timeout(1000)
@pytest.mark.parametrize("case", ["text_sweep", "dark"])
def test_cs17_step_8_3_runs(case, tmp_path):
    """CS-17, one run per case. [text_sweep] `--step 8_3 --text-scales 1.5,2.25
    --scales 1.0,3.0` → exit 0; the text set of `8_2` and, named with `_t150` and `_t225`,
    the five menu screens and the three tray screens of `thumbs_history`, with no thumbnail
    screen (the strip holds no text); each of them passes the menu sweep rules with
    `application_font.point_size` = 9 × the factor. [dark] `--color-scheme dark --scales
    1.0` → exit 0, the file set of one scale, and each of the 28 thumbnail, `fit`, menu
    and tray sidecars of `8_3` reads `color_scheme_requested` `dark` and `color_scheme`
    `Unknown`."""
    def run(out, *extra, timeout=TIMEOUT_S):
        r = _cli("8_3", out, *extra, "--platform", "offscreen", timeout=timeout)
        return r, ({p.name: p for p in sorted(out.iterdir())} if out.is_dir() else {})

    if case == "dark":
        sides = _sides_83(run(tmp_path / "dark", "--color-scheme", "dark", "--scales", "1.0",
                              timeout=700),
                          lambda tail: _window_stems(tail) + _fit_stems(tail) + _menu_stems(tail),
                          scales=(1.0,))
        schemes = {stem: (side["color_scheme_requested"], side["color_scheme"])
                   for stem, (side, _png, _scale) in sides.items()}
        assert len(schemes) == 30 and set(schemes.values()) == {("dark", "Unknown")}, schemes
        return
    r, files = run(tmp_path / "text", "--text-scales", "1.5,2.25", "--scales", "1.0,3.0",
                   timeout=900)
    assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    for factor in (1.5, 2.25):
        suffix = "_t%d" % round(factor * 100)
        part = {n: p for n, p in files.items()
                if suffix + "." in n or n.startswith("tray_icon_")}
        sides = _sides_83((r, part), _menu_stems, scales=(1.0, 3.0), suffix=suffix,
                          fit=False, windows=False)
        assert len(sides) == 20, sorted(sides)
        for stem, (side, png, scale) in sides.items():
            _menu_sweep(stem, side, png, scale)
            assert side["application_font"]["point_size"] == 9 * factor, (
                stem, side["application_font"])
            assert side["text_size"]["effective"] == factor, (stem, side["text_size"])
