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

"""DM-01: ImageMagick discovery fails closed (`imaging.py:56-58`, `:172-174`,
`:197-200`, `:238-241`, `:284-287`).

FakePlatform from `get_platform()` with no `magick` tool (`fake.py:167-168` returns None), the
imaging module's `subprocess` replaced by a recorder (`tests/core/test_imaging.py::_Runs`).
With no ImageMagick, `get_magick_cmd()` is None and every caller runs nothing:
[filter] `build_imagemagick_filter_cmd` → None; [auto_rotate] `apply_auto_rotate(f)` with
`wallpaper_auto_rotate` True → `f`; [display_mode] `apply_display_mode` for a mode with an
`imagemagick_cmd` → `(f, "os")`; [clock] `apply_clock(f)` with the clock on and both fonts
mapped → `f`. Each case: the recorder holds no call and exactly one WARNING on the `variety`
logger names ImageMagick.
"""

import importlib
import logging
import os

import pytest

from tests.core._engine_support import _make_engine
from tests.core.test_imaging import _fonts, _image, _patch_runs
from variety.platform import get_platform


def _filter(engine, src):
    engine.filters = ["-blur 0x2"]
    target = os.path.join(engine.wallpaper_folder, "wallpaper-filter-dm01.jpg")
    return engine.build_imagemagick_filter_cmd(src, target), None


def _auto_rotate(engine, src):
    engine.options.wallpaper_auto_rotate = True
    return engine.apply_auto_rotate(src), src


def _display_mode(engine, src):
    StaticDisplayMode = importlib.import_module(
        "variety.plugins.IDisplayModesPlugin").StaticDisplayMode
    engine.display_modes_cache = [StaticDisplayMode("dm01", "DM-01", "-", "zoom",
                                                    "-resize %Wx%H^")]
    engine.options.wallpaper_display_mode = "dm01"
    return engine.apply_display_mode(src), (src, "os")


def _clock(engine, src):
    engine.options.clock_enabled = True
    return engine.apply_clock(src), src


CASES = {"filter": _filter, "auto_rotate": _auto_rotate, "display_mode": _display_mode,
         "clock": _clock}


@pytest.mark.parametrize("case", list(CASES))
def test_dm01_no_magick_runs_nothing(case, tmp_path, monkeypatch, scheduler, ui, caplog):
    """DM-01: a fallback to a bare `"convert"` argv shows as a recorded call."""
    runs = _patch_runs(monkeypatch)
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui)
    assert get_platform().tool_path("magick") is None
    _fonts(monkeypatch, mapped=True)
    src = _image(tmp_path)
    caplog.set_level(logging.DEBUG, logger="variety")
    caplog.clear()
    got, want = CASES[case](engine, src)
    assert runs.calls == [], runs.calls
    assert got == want, got
    named = [r.getMessage() for r in caplog.records
             if r.name == "variety" and r.levelno == logging.WARNING
             and "imagemagick" in r.getMessage().lower()]
    assert len(named) == 1, [r.getMessage() for r in caplog.records]

# ---------------------------------------------------------------- DM-02


def test_dm02_display_mode_exception_returns_os_tuple(tmp_path, monkeypatch, scheduler, ui,
                                                      caplog):
    """DM-02: a display-mode
    `fn` raising RuntimeError → `apply_display_mode` returns `(f, "os")` and logs one
    exception."""
    DisplayMode = importlib.import_module("variety.plugins.IDisplayModesPlugin").DisplayMode

    def boom(filename):
        raise RuntimeError("DM-02 mode failed")

    runs = _patch_runs(monkeypatch)
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui)
    engine.display_modes_cache = [DisplayMode(id="dm02", title="DM-02", description="-",
                                              fn=boom)]
    engine.options.wallpaper_display_mode = "dm02"
    src = _image(tmp_path)
    caplog.set_level(logging.DEBUG, logger="variety")
    caplog.clear()
    got = engine.apply_display_mode(src)
    assert got == (src, "os"), got
    assert runs.calls == [], runs.calls
    logged = [r for r in caplog.records if r.exc_info and r.exc_info[0] is RuntimeError]
    assert len(logged) == 1, [r.getMessage() for r in caplog.records]
