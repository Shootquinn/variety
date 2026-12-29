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

"""pytest.ini / conftest settings; strict xfail on unittest items."""

import configparser
import os
import shutil

import pytest

from tests.harness._support import CLONE, PLUGIN, harness, pytester_env

# Markers that are not upstream classes. The class markers come from
# class_map.CLASSES ("offline" applies no marker), so dropping a class (such as
# gi_real) is one edit there.
FIXED_MARKERS = {"live_windows", "live_irreversible", "qt", "characterization"}


def _expected_markers():
    classes = set(harness("class_map").CLASSES) - {"offline"}
    return classes | FIXED_MARKERS


def _marker_name(line):
    return line.split(":", 1)[0].split("(", 1)[0].strip()


def _registered_markers(pytestconfig):
    return {_marker_name(line) for line in pytestconfig.getini("markers")}


def _ini_markers():
    """The `markers` key of pytest.ini, read without pytest."""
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
    """One pytest.ini or conftest setting per case."""
    pytester_env(monkeypatch)
    check(pytestconfig, pytester)


_INNER_UNITTEST = """
import unittest

from tests._harness.violations import NetworkBlocked


class TestFake(unittest.TestCase):
    def test_passes(self):
        pass

    def test_raises_violation(self):
        raise NetworkBlocked("example.com")
"""

_INNER_MAP = (
    "nodeid,class,evidence\n"
    "tests/TestFake.py::TestFake::test_passes,posix_path,fixture\n"
    "tests/TestFake.py::TestFake::test_raises_violation,posix_path,fixture\n"
)


@pytest.mark.parametrize(
    "case", ["xpass_strict_fails", "violation_raise_xfails"])
def test_strict_xfail_unittest(pytester, monkeypatch, case):
    """Map-applied strict xfail works on unittest.TestCase items (class `posix_path`).

    --rootdir pins node ids to `tests/TestFake.py::...`: without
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
    else:
        assert "XFAIL tests/TestFake.py::TestFake::test_raises_violation" in out, out
