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

r"""IP-01, FP-02, SK-02, CF-01, CF-02: the imaging pipeline reads `self.platform`
(`imaging.py:53`, `:57-60`, `:71`, `:91-111`, `:313` at `7826928`).

IP-01: the engine is built on the session FakePlatform A; `get_platform` is then patched to
return a second FakePlatform B on `variety.platform` and on the modules that bound the name at
import (`variety.Util`, `variety.Options`; patched by attribute), so a body that still asks
`Util.get_primary_display_size()` or `Util.get_xdg_pictures_folder()` reads B.
FP-02: `%FILEPATH%` / `%FILENAME%` replaced inside each token after `shlex.split`.
SK-02 (invariant): each of the four magick runs carries `subprocess_kwargs()`.
CF-01 (invariant): Options default clock fonts through `fontspec.parse` and a
`WindowsPlatform` whose `fonts.winreg` is the FF-01 fake. CF-02: the real registry, read only.
Subprocess runs go through the imaging module's `subprocess`, replaced by `_Runs` (no process).
"""

import importlib
import os

import pytest

from tests.core._engine_support import _make_engine
from tests.core.test_imaging import _fonts, _image, _patch_runs
from variety.platform import get_platform
from variety.platform.base import DisplayGeometry

CREATE_NO_WINDOW = 0x08000000


def _engine_a(tmp_path, monkeypatch, scheduler, ui, **fields):
    """Engine on FakePlatform A (2560x1440, `<tmp>\\A\\Pictures`, magick `<tmp>\\magick.exe`);
    `get_platform` then answers FakePlatform B (1920x1080, `<tmp>\\B\\Pictures`)."""
    from variety.platform.fake import FakePlatform
    import variety.Options as options_mod
    import variety.platform as platform_pkg
    import variety.Util as util_mod

    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui, **fields)
    a = get_platform()
    assert engine.platform is a
    a.set_geometry(DisplayGeometry(primary=(2560, 1440), virtual=(2560, 1440), scale=1.0))
    a.set_folder("pictures", str(tmp_path / "A" / "Pictures"))
    a.set_tool("magick", str(tmp_path / "magick.exe"))
    b = FakePlatform(str(tmp_path / "B"))
    b.set_geometry(DisplayGeometry(primary=(1920, 1080), virtual=(1920, 1080), scale=1.0))
    b.set_folder("pictures", str(tmp_path / "B" / "Pictures"))
    b.set_tool("magick", str(tmp_path / "magick.exe"))
    for mod in (platform_pkg, util_mod, options_mod):
        if hasattr(mod, "get_platform"):
            monkeypatch.setattr(mod, "get_platform", lambda: b)
    return engine


# ---------------------------------------------------------------- IP-01


@pytest.mark.parametrize("case", ["filter", "clock", "copyto"])
def test_ip01_imaging_reads_self_platform(case, tmp_path, monkeypatch, scheduler, ui):
    """IP-01 (`imaging.py:68`, `:86`, `:328`): [filter] filter argv holds
    `-scale 2560x1440^`; [clock] clock argv holds `-scale 2560x1440^`; [copyto]
    `get_actual_copyto_folder("Default")` → `<tmp>\\A\\Pictures`."""
    _patch_runs(monkeypatch)
    _fonts(monkeypatch, mapped=True)
    engine = _engine_a(tmp_path, monkeypatch, scheduler, ui)
    src = _image(tmp_path)
    target = os.path.join(engine.wallpaper_folder, "t.jpg")
    if case == "filter":
        engine.filters = ["-blur 0x2"]
        cmd = engine.build_imagemagick_filter_cmd(src, target)
        assert cmd is not None and "2560x1440^" in cmd, cmd
    elif case == "clock":
        engine.options.clock_enabled = True
        cmd = engine.build_imagemagick_clock_cmd(src, target)
        assert cmd is not None and "2560x1440^" in cmd, cmd
    else:
        got = engine.get_actual_copyto_folder("Default")
        assert os.path.normcase(got) == os.path.normcase(str(tmp_path / "A" / "Pictures")), got


# ---------------------------------------------------------------- FP-02

FP_FILE = r"C:\a b\x y.jpg"


@pytest.mark.parametrize("case", ["unquoted", "quoted_name"])
def test_fp02_placeholder_per_token(case, tmp_path, monkeypatch, scheduler, ui):
    """FP-02 (POSIX `shlex.split` after the replace would give `C:a`, `b\\x`…): [unquoted]
    `-set comment %FILEPATH%` → tokens `-set`, `comment`, `C:\\a b\\x y.jpg`;
    [quoted_name] `-set label '%FILENAME%'` → token `x y.jpg`."""
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui)
    get_platform().set_tool("magick", str(tmp_path / "magick.exe"))
    target = str(tmp_path / "t.jpg")
    if case == "unquoted":
        engine.filters = ["-set comment %FILEPATH%"]
        cmd = engine.build_imagemagick_filter_cmd(FP_FILE, target)
        assert cmd is not None, cmd
        i = cmd.index("comment")
        assert cmd[i - 1:i + 2] == ["-set", "comment", FP_FILE], cmd
    else:
        engine.filters = ["-set label '%FILENAME%'"]
        cmd = engine.build_imagemagick_filter_cmd(FP_FILE, target)
        assert cmd is not None, cmd
        i = cmd.index("label")
        assert cmd[i - 1:i + 2] == ["-set", "label", "x y.jpg"], cmd


