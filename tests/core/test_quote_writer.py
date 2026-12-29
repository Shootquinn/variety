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

r"""QW-02..QW-09: Pillow `QuoteWriter` (`QuoteWriter.py:81-160` upstream layout,
`engine.py:112-117`, `host.py:142-143`, `core_boundary.py:54` at `7826928`).

Interface (`variety/QuoteWriter.py`, no `cairo`, `gi`, `PySide6`):
- `QuoteWriter.make_renderer(platform)` → the engine's `quote_renderer`
  `(quote, author, src, dst, options) -> None`: opens `src`, draws, saves `dst` (format by
  extension); runs on the calling thread.
- `QuoteWriter.layout(size, quote, author, options, platform, *, wrap_width=None)` → a layout
  with `font` (the `ImageFont`), `wrap_width` (px), `lines` (the wrapped quote lines) and `box`
  `(x, y, w, h)` (the background rectangle); `wrap_width` overrides the width the options give.
- `QuoteWriter.draw(image, layout, options)` → a new RGB image with the quote drawn.
Fonts: `options.quotes_font` through `fontspec.parse` and `platform.find_font_file`; no file →
`ImageFont.load_default(size)` and one WARNING on logger `variety`.

Fixtures (`tests/fixtures/quotes/*.json`): quote, author, solid background RGB, option
overrides over the Options quote defaults (`Options.py` `set_defaults`: `Serif 30`, text
(255, 255, 255), background (80, 80, 80) at 55 %, width 70, hpos 100, vpos 40, shadow off).
Each renders on a 1920x1080 solid image; the session FakePlatform has geometry (1920, 1080),
scale 1.0 and `Serif` normal normal = this host's Times New Roman file
(the Windows backend's `find_font_file`, read-only registry, as CF-02); PROVENANCE.md records the
path and SHA-256. References `ref_<name>.png` are frozen.
"""

import ast
import importlib
import json
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops

from tests.core import _quote_compare as qc
from tests.core.test_host import host_rig  # noqa: F401 - fixture (HM-01 rig; `loop=`)
from variety.platform import get_platform
from variety.platform.base import DisplayGeometry

CLONE = Path(__file__).resolve().parents[2]
FIX = CLONE / "tests" / "fixtures" / "quotes"
QUOTEWRITER_PY = CLONE / "variety" / "QuoteWriter.py"
SIZE = (1920, 1080)
DEFAULTS = dict(quotes_font="Serif 30", quotes_text_color=(255, 255, 255),
                quotes_bg_color=(80, 80, 80), quotes_bg_opacity=55, quotes_text_shadow=False,
                quotes_width=70, quotes_hpos=100, quotes_vpos=40)


def _qw():
    return importlib.import_module("variety.QuoteWriter").QuoteWriter


def _host_font(family):
    from variety.platform.windows import WindowsPlatform

    path = WindowsPlatform().find_font_file(family, "normal", "normal")
    assert path and os.path.isfile(path), (family, path)
    return path


def _fixture(name):
    return json.loads((FIX / ("%s.json" % name)).read_text(encoding="utf-8"))


def _options(**over):
    opts = dict(DEFAULTS)
    opts.update(over)
    for k in ("quotes_text_color", "quotes_bg_color"):
        opts[k] = tuple(opts[k])
    return SimpleNamespace(**opts)


def _platform(font="Serif"):
    p = get_platform()
    p.set_geometry(DisplayGeometry(primary=SIZE, virtual=SIZE, scale=1.0))
    if font:
        p.set_font("Serif", "normal", "normal", _host_font(font))
    return p


def _source(tmp_path, rgb):
    src = tmp_path / ("src_%d_%d_%d.png" % tuple(rgb))
    if not src.exists():
        Image.new("RGB", SIZE, tuple(rgb)).save(src)
    return src


def _render(tmp_path, name, platform, tag="out", **over):
    """Render fixture `name` through `make_renderer(platform)`; returns the RGB image."""
    fx = _fixture(name)
    options = _options(**dict(fx["options"], **over))
    src = _source(tmp_path, fx["background"])
    dst = tmp_path / ("%s_%s.png" % (name, tag))
    _qw().make_renderer(platform)(fx["quote"], fx["author"], str(src), str(dst), options)
    with Image.open(dst) as im:
        return im.convert("RGB")


