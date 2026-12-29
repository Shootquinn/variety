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

"""Every upstream test has exactly one class.

check_class_map(rows, collected_ids) -> list of error strings; rows are dicts
with keys nodeid, class, evidence (tests/upstream_classes.csv).
"""

import copy
import csv

import pytest

from tests.harness._support import TESTS, collected_ids, harness, run_pytest, upstream_files

MAP = TESTS / "upstream_classes.csv"


def _real():
    assert MAP.is_file(), "tests/upstream_classes.csv missing"
    with open(MAP, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    p = run_pytest("--collect-only", "-q", *[str(x) for x in upstream_files()])
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    ids = [i for i in collected_ids(p.stdout) if not i.startswith("tests/harness/")]
    assert ids, p.stdout[-2000:]
    return rows, ids


def _zero(check, rows, ids):
    assert check(rows, ids) == []


def _two_classes(check, rows, ids):
    bad = copy.deepcopy(rows)
    first = bad[0]
    other = "network" if first["class"] != "network" else "offline"
    bad.append({"nodeid": first["nodeid"], "class": other, "evidence": "planted"})
    errs = check(bad, ids)
    assert any(first["nodeid"] in e for e in errs), errs


def _missing_from_map(check, rows, ids):
    bad = copy.deepcopy(rows)
    gone = bad.pop(0)
    errs = check(bad, ids)
    assert any(gone["nodeid"] in e for e in errs), errs


def _stale_in_map(check, rows, ids):
    bad = copy.deepcopy(rows)
    stale = "tests/TestNoSuch.py::TestNoSuch::test_gone"
    bad.append({"nodeid": stale, "class": "offline", "evidence": "planted"})
    errs = check(bad, ids)
    assert any(stale in e for e in errs), errs


def _unknown_class(check, rows, ids):
    bad = copy.deepcopy(rows)
    bad[0]["class"] = "sometimes"
    errs = check(bad, ids)
    assert any("sometimes" in e for e in errs), errs


@pytest.fixture(scope="module")
def real_map():
    return _real()


@pytest.mark.parametrize(
    "case",
    [_zero, _two_classes, _missing_from_map, _stale_in_map, _unknown_class],
    ids=["zero_real_map", "two_classes", "collected_missing_from_map",
         "map_id_not_collected", "unknown_class"],
)
def test_class_map(real_map, case):
    check = harness("class_map").check_class_map
    rows, ids = real_map
    case(check, rows, ids)
