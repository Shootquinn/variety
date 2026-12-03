"""A-01: the strict characterization subject (TP-1.4; adapter core).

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
