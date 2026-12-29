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

"""Live temp profile helper: a throwaway Variety profile for live runs."""

import shutil
from pathlib import Path

from variety_lib import varietyconfig

LIVE_CONF = Path(__file__).resolve().parent / "fixtures" / "live_variety.conf"


def make_live_profile(tmp_path, images):
    """A profile directory under `tmp_path`: `variety.conf` = `live_variety.conf` plus a
    `[sources]` section (one enabled folder source at `images`; favorites and fetched
    disabled, so `Options.parse_autosources` adds no enabled source), `.firstrun`, and
    `.version` = `varietyconfig.get_version()`. Returns the directory."""
    profile = Path(tmp_path) / "profile"
    profile.mkdir()
    conf = profile / "variety.conf"
    shutil.copyfile(LIVE_CONF, conf)
    with open(conf, "a", encoding="utf-8") as f:
        f.write("\n[sources]\n")
        f.write("src1 = True|folder|%s\n" % Path(images))
        f.write("src2 = False|favorites|The Favorites folder\n")
        f.write("src3 = False|fetched|The Fetched folder\n")
    (profile / ".firstrun").write_text("", encoding="utf-8")
    (profile / ".version").write_text(varietyconfig.get_version(), encoding="utf-8")
    return profile
