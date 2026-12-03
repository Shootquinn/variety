"""H-09: the --min-passed floor can fail (SWE F-6, Step 0)."""

import re

import pytest

from tests.harness._support import PLUGIN, pytester_env

# One skipped test: a floor that counts collected items (3) would pass the
# floor-3 case (S5 FIX-5).
_INNER = """
import pytest


def test_one():
    pass


def test_two():
    pass


@pytest.mark.skip(reason="H-09 fixture")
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
