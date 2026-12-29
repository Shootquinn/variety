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

"""Violations escape upstream's broad excepts."""

import re

import pytest

from tests.harness._support import PLUGIN, harness, pytester_env


def test_escapes_except_exception(expect_violation):
    """NetworkBlocked is not an Exception."""
    violations = harness("violations")
    assert issubclass(violations.HarnessViolation, BaseException)
    assert not issubclass(violations.NetworkBlocked, Exception)

    with expect_violation("network"):
        with pytest.raises(violations.NetworkBlocked):
            try:
                violations.raise_violation("network", violations.NetworkBlocked, "example.com")
            except Exception:  # upstream's pattern; must not catch the violation
                pass


_INNER_SWALLOW = """
import pytest

from tests._harness.violations import NetworkBlocked, raise_violation


def _swallow():
    try:
        raise_violation("network", NetworkBlocked, "example.com")
    except:  # noqa: E722  (Util.py:849 pattern)
        pass


def test_swallowed():
    _swallow()


def test_clean():
    assert 1 + 1 == 2


@pytest.fixture
def swallow_in_setup():
    _swallow()
    yield


@pytest.fixture
def swallow_in_teardown():
    yield
    _swallow()


def test_setup_swallow(swallow_in_setup):
    pass


def test_teardown_swallow(swallow_in_teardown):
    pass
"""

CASES = ["swallowed_fails", "clean_passes", "setup_swallow_errors", "teardown_swallow_errors"]


def _line(out, outcome, name):
    return re.search(r"^%s test_inner\.py::%s\b.*$" % (outcome, name), out, re.M)


@pytest.mark.parametrize("case", CASES)
def test_swallowed_violation_fails(pytester, monkeypatch, case):
    """A violation upstream swallowed fails its test in setup, call or teardown."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_SWALLOW)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", "-vv")
    out = r.stdout.str()
    if case == "swallowed_fails":
        line = _line(out, "FAILED", "test_swallowed")
        assert line and "HarnessViolation" in line.group(0), out
    elif case == "clean_passes":
        assert _line(out, "PASSED", "test_clean"), out
    elif case == "setup_swallow_errors":
        line = _line(out, "ERROR", "test_setup_swallow")
        assert line and "HarnessViolation" in line.group(0), out
        assert "ERROR at setup of test_setup_swallow" in out, out
    else:  # teardown_swallow_errors
        line = _line(out, "ERROR", "test_teardown_swallow")
        assert line and "HarnessViolation" in line.group(0), out
        assert "ERROR at teardown of test_teardown_swallow" in out, out
