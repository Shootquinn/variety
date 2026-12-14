"""DM-01: D-14b-1 fail-closed (TP-6.1a, `[6.1a]`; DR-13; `imaging.py:41-43`, `:157-159`,
`:182-185`, `:223-226`, `:269-272`).

FakePlatform from `get_platform()` with no `magick` tool (`fake.py:152-153` returns None), the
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
    """DM-01 (RED-B: the `"convert"` argv is recorded, `imaging.py:43`)."""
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
