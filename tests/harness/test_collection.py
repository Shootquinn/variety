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

"""Collection hygiene (helpers not collected; no chdir leak between modules)."""

from tests.harness._support import PLUGIN, collected_ids, pytester_env, run_pytest, upstream_files

HELPER = "::test_download_one_for"


def test_helper_not_collected():
    """tests/TestDownloader.py:39 is a helper, not a test.

    Collection must succeed (otherwise the helper is absent for the wrong
    reason) and must include the real download tests that import the helper.
    """
    p = run_pytest("--collect-only", "-q", *[str(x) for x in upstream_files()])
    ids = collected_ids(p.stdout)
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    assert any(i.endswith("::test_download_one") for i in ids), p.stdout[-2000:]
    helpers = [i for i in ids if i.endswith(HELPER)]
    assert helpers == [], helpers


_MOD_A = """
import os
import unittest


class TestA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs("sub", exist_ok=True)
        os.chdir("sub")  # tests/TestUtil.py:27-32 pattern: never restored

    def test_a(self):
        assert os.path.basename(os.getcwd()) == "sub"
"""

_MOD_B = """
import os


def test_b(pytestconfig):
    assert os.getcwd() == str(pytestconfig.rootpath)
"""


def test_cwd_restored(pytester, monkeypatch):
    """A module's chdir does not leak into the next module."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_a=_MOD_A, test_b=_MOD_B)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA")
    r.assert_outcomes(passed=2)
