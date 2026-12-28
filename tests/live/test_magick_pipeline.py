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

r"""LM-01: live ImageMagick pipeline on the real WindowsPlatform. Live: `--run-live` only;
every case runs inside `preserved_desktop_state` (autouse `desktop_state`,
tests/live/conftest.py). The run changes the desktop wallpaper and restores it.

Each case runs one host child: `child.py -c <driver> <record> <image> --profile <tmp>` under
the lift token the plugin issues to this `live_windows` item, `VARIETY_PLATFORM` removed from the
child environment (WindowsPlatform, as LI-01, `test_ipc_live.py:43`). The profile is LC-01's
(`make_live_profile`) with `change_on_start = False` and the case's option lines. The driver
replaces `get_wallpaper` on the process platform with a function returning the case's
`images\wp_a.jpg` (the start refresh, `engine.py:523-524` → `:1118` `do_set_wp`, then
processes that fixture in place of the desktop's file), wraps `subprocess.run` on
`variety.core.imaging` (records argv, `creationflags`, rc) and the platform's
`_apply_wallpaper`, runs `variety.headless` by `runpy`, waits up to 60 s for the first
`_apply_wallpaper`, then posts `on_quit`. Each case asserts every recorded magick `argv[1]` lies
under its `tmp_path`. The record (JSON) holds the runs, the applied
paths, `display_geometry().primary`, `tool_path("magick")` and the Serif font file.

[kwargs] reads the records of the five other cases (run here when this case runs alone).
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.live_windows

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
WP_A = CLONE / "tests" / "fixtures" / "wp_a.jpg"
CHILD_S = 90
CREATE_NO_WINDOW = 0x08000000

_DRIVER = r'''
import json, runpy, subprocess, sys, threading, time
out, image = sys.argv[1], sys.argv[2]  # child.py -c: ["-c", out, image, host args...]
sys.argv = ["variety.headless"] + sys.argv[3:]
from variety.core import engine as engmod, fontspec, imaging
from variety.platform import get_platform

platform = get_platform()
platform.get_wallpaper = lambda *, script=None: image  # the fixture, not the desktop file
state = {"runs": [], "applied": [], "geometry": list(platform.display_geometry().primary),
         "magick": platform.tool_path("magick")}
spec = fontspec.parse("Serif 70")
state["serif"] = platform.find_font_file(spec.family, spec.weight, spec.style)


def dump():
    with open(out, "w", encoding="utf-8") as f:
        json.dump(state, f)


class _Sub:
    def run(self, cmd, *args, **kwargs):
        rec = {"argv": [str(x) for x in cmd], "creationflags": kwargs.get("creationflags")}
        state["runs"].append(rec)
        r = subprocess.run(cmd, *args, **kwargs)
        rec["rc"] = r.returncode
        if r.returncode == 0:
            # Size read when the output is written: a later pass (the clock thread's first
            # refresh) can replace the wallpaper and clean the file up before the quit.
            try:
                from PIL import Image
                with Image.open(rec["argv"][-1]) as im:
                    rec["size"] = list(im.size)
            except Exception as e:
                rec["size_error"] = repr(e)
        dump()
        return r

    def __getattr__(self, name):
        return getattr(subprocess, name)


imaging.subprocess = _Sub()
_apply = platform._apply_wallpaper


def _applied(path, mode):
    state["applied"].append([str(path), mode])
    dump()
    return _apply(path, mode)


platform._apply_wallpaper = _applied
_orig_start = engmod.VarietyEngine.start


def _start(self, argv):
    r = _orig_start(self, argv)

    def drive():
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and not state["applied"]:
            time.sleep(0.2)
        print("LM-01: applied %d" % len(state["applied"]), flush=True)
        self.scheduler.call_soon(self.on_quit)
    threading.Thread(target=drive, name="lm01-driver", daemon=True).start()
    return r


engmod.VarietyEngine.start = _start
dump()
code = 0
try:
    runpy.run_module("variety.headless", run_name="__main__", alter_sys=True)
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
finally:
    dump()
sys.exit(code)
'''

# Per-case option lines (`Options.py` names; ResizingDisplayModesPlugin ids `:76-106`).
CASES = {
    "filter": ({}, "[filters]\nfilter1 = True|Grayscale|-type Grayscale\n", "wallpaper-filter-"),
    "clock": ({"clock_enabled": "True"}, "", "wallpaper-clock-"),
    "zoom": ({"wallpaper_display_mode": "zoom"}, "", "wallpaper-zoomed-"),
    "fill_black": ({"wallpaper_display_mode": "fill-with-black"}, "", "wallpaper-zoomed-"),
    "fill_blur": ({"wallpaper_display_mode": "fill-with-blur"}, "", "wallpaper-zoomed-"),
}
_RESULTS = {}


def _profile(tmp_path, case):
    from tests.live._profile import make_live_profile

    images = tmp_path / "images"
    images.mkdir()
    shutil.copyfile(WP_A, images / "wp_a.jpg")
    prof = make_live_profile(tmp_path, images)
    conf = prof / "variety.conf"
    text = conf.read_text(encoding="utf-8")
    lines, tail, _prefix = CASES[case]
    for key, value in dict(lines, change_on_start="False").items():
        text, n = re.subn(r"(?m)^%s = .*$" % re.escape(key), "%s = %s" % (key, value), text)
        if n == 0:
            text = "%s = %s\n%s" % (key, value, text)
    conf.write_text(text + tail, encoding="utf-8")
    return prof


def _run(tmp_path, case):
    assert CHILD.is_file(), CHILD
    assert os.environ.get("VARIETY_TEST_LIFT"), "no lift token: run under --run-live"
    prof = _profile(tmp_path, case)
    record = tmp_path / ("lm01_%s.json" % case)
    env = dict(os.environ, VARIETY_IPC_KEY_DIR=str(tmp_path), PYTHONPATH=str(CLONE))
    env.pop("VARIETY_PLATFORM", None)
    image = tmp_path / "images" / "wp_a.jpg"
    r = subprocess.run([sys.executable, str(CHILD), "-c", _DRIVER, str(record), str(image),
                        "--profile", str(prof)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=str(tmp_path), env=env, timeout=CHILD_S)
    log = r.stdout + r.stderr
    assert "desktop backstop:" not in log and "net backstop:" not in log, log
    assert r.returncode == 0, (r.returncode, log)
    assert record.is_file(), log
    state = json.loads(record.read_text(encoding="utf-8"))
    assert state["applied"], ("_apply_wallpaper not reached", log)
    root = os.path.normcase(str(tmp_path)) + os.sep
    outside = [r["argv"] for r in state["runs"]
               if not os.path.normcase(r["argv"][1]).startswith(root)]
    assert outside == [], outside  # magick reads only the fixture and its own outputs
    _RESULTS[case] = state
    return state, log


def _output(state, prefix):
    """The one rc-0 run whose output basename starts with `prefix`; its size was read in the
    child right after the run."""
    outs = [r for r in state["runs"]
            if os.path.basename(r["argv"][-1]).startswith(prefix) and r.get("rc") == 0]
    assert len(outs) == 1, state["runs"]
    assert outs[0].get("size"), outs[0]
    return outs[0]


def _covers(size, w, h):
    sw, sh = size
    return sw >= w and sh >= h and (sw == w or sh == h)


@pytest.mark.parametrize("case", ["filter", "clock", "zoom", "fill_black", "fill_blur",
                                  "kwargs"])
def test_lm01_magick_pipeline(case, tmp_path, desktop_state):
    """LM-01 (live): [filter] `-type Grayscale` → `wallpaper-filter-*.jpg` covering (W, H)
    (both sides ≥, one equal); [clock] → `wallpaper-clock-*.jpg` covering (W, H), argv holding
    the Serif font file (FF-03); [zoom] → `wallpaper-zoomed-*.jpg` covering (W, H);
    [fill_black] → exactly (W, H); [fill_blur] → each side within 1 % of W, H; [kwargs] across
    the five runs: every argv[0] equals `tool_path("magick")`, none is `convert.exe`, every
    call carries `creationflags` 0x08000000. W, H = the child's `display_geometry().primary`."""
    if case == "kwargs":
        for c in CASES:
            if c not in _RESULTS:
                sub = tmp_path / c
                sub.mkdir()
                _run(sub, c)
        runs = [r for c in CASES for r in _RESULTS[c]["runs"]]
        magick = {_RESULTS[c]["magick"] for c in CASES}
        assert len(magick) == 1 and None not in magick, magick
        assert len(runs) >= 5, runs
        bad = [r for r in runs
               if r["argv"][0] != next(iter(magick))
               or os.path.basename(r["argv"][0]).lower() == "convert.exe"
               or r["creationflags"] != CREATE_NO_WINDOW]
        assert bad == [], bad
        return
    state, log = _run(tmp_path, case)
    w, h = state["geometry"]
    run = _output(state, CASES[case][2])
    out, size = run["argv"][-1], tuple(run["size"])
    print("LM-01 [%s] W,H=%s output %s size %s" % (case, (w, h), out, size))
    if case in ("filter", "clock", "zoom"):
        assert _covers(size, w, h), (size, (w, h))
    elif case == "fill_black":
        assert size == (w, h), (size, (w, h))
    else:
        assert abs(size[0] - w) <= 0.01 * w and abs(size[1] - h) <= 0.01 * h, (size, (w, h))
    if case == "clock":
        assert state["serif"] and state["serif"] in run["argv"], (state["serif"], run["argv"])
