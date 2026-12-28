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

r"""CU-01: `Util.collapseuser` with a native Windows home.

Behavior under test: the pattern is `^` + the home split on `/` and `\`, each
part `re.escape`d, joined by `[\\/]`, then `([\\/])`; the match is replaced by `~` + the
matched separator. A path equal to the home, or one whose prefix only resembles it, comes
back unchanged (upstream requires the separator after the home).

The home is set the way `_subject.set_home` sets it: USERPROFILE (read by
`ntpath.expanduser`) and HOME, restored by monkeypatch.
"""

import pytest

from variety.Util import Util

HOME = r"C:\Users\u"
REGEX_HOME = r"C:\Users\a.b+c(1)"

# case id → (home, [(path, expected), ...])
CASES = {
    "native_home": (HOME, [(r"C:\Users\u\.config\variety", r"~\.config\variety")]),
    "mixed_sep": (HOME, [("C:/Users/u/x", "~/x")]),
    "regex_chars": (REGEX_HOME, [(r"C:\Users\aXb+c(1)\x", r"C:\Users\aXb+c(1)\x"),
                                 (r"C:\Users\a.b+c(1)\x", r"~\x")]),
    "prefix_only": (HOME, [(r"C:\Users\u2\x", r"C:\Users\u2\x")]),
    "home_itself": (HOME, [(HOME, HOME)]),
}


@pytest.mark.parametrize("case", list(CASES))
def test_cu01_collapseuser_native_home(case, monkeypatch):
    """CU-01: each case collapses as listed (an unescaped native home raises `re.error`)."""
    home, pairs = CASES[case]
    monkeypatch.setenv("USERPROFILE", home)
    monkeypatch.setenv("HOME", home)
    got = [(path, Util.collapseuser(path)) for path, _ in pairs]
    assert got == pairs
