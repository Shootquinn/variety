"""CS-01..CS-07: `scripts/qt/capture_screens.py` (TP-6.4b; `tests/qt/affordance_standard.md`
part A; gameplan Step Details "Dialog affordance standard"; Manager §4 item 15, P-5). Offscreen
only; every file goes under `tmp_path`.

Interface this suite fixes (DECLARED, red stage S15b):
- CLI `capture_screens.py --step N_k --out DIR [--scales A,B,...] [--scale S]
  [--platform offscreen|windows]`; `--out DIR` is required (S16). `--scales` lists the scales
  of one run, each from `SWEEP` (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0), default `1.0,1.5`; any
  other value exits 2; `--scale` accepts each `SWEEP` value (S18 FIX-2). The file-name scale
  is the percent. With no `--scale` it runs one child per scale of `--scales`,
  the environment of `scale_env(S)` (per-screen factor 2, `QT_SCALE_FACTOR` S / 2; S17b) set
  before the child's `QApplication`; `child_argv(platform, scale, rest)`
  is the child's argv (S16r F-5 c). With no `--platform` it runs offscreen; `--platform
  windows` exits 2 when the environment holds `QT_QPA_PLATFORM=offscreen` (S16r F-5 b). Exit 0
  when every screen is written; exit 1 naming the screen when a grab fails the script's check.
- `--step fixture` captures `tests/qt/fixtures/about_stub.py` `build(state)` in both states as
  `fixture_main_{state}_{scale}.png` + `.widgets.json` (the zero row before 7.1).
- `--step 6_4` captures the tray menus from a fake engine: `tray_main`, `tray_image`,
  `tray_quote` × `defaults`, `all_on` × `100`, `150`; a submenu whose parent entry is hidden in
  that state is not captured (D2-2: `not_captured` of the expected table). The `all_on` file
  is a JPEG named `file_basename` of `tests/qt/tray_expected_states.json`.
- Sidecar keys per the standard, plus `size_hint` `[w, h]` for a menu (`QMenu.sizeHint()`,
  logical pixels; CS-05 compares it with `image_size`, S14 D2-5) and `device_pixel_ratio`
  (the ratio of the grab; the script exits 1 unless it equals the scale, S17).
- In-process: `sidecar_widgets(top)` → the `widgets` list of a `QWidget` or `QMenu`.
The tests start the script through `tests/_harness/child.py` (guards armed in the child).
"""

import ast
import importlib.util
import json
import os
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
TOP_KEYS = {"image", "step", "dialog", "tab", "state", "scale", "platform", "style",
            "color_scheme", "qt_version", "image_size", "state_values", "widgets"}
WIDGET_KEYS = {"objectName", "text", "enabled", "geometry", "class", "kind", "checked"}


def _cli(step, out, *extra, qt_platform="offscreen"):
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
                          timeout=TIMEOUT_S)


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
    """One `--step fixture` run (two scale children) shared by CS-01 and CS-04."""
    return _capture("fixture", tmp_path_factory.mktemp("fixture_screens"))


# ---- CS-01 (zero), CS-02 (known-bad), CS-04 ---------------------------------------------------