def _reference(name):
    ref = FIX / ("ref_%s.png" % name)
    assert ref.is_file(), "reference %s absent" % ref.name
    with Image.open(ref) as im:
        return im.convert("RGB")


# ---------------------------------------------------------------- QW-02


@pytest.mark.parametrize("name", ["short", "long_wrap", "author_shadow"])
def test_qw02_fixture_matches_reference(name, tmp_path):
    """QW-02: render → fraction against
    `ref_<name>.png` ≤ the tolerance."""
    got = _render(tmp_path, name, _platform())
    f = qc.fraction(got, _reference(name))
    print("QW-02 [%s] fraction %.6f" % (name, f))
    assert f <= qc.TOLERANCE, f


# ---------------------------------------------------------------- QW-03

_QW03 = r'''
import json, sys
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from PIL import Image
from variety.platform.base import DisplayGeometry
from variety.platform.fake import FakePlatform
from variety.QuoteWriter import QuoteWriter
spec = json.loads(sys.argv[2])
p = FakePlatform(spec["root"])
p.set_geometry(DisplayGeometry(primary=(1920, 1080), virtual=(1920, 1080), scale=1.0))
p.set_font("Serif", "normal", "normal", spec["font"])
Image.new("RGB", (1920, 1080), tuple(spec["background"])).save(spec["src"])
o = dict(spec["options"])
o["quotes_text_color"], o["quotes_bg_color"] = tuple(o["quotes_text_color"]), tuple(o["quotes_bg_color"])
QuoteWriter.make_renderer(p)(spec["quote"], spec["author"], spec["src"], spec["dst"], SimpleNamespace(**o))
'''


def test_qw03_deterministic_across_processes(tmp_path):
    """QW-03 (zero): [short] rendered in two separate `-I` subprocesses (FakePlatform, no
    host, no member: the children import `QuoteWriter` and the fake platform only; the module
    is an `EXEMPT` row in `scripts/checks/child_bootstrap.py`) → 0 pixels
    over the threshold."""
    fx = _fixture("short")
    outs = []
    for i in (1, 2):
        d = tmp_path / ("run%d" % i)
        d.mkdir()
        spec = dict(root=str(d / "platform"), font=_host_font("Serif"), quote=fx["quote"],
                    author=fx["author"], background=fx["background"], src=str(d / "src.png"),
                    dst=str(d / "dst.png"), options=dict(DEFAULTS, **fx["options"]))
        env = dict(os.environ, VARIETY_PLATFORM="fake")
        r = subprocess.run([sys.executable, "-I", "-c", _QW03, str(CLONE), json.dumps(spec)],
                           capture_output=True, text=True, timeout=60, env=env, cwd=str(d))
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append(d / "dst.png")
    n = qc.counted(outs[0], outs[1])
    assert n == 0, n


# ---------------------------------------------------------------- QW-04


def _control_image(tmp_path, kind):
    fx = _fixture("short")
    qw = _qw()
    if kind == "color":
        return _render(tmp_path, "short", _platform(), "color", quotes_text_color=(255, 0, 0))
    if kind == "font":
        return _render(tmp_path, "short", _platform("Consolas"), "font")
    p = _platform()
    if kind == "shift3":
        # The background is one solid color, so the render moved down 3 px over that color
        # is the quote at vpos + 3.
        img = _render(tmp_path, "short", p, "shift3")
        moved = Image.new("RGB", SIZE, tuple(fx["background"]))
        moved.paste(img.crop((0, 0, SIZE[0], SIZE[1] - 3)), (0, 3))
        return moved
    options = _options(**fx["options"])
    lay = qw.layout(SIZE, fx["quote"], fx["author"], options, p)
    last = lay.lines[0].split()[-1]
    narrower = lay.wrap_width - int(lay.font.getlength(" " + last)) - 1
    lay2 = qw.layout(SIZE, fx["quote"], fx["author"], options, p, wrap_width=narrower)
    assert lay2.lines != lay.lines, (lay.lines, lay2.lines)
    with Image.open(_source(tmp_path, fx["background"])) as src:
        return qw.draw(src.convert("RGB"), lay2, options)


