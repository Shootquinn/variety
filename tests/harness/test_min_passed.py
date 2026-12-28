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

"""The --min-passed floor can fail."""

import re

import pytest

from tests.harness._support import PLUGIN, pytester_env

# One skipped test: a floor that counts collected items (3) would pass the
# floor-3 case.
_INNER = """
import pytest


def test_one():
    pass


def test_two():
    pass


@pytest.mark.skip(reason="fixture")
def test_skipped():
    pass
"""

_FLOOR_LINE = re.compile(r"^.*min-passed.*\b3\b.*$", re.MULTILINE)


@pytest.mark.parametrize("floor, ok", [(3, False), (2, True)], ids=["floor3_fails", "floor2_passes"])
def test_floor(pytester, monkeypatch, floor, ok):
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "--min-passed", str(floor))
    text = r.stdout.str() + r.stderr.str()
    if ok:
        assert r.ret == 0, text
    else:
        assert r.ret != 0, text
        lines = _FLOOR_LINE.findall(text)
        assert lines, text
        assert any(re.search(r"\b2\b", ln) for ln in lines), lines
