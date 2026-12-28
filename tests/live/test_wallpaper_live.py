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

r"""WL-01, WL-02: live set and read-back on this host (`live_windows`, --run-live).

Each case runs inside `desktop_state` (tests/live/conftest.py), which captures the desktop
before any change, snapshots it to disk, restores it in teardown and verifies with types.
`WindowsPlatform()` is built directly. The read-back path goes through
`_read_wallpaper` (SPI_GETDESKWALLPAPER); style and tile through `winreg.QueryValueEx`.
[spanned] checks the registry write of 22, not what Windows does with it.
"""

import json
import os
import winreg
from pathlib import Path

import pytest

pytestmark = pytest.mark.live_windows

CLONE = Path(__file__).resolve().parents[2]
WP_A = CLONE / "tests" / "fixtures" / "wp_a.jpg"
STYLE_JSON = CLONE / "tests" / "fixtures" / "win_style_values.json"
MODES = ("os", "zoom", "scaled", "stretched", "centered", "wallpaper", "spanned")


def _registry():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Control Panel\\Desktop") as key:
        return {name: list(winreg.QueryValueEx(key, name))
                for name in ("WallpaperStyle", "TileWallpaper")}


def _platform():
    from variety.platform.windows import WindowsPlatform
    return WindowsPlatform()


@pytest.mark.parametrize("mode", MODES)
def test_wl01_set_and_read_back(mode, desktop_state, tmp_path):
    """WL-01: set wp_a.jpg with `mode` (no hook) → SPI read-back equal under
    compare_readback; WallpaperStyle, TileWallpaper equal the JSON pair as REG_SZ ([os]: equal
    the captured values and types)."""
    from tests.live._desktop_state import compare_readback

    p = _platform()
    p.set_wallpaper(str(WP_A), mode, script=str(tmp_path / "none"))
    assert compare_readback(str(WP_A), p._read_wallpaper()) is None
    reg = _registry()
    if mode == "os":
        want = {n: desktop_state[n] for n in ("WallpaperStyle", "TileWallpaper")}
    else:
        entry = json.loads(STYLE_JSON.read_text(encoding="utf-8"))[mode]
        want = {"WallpaperStyle": [entry["style"], winreg.REG_SZ],
                "TileWallpaper": [entry["tile"], winreg.REG_SZ]}
    print("WL-01[%s] read-back %r registry %r" % (mode, p._read_wallpaper(), reg))
    assert reg == want, (reg, want)


def test_wl02_zero_set_captured_state(desktop_state, tmp_path):
    """WL-02 (zero): set the captured path with the mode whose JSON pair equals the captured
    pair (`scaled` for a host at 6/0), or `os` when none matches → read-back and
    registry equal the captured state."""
    from tests.live._desktop_state import compare_readback

    table = json.loads(STYLE_JSON.read_text(encoding="utf-8"))
    pair = (desktop_state["WallpaperStyle"], desktop_state["TileWallpaper"])
    mode = next((m for m, e in table.items()
                 if pair == ([e["style"], winreg.REG_SZ], [e["tile"], winreg.REG_SZ])), "os")
    path = desktop_state["wallpaper"]
    assert path and os.path.isfile(path), path
    p = _platform()
    p.set_wallpaper(path, mode, script=str(tmp_path / "none"))
    print("WL-02 mode %s path %s" % (mode, path))
    assert compare_readback(path, p._read_wallpaper()) is None
    assert _registry() == {n: desktop_state[n] for n in ("WallpaperStyle", "TileWallpaper")}
