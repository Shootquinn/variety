"""H-10, H-11: pytest.ini / conftest settings; strict xfail on unittest items."""

import configparser
import os
import shutil

import pytest

from tests.harness._support import CLONE, PLUGIN, harness, pytester_env

# Markers that are not upstream classes. The class markers come from
# class_map.CLASSES ("offline" applies no marker), so dropping a class (2.4:
# gi_real) is one edit there (SE F-1).
FIXED_MARKERS = {"live_windows", "live_irreversible", "qt", "characterization"}


def _expected_markers():
    classes = set(harness("class_map").CLASSES) - {"offline"}
    return classes | FIXED_MARKERS


def _marker_name(line):
    return line.split(":", 1)[0].split("(", 1)[0].strip()


def _registered_markers(pytestconfig):
    return {_marker_name(line) for line in pytestconfig.getini("markers")}


def _ini_markers():
    """The `markers` key of pytest.ini, read without pytest (S5 FIX-6a)."""
    ini = CLONE / "pytest.ini"
    assert ini.is_file(), "pytest.ini missing"
    cp = configparser.ConfigParser()
    cp.read(ini, encoding="utf-8")
    raw = cp.get("pytest", "markers")
    return {_marker_name(ln) for ln in raw.splitlines() if ln.strip()}


def _unknown_marker_is_error(pytestconfig, pytester):
    ini = CLONE / "pytest.ini"
    assert ini.is_file(), "pytest.ini missing"
    shutil.copy(ini, pytester.path / "pytest.ini")
    pytester.makepyfile(test_inner="""
import pytest


@pytest.mark.no_such_marker_xyz
def test_x():
    pass
""")
    r = pytester.runpytest_subprocess(".")
    text = r.stdout.str() + r.stderr.str()
    assert r.ret != 0, text
    assert "no_such_marker_xyz" in text and "not found in `markers`" in text, text


def _marker_set(pytestconfig, pytester):
    # Plugins (pytester, pytest-timeout) register their own markers, so the
    # registered set is only required to contain ours.
    ours = _ini_markers()
    expected = _expected_markers()
    assert ours == expected, ours ^ expected
    assert ours <= _registered_markers(pytestconfig)


def _timeout_60(pytestconfig, pytester):
    assert str(pytestconfig.getini("timeout")) == "60"


def _qt_offscreen(pytestconfig, pytester):
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"


def _python_files(pytestconfig, pytester):
    assert "Test*.py" in pytestconfig.getini("python_files")


@pytest.mark.parametrize(
    "check",
    [_unknown_marker_is_error, _marker_set, _timeout_60, _qt_offscreen, _python_files],
    ids=["unknown_marker_error", "marker_set", "timeout_60", "qt_offscreen",
         "python_files_Test"],
)
def test_config(pytestconfig, pytester, monkeypatch, check):
    """H-10."""
    pytester_env(monkeypatch)
    check(pytestconfig, pytester)


_INNER_UNITTEST = """
import unittest

from tests._harness.violations import GiStubCalled


class TestFake(unittest.TestCase):
    def test_passes(self):
        pass

    def test_raises_stub(self):
        raise GiStubCalled("Gtk.Label")

    def test_other_failure(self):
        assert 1 == 2, "unrelated failure"
"""

_INNER_MAP = (
    "nodeid,class,evidence\n"
    "tests/TestFake.py::TestFake::test_passes,gi_real,H-11 fixture\n"
    "tests/TestFake.py::TestFake::test_raises_stub,gi_real,H-11 fixture\n"
    "tests/TestFake.py::TestFake::test_other_failure,gi_real,H-11 fixture\n"
)


@pytest.mark.parametrize(
    "case", ["xpass_strict_fails", "stub_raise_xfails", "other_failure_fails"])
def test_strict_xfail_unittest(pytester, monkeypatch, case):
    """H-11: map-applied strict xfail works on unittest.TestCase items.

    --rootdir pins node ids to `tests/TestFake.py::...` (S5 FIX-6b): without
    it the rootdir is the common ancestor `tests/` and the map lookup misses.
    """
    pytester_env(monkeypatch)
    tests_dir = pytester.mkdir("tests")
    (tests_dir / "TestFake.py").write_text(_INNER_UNITTEST, encoding="utf-8")
    (tests_dir / "upstream_classes.csv").write_text(_INNER_MAP, encoding="utf-8")
    r = pytester.runpytest_subprocess(
        "-p", PLUGIN, "-rA", "--rootdir", str(pytester.path), "tests/TestFake.py")
    out = r.stdout.str()
    if case == "xpass_strict_fails":
        assert "FAILED tests/TestFake.py::TestFake::test_passes" in out, out
        assert "XPASS(strict)" in out, out
    elif case == "stub_raise_xfails":
        assert "XFAIL tests/TestFake.py::TestFake::test_raises_stub" in out, out
    else:
        # raises=HarnessViolation: an unrelated failure is not hidden as xfail.
        assert "FAILED tests/TestFake.py::TestFake::test_other_failure" in out, out
        assert "XFAIL tests/TestFake.py::TestFake::test_other_failure" not in out, out
