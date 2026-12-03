"""H-05, H-06: violations escape upstream's broad excepts (TP-1.2 rules 1, 2)."""

import re

import pytest

from tests.harness._support import PLUGIN, harness, pytester_env


def test_escapes_except_exception(expect_violation):
    """H-05: GiStubCalled / NetworkBlocked are not Exceptions."""
    violations = harness("violations")
    assert issubclass(violations.HarnessViolation, BaseException)
    assert not issubclass(violations.GiStubCalled, Exception)
    assert not issubclass(violations.NetworkBlocked, Exception)

    from gi.repository import Gtk

    with expect_violation("gi"):
        with pytest.raises(violations.GiStubCalled):
            try:
                Gtk.Label()
            except Exception:  # upstream's pattern; must not catch the stub
                pass


_INNER_SWALLOW = """
import pytest

from tests._stubs import gi_stub
gi_stub.install()
from gi.repository import Gtk


def _swallow():
    try:
        Gtk.Label()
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
    """H-06: a violation upstream swallowed fails its test in setup, call or teardown."""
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
