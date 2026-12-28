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

"""Upstream class map: tests/upstream_classes.csv, `nodeid,class,evidence`."""

import csv
from collections import Counter

CLASSES = ("offline", "network", "posix_path", "legacy_gtk")
FIELDS = ("nodeid", "class", "evidence")


def load_map(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("%s: header %r != %r" % (path, reader.fieldnames, FIELDS))
        return list(reader)


def check_class_map(rows, collected_ids):
    """Errors that break "every upstream test carries exactly one class"."""
    errors = []
    counts = Counter(r["nodeid"] for r in rows)
    for nodeid, n in sorted(counts.items()):
        if n > 1:
            classes = sorted({r["class"] for r in rows if r["nodeid"] == nodeid})
            errors.append("%s: %d rows (classes %s)" % (nodeid, n, ", ".join(classes)))
    for r in rows:
        if r["class"] not in CLASSES:
            errors.append("%s: unknown class %r" % (r["nodeid"], r["class"]))
    mapped = set(counts)
    collected = set(collected_ids)
    for nodeid in sorted(collected - mapped):
        errors.append("%s: collected but not in the class map" % nodeid)
    for nodeid in sorted(mapped - collected):
        errors.append("%s: in the class map but not collected" % nodeid)
    return errors


def as_dict(rows):
    """nodeid -> class; raises ValueError on any duplicate or unknown class."""
    errs = [e for e in check_class_map(rows, [r["nodeid"] for r in rows])]
    if errs:
        raise ValueError("; ".join(errs))
    return {r["nodeid"]: r["class"] for r in rows}
