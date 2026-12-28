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

"""FO-01: `favorites_operations` split at the last colon.
`Options.py:166` splits each `folder:op` pair on every colon, so a drive letter splits."""

import pytest

from tests.core._engine_support import _options

FO01 = {
    "drive": ("C:\\x:copy", [["C:\\x", "copy"]]),
    "posix": ("/x/y:move", [["/x/y", "move"]]),
    "two": ("C:\\a:copy;D:\\b:move", [["C:\\a", "copy"], ["D:\\b", "move"]]),
}


@pytest.mark.parametrize("case", sorted(FO01))
def test_fo01_favorites_operations_parse(case, tmp_path, monkeypatch):
    """FO-01: [drive] `C:\\x:copy` → `[["C:\\x", "copy"]]`; [posix] `/x/y:move` →
    `[["/x/y", "move"]]`; [two] `C:\\a:copy;D:\\b:move` → two pairs."""
    text, want = FO01[case]
    opts = _options(tmp_path, monkeypatch, "favorites_operations = %s\n" % text)
    assert opts.favorites_operations == want
