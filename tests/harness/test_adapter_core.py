"""A-01: the strict characterization subject; A-02: patch layering (TP-1.4; adapter core).

Lives under tests/harness/, outside CHAR's frozen tree (SE F-2): it tests the
adapter, which changes at each rebind.
"""

import re

import pytest

from tests.harness._support import PLUGIN, pytester_env

_INNER_SUBJECT = """
from tests._stubs import gi_stub
gi_stub.install()

import pytest

from tests.characterization import _subject


@pytest.fixture(autouse=True)
def _bound(tmp_path):
    _subject.begin_test(tmp_path)
    yield
    _subject.undo_patches()


class _NoPlugins:
    def get_plugins(self, *args, **kwargs):
        return []


def test_unset_field_in_except():
    s = _subject.make_engine_subject()
    del s.config_folder
    s.load_banned()  # VarietyWindow.py:648-656 reads config_folder inside `except Exception`
    assert s.banned == set()  # the fallback a permissive subject would freeze


def test_allowlisted_miss():
    s = _subject.make_engine_subject(jumble=_NoPlugins())
    assert s.get_display_modes() == []  # hasattr(self, "display_modes_cache") at :1427
"""


def _line(out, outcome, name):
    return re.search(r"^%s test_inner\.py::%s\b.*$" % (outcome, name), out, re.M)


@pytest.mark.parametrize("case", ["unset_field_fails", "allowlisted_miss_passes"])
def test_strict_subject(pytester, monkeypatch, case):
    """A-01: an unset field read inside upstream's `except Exception` fails the test;
    the allowlisted `display_modes_cache` miss does not."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_SUBJECT)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", "-vv")
    out = r.stdout.str()
    if case == "unset_field_fails":
        line = _line(out, "FAILED", "test_unset_field_in_except")
        assert line and "SubjectFieldMissing" in line.group(0), out
        assert "_Subject.config_folder read before it was set" in line.group(0), out
    else:
        assert _line(out, "PASSED", "test_allowlisted_miss"), out


_INNER_LAYERING = r'''
from tests._stubs import gi_stub
gi_stub.install()

import sys
import time

import pytest

from tests.characterization import _subject
from variety.platform import get_platform

HOOK = r"C:\hooks\set_wallpaper"
MAGICK = r"C:\im\magick.exe"


@pytest.fixture(autouse=True)
def _bound(tmp_path):
    _subject.begin_test(tmp_path)
    yield
    _subject.undo_patches()


def _vw():
    return sys.modules[_subject.VarietyWindow.__module__]


def _timed():
    # patch_time targets: VarietyWindow and variety.core.engine from [3.1a1];
    # variety.core.imaging from [3.2a].
    return [_vw(), sys.modules["variety.core.engine"], sys.modules["variety.core.imaging"]]


def _earlier(vw):
    # Overrides another helper (or a later author) put on the same module objects first.
    # [3.2b1] (C-27): the `os` override left with patch_executable, which now sets a
    # FakePlatform `resolve_hook` stand-in and replaces no module object.
    for m in _timed():
        _subject._patch(m, "time", _subject._Proxy(m.time, monotonic=lambda: 7.0))


def test_earlier_overrides_kept():
    vw = _vw()
    _earlier(vw)
    _subject.patch_executable([HOOK])
    _subject.patch_magick(MAGICK)
    _subject.patch_time(1.8e9)
    # [3.2b1]: patch_executable sets the FakePlatform resolve_hook stand-in.
    assert get_platform().resolve_hook("set_wallpaper", script=HOOK) == HOOK
    assert get_platform().resolve_hook("set_wallpaper", script=r"C:\hooks\other") is None
    # [3.2a]: patch_magick sets FakePlatform tool_path; it replaces no module object.
    assert get_platform().tool_path("magick") == MAGICK
    for m in _timed():
        assert m.time.monotonic() == 7.0
        assert m.time.time() == 1.8e9
        assert m.time.localtime() == time.localtime(1.8e9)


def test_stacked_twice_keeps_earlier():
    vw = _vw()
    _earlier(vw)
    _subject.patch_time(1.0e9)
    _subject.patch_executable([r"C:\hooks\a"])
    _subject.patch_time(1.8e9)
    _subject.patch_executable([HOOK])
    for m in _timed():
        assert m.time.monotonic() == 7.0
        assert m.time.time() == 1.8e9
        assert m.time.localtime() == time.localtime(1.8e9)
    assert get_platform().resolve_hook("set_wallpaper", script=HOOK) == HOOK
    assert get_platform().resolve_hook("set_wallpaper", script=r"C:\hooks\a") is None
'''


@pytest.mark.parametrize("case", ["earlier_overrides_kept", "stacked_twice_keeps_earlier"])
def test_patch_layering(pytester, monkeypatch, case):
    """A-02 (S9b F-4; orchestrator ruling at the [1.4] chore): a helper that replaces a
    module object in the VarietyWindow module wraps the one already there, so an
    override made earlier in the same test stays in force."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_LAYERING)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", "-vv")
    out = r.stdout.str()
    assert _line(out, "PASSED", "test_" + case), out
