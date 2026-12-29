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

r"""LC-01: `live_variety.conf` and the live profile helper.

Interface: `tests/live/_profile.py::make_live_profile(tmp_path, images)`
copies `tests/live/fixtures/live_variety.conf` into a new profile directory under `tmp_path`,
appends `[sources]` with one folder source at `images`, writes `.firstrun` and `.version`
(= `varietyconfig.get_version()`), and returns the profile directory.

The case loads the profile through `Options` (profile path set to it, restored after) and
checks the option values (names as `variety/Options.py` reads them):
`wallpaper_display_mode` :177, `wallpaper_auto_rotate` :172, `filters` :541-546 (each
`[enabled, name, args]`), `clock_enabled` :313, `min_size_enabled` :225,
`change_lock_screen` :112, `quotes_enabled` :333, `change_on_start` :90, `change_interval`
:95, `sources` :521-538 (downloader sources appended disabled at :531-537). `Options` has no
`download_enabled` key (the `headless.conf` line is ignored); downloads are off when no
downloader source is enabled, which "exactly one enabled source, the folder" covers.
"""

import os
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]


def test_lc01_live_profile_options(tmp_path):
    """LC-01: the helper copies `live_variety.conf` and the profile reads its options."""
    from tests.live._profile import make_live_profile
    from variety import profile
    from variety.Options import Options
    from variety_lib import varietyconfig

    images = tmp_path / "images"
    images.mkdir()
    prof = Path(make_live_profile(tmp_path, images))
    assert prof.is_dir() and str(prof).startswith(str(tmp_path)), prof
    assert (prof / ".firstrun").is_file(), prof
    assert (prof / ".version").read_text(encoding="utf-8") == varietyconfig.get_version()

    saved = profile.get_profile_path(expanded=False)
    profile.set_profile_path(str(prof))
    try:
        opts = Options()
        opts.read()
    finally:
        profile.set_profile_path(saved)
    got = {
        "wallpaper_display_mode": opts.wallpaper_display_mode,
        "wallpaper_auto_rotate": opts.wallpaper_auto_rotate,
        "filters_enabled": [f[1] for f in opts.filters if f[0]],
        "clock_enabled": opts.clock_enabled,
        "min_size_enabled": opts.min_size_enabled,
        "change_lock_screen": opts.change_lock_screen,
        "quotes_enabled": opts.quotes_enabled,
        "change_on_start": opts.change_on_start,
        "change_interval": opts.change_interval,
    }
    assert got == {
        "wallpaper_display_mode": "os",
        "wallpaper_auto_rotate": True,  # default (Options.py:671)
        "filters_enabled": [],
        "clock_enabled": False,
        "min_size_enabled": False,
        "change_lock_screen": False,
        "quotes_enabled": False,
        "change_on_start": False,
        "change_interval": 86400,
    }, got
    enabled = [s for s in opts.sources if s[0]]
    assert len(enabled) == 1, opts.sources
    assert enabled[0][1] == Options.SourceType.FOLDER, enabled
    assert os.path.normcase(os.path.normpath(os.path.expanduser(enabled[0][2]))) == \
        os.path.normcase(os.path.normpath(str(images))), enabled