@pytest.mark.timeout(150)
@pytest.mark.parametrize("case", ["files", "sidecar"])
def test_cs01_fixture_capture(case, fixture_run):
    """CS-01 [files] 4 PNG + 4 sidecars named `fixture_main_{state}_{scale}`; [sidecar] each
    sidecar has the standard's keys and lists each visible child with `objectName`, text,
    enabled and 4 geometry integers inside the 320 × 160 logical rectangle at both scales
    (D2-6; S16 FIX-5)."""
    from tests.qt.fixtures import about_stub

    stems = ["fixture_main_%s_%s" % (state, scale) for state in STATES for scale in SCALES]
    if case == "files":
        want = sorted([s + ".png" for s in stems] + [s + ".widgets.json" for s in stems])
        assert sorted(fixture_run) == want, sorted(fixture_run)
        return
    for stem in stems:
        side = _load(fixture_run[stem + ".widgets.json"])
        state, scale = stem.split("_main_")[1].rsplit("_", 1)
        assert TOP_KEYS <= set(side), sorted(TOP_KEYS - set(side))
        assert (side["image"], side["step"], side["dialog"], side["tab"], side["state"],
                side["scale"], side["platform"]) == (stem + ".png", "fixture", "fixture",
                                                     "main", state, SCALES[scale], "offscreen")
        assert tuple(side["image_size"]) == _png_size(fixture_run[stem + ".png"])
        assert side["device_pixel_ratio"] == SCALES[scale], side["device_pixel_ratio"]
        by_name = {w["objectName"]: w for w in side["widgets"]}
        assert sorted(by_name) == sorted(about_stub.VISIBLE), sorted(by_name)
        for name, w in by_name.items():
            assert WIDGET_KEYS <= set(w), (name, sorted(WIDGET_KEYS - set(w)))
            assert w["text"] == about_stub.TEXT[name], w
            assert isinstance(w["enabled"], bool), w
            assert len(w["geometry"]) == 4 and all(type(v) is int for v in w["geometry"]), w
            x, y, width, height = w["geometry"]
            assert x >= 0 and y >= 0 and width > 0 and height > 0, w
            assert x + width <= about_stub.SIZE[0] and y + height <= about_stub.SIZE[1], w
        assert by_name["btn_extra"]["enabled"] is (state == "all_on")
        assert by_name["chk_option"]["checked"] is (state == "all_on")
        assert by_name["lbl_title"]["checked"] is None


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
            names = [a.name for a in node.names]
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
    `menu.popup()` → 3 hits (S16 FIX-6); then the script: no `grabWindow`, `ImageGrab`,
    `showMessage`, `clipboard`, `QScreen`, `popup`, `exec`, `exec_`, no `variety.host` or
    `variety.platform.windows`, and at least one `.grab()` call."""
    planted = tmp_path / "planted.py"
    planted.write_text("import variety.host\nshot = screen.grabWindow(0)\nmenu.popup()\n",
                       encoding="utf-8")
    assert _forbidden(planted) == (["1: variety.host", "2: grabWindow", "3: popup"], 0)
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
    the menus not captured are the table's `not_captured`, D2-2, S16 FIX-5). Per sidecar:
    `platform` is `offscreen`; the visible non-separator entries, in order, equal the
    `tray_expected_states.json` rows of that menu and state with `visible` true (label, enabled,
    checked) in spec order; entry `y` strictly increasing, each `w` and `h` > 0, the last
    bottom ≤ the `size_hint` height; `image_size` = `size_hint` × scale ± 1 px = the PNG's
    size; the PNG is not one colour; `state_values` equal the table's."""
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


# ---- CS-06 (S16r F-5 b, c) --------------------------------------------------------------------

@pytest.mark.timeout(150)
@pytest.mark.parametrize("case", ["default", "refused", "argv"])
def test_cs06_platform_choice(case, tmp_path):
    """CS-06 [default] (zero) no `--platform`, `QT_QPA_PLATFORM` removed from the parent
    environment → exit 0, every sidecar at both scales reads `platform` `offscreen`; [refused]
    (known-bad) `--platform windows` under `child.py` → exit 2, stderr names
    `QT_QPA_PLATFORM`, the output folder holds no file; [argv] `child_argv("offscreen", ...)`
    holds the `child.py` path at index 1, `child_argv("windows", ...)` holds no `child.py`;
    for each sweep scale S, `scale_env(S)` holds 8 per-screen factors, none equal to 1,
    `float(QT_SCALE_FACTOR)` x that factor = S, and the rounding policy `PassThrough` (S18
    FIX-1: a per-screen factor of 1 passes offscreen and fails on a host at 150 %)."""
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


# ---- CS-07 (S18 FIX-2; standard part E) -------------------------------------------------------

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
    checked), in order; the PNG is not one colour. Columns are allowed."""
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
    """CS-07 [bad_scale] (TP-7.1a; invariant at `f0fece5`, `scripts/qt/capture_screens.py`
    `_scales`): control first, `--step fixture --scales 1.0,1.25` → exit 0, 4 PNG + 4 sidecars
    at 100 and 125; then `--scales 1.0,1.1` → exit 2, stderr names the value, no file under
    `--out`."""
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
