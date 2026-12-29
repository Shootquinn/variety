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

r"""CWR-01: `Util.copy_with_replace` onto an existing file.

`engine.prepare_config_folder` (`variety/core/engine.py:298-306`) calls `copy_with_replace`
for `<profile>\variety_latest_default.conf` on every start. On Windows `os.rename` onto an
existing target raises `FileExistsError` (WinError 183), so the second start of any profile
ended in `headless: engine.start raised`. The write must
replace the existing file and leave no `.partial` behind.
"""

from variety.Util import Util


def test_cwr01_replaces_existing(tmp_path):
    """CWR-01: a second call onto the same target succeeds, the content is the second
    source's, and no `.partial` file remains."""
    src = tmp_path / "src.txt"
    dst = tmp_path / "dst.txt"
    src.write_text("first NAME\n", encoding="utf8")
    Util.copy_with_replace(str(src), str(dst), {"NAME": "a"})
    src.write_text("second NAME\n", encoding="utf8")
    Util.copy_with_replace(str(src), str(dst), {"NAME": "b"})
    assert dst.read_text(encoding="utf8") == "second b\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dst.txt", "src.txt"]
