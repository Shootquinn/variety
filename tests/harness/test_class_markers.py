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

"""HX-01: a class marker in an upstream test's source must agree with the class map.

Known-bad, inner pytester run: an upstream-named `tests/TestFake.py` whose test
carries `@pytest.mark.network` in source, mapped to another class, fails
collection with a `UsageError` naming the node id.
"""

import pytest

from tests.harness._support import PLUGIN, pytester_env

_INNER = """
import unittest

import pytest


class TestFake(unittest.TestCase):
    @pytest.mark.network
    def test_marked(self):
        pass
"""

NODE = "tests/TestFake.py::TestFake::test_marked"


@pytest.mark.parametrize("mapped", ["posix_path", "offline"])
def test_hx01_source_marker_conflicts_with_map(pytester, monkeypatch, mapped):
    """HX-01: source `network`, map `posix_path` / `offline` → collection fails naming the node id."""
    pytester_env(monkeypatch)
    tests_dir = pytester.mkdir("tests")
    (tests_dir / "TestFake.py").write_text(_INNER, encoding="utf-8")
    (tests_dir / "upstream_classes.csv").write_text(
        "nodeid,class,evidence\n%s,%s,HX-01 fixture\n" % (NODE, mapped), encoding="utf-8")
    r = pytester.runpytest_subprocess(
        "-p", PLUGIN, "-rA", "--rootdir", str(pytester.path), "tests/TestFake.py")
    out = r.stdout.str() + r.stderr.str()
    assert r.ret == pytest.ExitCode.USAGE_ERROR, out
    assert NODE in out, out
