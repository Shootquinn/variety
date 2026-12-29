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

"""Allocation CSV check: every upstream VarietyWindow method has one valid allocation row.

Usage: py scripts\\checks\\allocation_complete.py tests\\core\\method_allocation.csv
       [--source <VarietyWindow.py>]

The method list is the AST of `VarietyWindow` in
`git show 07dab4c:variety/VarietyWindow.py` (136 methods), or of --source.
Checks every row of the CSV (columns kind, method, survey_class, destination,
subtask, note):
- missing: a method with no `method` row;
- stale: a `method` row whose method is not in the list;
- invalid kind / destination / subtask (grammar below);
- facade rows: an exclusion (destination not `EngineFacade.<m>`) needs a note.
Prints `<n> methods at 07dab4c`, one line per problem, `<n> missing`, and
`<n> problems`. Exit 0 only with 0 problems. Stdlib only.
"""

import argparse
import ast
import csv
import re
import subprocess
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
UPSTREAM = "07dab4c"
VW_PATH = "variety/VarietyWindow.py"
FIELDS = ["kind", "method", "survey_class", "destination", "subtask", "note"]
KINDS = ("method", "facade")
SURVEY_CLASSES = ("toolkit-free", "mixed", "ui-only", "attribute")

PLATFORM_BASE = CLONE / "variety" / "platform" / "base.py"


def platform_members(path=PLATFORM_BASE):
    """The abstract methods of class `Platform` in base.py, by AST."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Platform")

    def abstract(fn):
        return any((isinstance(d, ast.Attribute) and d.attr == "abstractmethod")
                   or (isinstance(d, ast.Name) and d.id == "abstractmethod")
                   for d in fn.decorator_list)

    return frozenset(n.name for n in cls.body
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and abstract(n))


PLATFORM_MEMBERS = platform_members()

# Valid sub-task ids `<s>.<k>`, with an optional a/b half and an optional 1/2 part.
SUBTASKS = {"%d.%d" % (s, k) for s, n in
            ((1, 4), (2, 4), (3, 3), (4, 3), (5, 4), (6, 4), (7, 3), (8, 4), (9, 3), (10, 6))
            for k in range(1, n + 1)}
SUBTASK_RE = re.compile(r"^(\d+\.\d+)([ab][12]?)?$")

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
DEST_RES = (
    re.compile(r"^core/(engine|imaging|commands)$"),
    re.compile(r"^Platform\.(%s)$" % _IDENT),
    re.compile(r"^UIPort\.%s$" % _IDENT),
    re.compile(r"^EngineFacade\.%s$" % _IDENT),
    re.compile(r"^qt/%s(/%s)*$" % (_IDENT, _IDENT)),
    re.compile(r"^deleted: \S.*$"),
)


def upstream_methods(source=None):
    if source is None:
        text = subprocess.run(
            ["git", "-C", str(CLONE), "show", "%s:%s" % (UPSTREAM, VW_PATH)],
            check=True, capture_output=True, text=True, encoding="utf-8").stdout
    else:
        text = Path(source).read_text(encoding="utf-8")
    tree = ast.parse(text)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VarietyWindow")
    return [n.name for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def valid_destination(dest):
    for rx in DEST_RES:
        m = rx.match(dest)
        if m:
            if dest.startswith("Platform."):
                return m.group(1) in PLATFORM_MEMBERS
            return True
    return False


def valid_subtask(sub):
    m = SUBTASK_RE.match(sub)
    return bool(m) and m.group(1) in SUBTASKS


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise SystemExit("header %r != %r" % (reader.fieldnames, FIELDS))
        return list(reader)


def check(rows, methods):
    """Return (missing, problems): problem lines in report order."""
    known = set(methods)
    problems = []
    have = set()
    for i, r in enumerate(rows, start=2):  # line 1 is the header
        name, kind = r["method"], r["kind"]
        where = "%s (line %d)" % (name, i)
        if kind not in KINDS:
            problems.append("invalid kind: %s %r" % (where, kind))
            continue
        if kind == "method":
            have.add(name)
            if name not in known:
                problems.append("stale: %s" % name)
            if r["survey_class"] not in SURVEY_CLASSES:
                problems.append("invalid survey_class: %s %r" % (where, r["survey_class"]))
        if not valid_destination(r["destination"]):
            problems.append("invalid destination: %s %r" % (where, r["destination"]))
        if not valid_subtask(r["subtask"]):
            problems.append("invalid subtask: %s %r" % (where, r["subtask"]))
        if kind == "facade" and not r["destination"].startswith("EngineFacade.") \
                and not r["note"].strip():
            problems.append("exclusion without reason: %s" % where)
    missing = [m for m in methods if m not in have]
    return missing, ["missing: %s" % m for m in missing] + problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv")
    ap.add_argument("--source", help="VarietyWindow.py to read instead of git show %s" % UPSTREAM)
    a = ap.parse_args(argv)
    methods = upstream_methods(a.source)
    missing, problems = check(read_rows(a.csv), methods)
    print("%d methods at %s" % (len(methods), UPSTREAM if a.source is None else a.source))
    for line in problems:
        print(line)
    print("%d missing" % len(missing))
    print("%d problems" % len(problems))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
