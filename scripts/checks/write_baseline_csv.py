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

"""Write or verify the upstream test baseline table (class, test, result per node).

Write:  py scripts\\checks\\write_baseline_csv.py --junit <core.xml> --out <baseline.csv>
        Joins tests/upstream_classes.csv (canonical) with the CORE run's JUnit
        XML. Columns: test_id, outcome, class. An upstream id absent from the
        XML (deselected by -m, e.g. legacy_gtk) gets outcome `deselected`.
Verify: py scripts\\checks\\write_baseline_csv.py --verify <baseline.csv>
        Exit 0 when the CSV's (test_id, class) pairs equal the class map's
        (nodeid, class) pairs; otherwise prints each difference and exits 1.

Stdlib only.
"""

import argparse
import csv
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
MAP = CLONE / "tests" / "upstream_classes.csv"
COLUMNS = ["test_id", "outcome", "class"]


def read_map(path=MAP):
    with open(path, newline="", encoding="utf-8") as f:
        return [(r["nodeid"], r["class"]) for r in csv.DictReader(f)]


def junit_key(nodeid):
    """(classname, name) as pytest's JUnit XML writes them for this node id."""
    parts = nodeid.split("::")
    module = parts[0][:-3].replace("/", ".") if parts[0].endswith(".py") else parts[0]
    return ".".join([module] + parts[1:-1]), parts[-1]


def junit_outcomes(xml_path):
    out = {}
    for tc in ET.parse(xml_path).getroot().iter("testcase"):
        key = (tc.get("classname"), tc.get("name"))
        if tc.find("failure") is not None:
            outcome = "failed"
        elif tc.find("error") is not None:
            outcome = "error"
        elif tc.find("skipped") is not None:
            sk = tc.find("skipped")
            outcome = "xfailed" if sk.get("type") == "pytest.xfail" else "skipped"
        else:
            outcome = "passed"
        out[key] = outcome
    return out


def write(junit, out_path):
    outcomes = junit_outcomes(junit)
    rows = [(nid, outcomes.get(junit_key(nid), "deselected"), cls) for nid, cls in read_map()]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows(rows)
    return rows


def verify(csv_path):
    with open(csv_path, newline="", encoding="utf-8") as f:
        got = [(r["test_id"], r["class"]) for r in csv.DictReader(f)]
    want = read_map()
    errors = []
    for nid, cls in sorted(set(want) - set(got)):
        errors.append("map has %s,%s; CSV does not" % (nid, cls))
    for nid, cls in sorted(set(got) - set(want)):
        errors.append("CSV has %s,%s; map does not" % (nid, cls))
    if len(got) != len(set(got)):
        errors.append("CSV has duplicate rows")
    return errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--junit")
    ap.add_argument("--out")
    ap.add_argument("--verify")
    a = ap.parse_args(argv)
    if a.verify:
        errors = verify(a.verify)
        for e in errors:
            print("MISMATCH", e)
        print("verify %s: %s" % (a.verify, "FAIL" if errors else "OK"))
        return 1 if errors else 0
    if not (a.junit and a.out):
        ap.error("--junit and --out are required to write")
    rows = write(a.junit, a.out)
    print("wrote %d rows to %s" % (len(rows), a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
