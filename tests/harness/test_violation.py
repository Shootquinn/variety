"""H-05, H-06: violations escape upstream's broad excepts (TP-1.2 rules 1, 2)."""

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
from tests._stubs import gi_stub
gi_stub.install()
from gi.repository import Gtk


def test_swallowed():
    try:
        Gtk.Label()
    except:  # noqa: E722  (Util.py:849 pattern)
        pass


def test_clean():
    assert 1 + 1 == 2
"""


@pytest.mark.parametrize("case", ["swallowed_fails", "clean_passes"])
def test_swallowed_violation_fails(pytester, monkeypatch, case):
    """H-06: the call wrapper fails a test whose violation upstream swallowed."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_SWALLOW)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA")
    out = r.stdout.str()
    if case == "swallowed_fails":
        assert "test_inner.py::test_swallowed FAILED" in out or \
            "FAILED test_inner.py::test_swallowed" in out, out
        assert "HarnessViolation" in out, out
    else:
        assert "PASSED test_inner.py::test_clean" in out, out