@pytest.mark.parametrize("kind", ["color", "shift3", "wrap_narrower", "font"])
def test_qw04_known_bad_controls(kind, tmp_path):
    """QW-04 (known-bad standing cases): against [short]'s reference, [color] text
    (255, 0, 0); [shift3] vpos + 3 px; [wrap_narrower] wrap width one word narrower (the first
    line's last word); [font] Serif → the Consolas file → each fraction > the tolerance;
    each fraction is printed; the tolerance is at most half the smallest recorded control
    (`qc.CONTROLS`)."""
    f = qc.fraction(_control_image(tmp_path, kind), _reference("short"))
    print("QW-04 [%s] fraction %.6f" % (kind, f))
    assert f > qc.TOLERANCE, f
    assert qc.TOLERANCE <= min(qc.CONTROLS.values()) / 2, (qc.TOLERANCE, qc.CONTROLS)


# ---------------------------------------------------------------- QW-05


def _ink_box(img, src):
    return ImageChops.difference(img, src).getbbox()


@pytest.mark.parametrize("case", ["hpos", "width", "bg_opacity", "shadow"])
def test_qw05_option_behavior(case, tmp_path):
    """QW-05 (quote options; `QuoteWriter.py:92`, `:123-129`, `:135`, `:149`):
    [hpos] 0 → the changed area starts at x 0, 100 → it ends at x 1920; [width] `long_wrap` at
    30 → more lines than at 70; [bg_opacity] 0 → the box corner equals the source, 100 → it
    equals `quotes_bg_color`; [shadow] on → pixels darker than the box fill inside the box,
    off → none."""
    p = _platform()
    fx = _fixture("short")
    with Image.open(_source(tmp_path, fx["background"])) as im:
        src = im.convert("RGB")
    if case == "hpos":
        left = _ink_box(_render(tmp_path, "short", p, "h0", quotes_hpos=0), src)
        right = _ink_box(_render(tmp_path, "short", p, "h100", quotes_hpos=100), src)
        assert left[0] == 0 and right[2] == SIZE[0], (left, right)
    elif case == "width":
        fl = _fixture("long_wrap")
        n = {}
        for w in (30, 70):
            o = _options(**dict(fl["options"], quotes_width=w))
            n[w] = len(_qw().layout(SIZE, fl["quote"], fl["author"], o, p).lines)
        assert n[30] > n[70], n
    elif case == "bg_opacity":
        for op, want in ((0, src.getpixel((0, 0))), (100, DEFAULTS["quotes_bg_color"])):
            o = _options(**dict(fx["options"], quotes_bg_opacity=op))
            x, y, _w, _h = _qw().layout(SIZE, fx["quote"], fx["author"], o, p).box
            img = _render(tmp_path, "short", p, "op%d" % op, quotes_bg_opacity=op)
            assert img.getpixel((int(x) + 1, int(y) + 1)) == tuple(want), (op, want)
    else:
        found = {}
        for on in (True, False):
            o = _options(**dict(fx["options"], quotes_text_shadow=on))
            x, y, w, h = (int(v) for v in _qw().layout(SIZE, fx["quote"], fx["author"], o, p).box)
            img = _render(tmp_path, "short", p, "sh%d" % on, quotes_text_shadow=on)
            fill = img.getpixel((x + 1, y + 1))
            box = img.crop((x, y, x + w, y + h))
            found[on] = sum(1 for px in box.get_flattened_data()
                            if all(c < f - 8 for c, f in zip(px, fill)))
        assert found[True] > 0 and found[False] == 0, found


# ---------------------------------------------------------------- QW-06


@pytest.mark.parametrize("case", ["lookup", "missing"])
def test_qw06_font_lookup(case, tmp_path, monkeypatch, caplog):
    """QW-06 (`fontspec.py:77-105`; Pillow 13.0.0 `load_default(size)`):
    [lookup] `Serif 30` → `find_font_file("Serif", "normal", "normal")` on the platform and
    `layout(...).font.size` 40 (30 pt at 96 dpi); [missing] no font file →
    `ImageFont.load_default(40)` used, one WARNING, the image written."""
    from PIL import ImageFont

    p = _platform(font=None if case == "missing" else "Serif")
    asked = []
    real = p.find_font_file
    monkeypatch.setattr(p, "find_font_file",
                        lambda *a: asked.append(a) or real(*a))
    sizes = []
    real_default = ImageFont.load_default
    monkeypatch.setattr(ImageFont, "load_default",
                        lambda size=None: sizes.append(size) or real_default(size))
    caplog.set_level(logging.WARNING, logger="variety")
    caplog.clear()
    img = _render(tmp_path, "short", p)
    assert img.size == SIZE
    assert ("Serif", "normal", "normal") in asked, asked
    warned = [r for r in caplog.records if r.levelno == logging.WARNING]
    if case == "lookup":
        assert sizes == [] and warned == [], (sizes, [r.getMessage() for r in warned])
        fx = _fixture("short")
        lay = _qw().layout(SIZE, fx["quote"], fx["author"], _options(**fx["options"]), p)
        assert lay.font.size == 40, lay.font.size
    else:
        assert sizes and all(s == 40 for s in sizes), sizes
        assert len(warned) == 1, [r.getMessage() for r in warned]