# ---------------------------------------------------------------- SK-02


def test_sk02_every_magick_call_has_kwargs(tmp_path, monkeypatch, scheduler, ui):
    """SK-02 (invariant; `imaging.py:159`, `:185`, `:226`, `:272` at `7826928`): FakePlatform
    magick `<tmp>\\magick.exe`, `subprocess_kwargs` → `{"creationflags": 0x08000000}`; filter,
    auto-rotate, display mode (zoom) and clock each run once: 4 records, each with that
    `creationflags` and argv[0] the tool path."""
    runs = _patch_runs(monkeypatch)
    _fonts(monkeypatch, mapped=True)
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui)
    magick = str(tmp_path / "magick.exe")
    get_platform().set_tool("magick", magick)
    monkeypatch.setattr(get_platform(), "subprocess_kwargs",
                        lambda: {"creationflags": CREATE_NO_WINDOW})
    src = _image(tmp_path)
    RefreshLevel = importlib.import_module("variety.core.engine").RefreshLevel
    StaticDisplayMode = importlib.import_module(
        "variety.plugins.IDisplayModesPlugin").StaticDisplayMode

    engine.filters = ["-blur 0x2"]
    engine.apply_filters(src, RefreshLevel.ALL)
    engine.options.wallpaper_auto_rotate = True
    engine.apply_auto_rotate(src)
    engine.display_modes_cache = [StaticDisplayMode("sk02", "SK-02", "-", "zoom",
                                                    "-scale %Wx%H^")]
    engine.options.wallpaper_display_mode = "sk02"
    engine.apply_display_mode(src)
    engine.options.clock_enabled = True
    engine.apply_clock(src)

    assert len(runs.calls) == 4, runs.calls
    bad = [(argv, kw) for argv, kw in runs.calls
           if argv[0] != magick or kw.get("creationflags") != CREATE_NO_WINDOW]
    assert bad == [], bad


# ---------------------------------------------------------------- CF-01, CF-02


def test_cf01_clock_fonts_windows(tmp_path, monkeypatch, scheduler, ui):
    """CF-01 (invariant; control: a `find_font_file` body returning None → no clock argv):
    engine on a `WindowsPlatform` with `fonts.winreg` the FF-01
    fake (HKLM `Times New Roman (TrueType)` = `times.ttf` under `<tmp>\\win\\Fonts`),
    `display_geometry` → 1920x1080, `tool_path("magick")` → `<tmp>\\magick.exe`; Options
    defaults (`Serif 70`, `Serif 30`, `Options.py:707-708`) → clock argv holds `-font`
    followed by the `times.ttf` path twice, `-pointsize 70` and `-pointsize 30`; no empty
    `-font` token."""
    from tests.platform.windows.test_fonts import FakeWinreg
    from variety.platform.windows import WindowsPlatform, fonts

    win = tmp_path / "win"
    (win / "Fonts").mkdir(parents=True)
    times = win / "Fonts" / "times.ttf"
    times.write_bytes(b"\0")
    monkeypatch.setenv("WINDIR", str(win))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    monkeypatch.setattr(fonts, "winreg",
                        FakeWinreg(hklm=[("Times New Roman (TrueType)", "times.ttf")]))
    runs = _patch_runs(monkeypatch)
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui)
    wp = WindowsPlatform()
    magick = str(tmp_path / "magick.exe")
    monkeypatch.setattr(wp, "display_geometry", lambda: DisplayGeometry(
        primary=(1920, 1080), virtual=(1920, 1080), scale=1.0), raising=False)
    monkeypatch.setattr(wp, "tool_path", lambda name: magick if name == "magick" else None,
                        raising=False)
    engine.platform = wp
    assert (engine.options.clock_font, engine.options.clock_date_font) == ("Serif 70",
                                                                          "Serif 30")
    engine.options.clock_enabled = True
    src = _image(tmp_path)
    cmd = engine.build_imagemagick_clock_cmd(src, str(tmp_path / "t.jpg"))
    assert cmd is not None, runs.calls
    fonts_after = [cmd[i + 1] for i, a in enumerate(cmd[:-1]) if a == "-font"]
    assert fonts_after == [str(times), str(times)], cmd
    sizes = [cmd[i + 1] for i, a in enumerate(cmd[:-1]) if a == "-pointsize"]
    assert sizes == ["70", "30"], cmd
    assert "" not in fonts_after, cmd


def test_cf02_real_clock_fonts():
    """CF-02 (read only; invariant): on this host
    `WindowsPlatform().find_font_file` for `fontspec.parse("Serif 70")` and
    `fontspec.parse("Serif 30")` → existing files; paths printed."""
    from variety.core import fontspec
    from variety.platform.windows import WindowsPlatform

    p = WindowsPlatform()
    got = {}
    for s in ("Serif 70", "Serif 30"):
        spec = fontspec.parse(s)
        got[s] = p.find_font_file(spec.family, spec.weight, spec.style)
    print("CF-02 find_font_file %r" % (got,))
    for s, path in got.items():
        assert path is not None and os.path.isfile(path), (s, path)