# ---------------------------------------------------------------- QW-07


def test_qw07_renders_off_the_owner_thread(tmp_path, monkeypatch, owner):
    """QW-07 (threading rule; `imaging.py` `apply_quote`): engine on a
    `ThreadScheduler` with quotes on and the renderer wrapped to record its thread; the set
    path (`set_wp_throttled` → worker → `apply_quote`) → the renderer ran once, off the owner
    thread, and wrote its output; `ThreadCheckingUIPort` records no violation."""
    from tests._harness.threadcheck import ThreadCheckingUIPort
    from tests.core._engine_support import _make_engine, _thread_violations, _wait_for
    from tests.core.test_imaging import _image

    ui = ThreadCheckingUIPort(owner)
    engine = _make_engine(tmp_path, monkeypatch, owner, ui)
    p = _platform()
    renderer = _qw().make_renderer(p)
    seen = []

    def wrapped(quote, author, src, dst, options):
        seen.append(threading.get_ident())
        renderer(quote, author, src, dst, options)
        seen.append(dst)

    engine.platform = p
    engine.quote_renderer = wrapped
    engine.quote = {"quote": "QW-07 quote", "author": "QW"}
    engine.options.quotes_enabled = True
    engine.set_wp_throttled(_image(tmp_path))
    assert _wait_for(lambda: len(seen) == 2, 10), seen
    assert seen[0] != owner.owner_thread(), seen
    assert os.path.isfile(seen[1]), seen
    engine.stop()
    assert _thread_violations() == []


# ---------------------------------------------------------------- QW-08


def test_qw08_core_boundary():
    """QW-08 (`core_boundary.py:69`): `QuoteWriter.py` is a boundary file; `core_boundary.py`
    exits 0; no `cairo`, `gi`, `PySide6` import in its AST."""
    sys.path.insert(0, str(CLONE / "scripts" / "checks"))
    try:
        core_boundary = importlib.import_module("core_boundary")
    finally:
        sys.path.remove(str(CLONE / "scripts" / "checks"))
    files = [Path(f).resolve() for f in core_boundary.boundary_files()]
    assert QUOTEWRITER_PY.resolve() in files
    r = subprocess.run([sys.executable, str(CLONE / "scripts" / "checks" / "core_boundary.py")],
                       capture_output=True, text=True, timeout=120, cwd=str(CLONE))
    assert r.returncode == 0, r.stdout + r.stderr
    roots = set()
    for node in ast.walk(ast.parse(QUOTEWRITER_PY.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    assert roots.isdisjoint({"cairo", "gi", "PySide6"}), roots


# ---------------------------------------------------------------- QW-09


def test_qw09_host_wires_renderer(host_rig, tmp_path):
    """QW-09 (`engine.py:128-133`; `host.py:157-158`): `host.run`
    on the HM-01 recorder platform → the engine's `quote_renderer` is not None, and a render
    through it asks that platform's `find_font_file`."""
    seen = {}

    def loop(engine):
        seen["renderer"] = engine.quote_renderer
        if engine.quote_renderer is None:
            return
        asked = []
        real = engine.platform.find_font_file
        engine.platform.find_font_file = lambda *a: asked.append(a) or real(*a)
        src = _source(tmp_path, (10, 20, 30))
        engine.quote_renderer("QW-09", None, str(src), str(tmp_path / "qw09.png"), _options())
        seen["asked"] = asked

    run, rec = host_rig
    assert run(loop=loop) == 0, rec
    assert seen["renderer"] is not None, seen
    assert seen.get("asked"), seen
