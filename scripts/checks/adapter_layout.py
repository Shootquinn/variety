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

"""Adapter layout check: section markers, suffixed names and duplicate definitions.

Usage: py scripts\\checks\\adapter_layout.py [tests\\characterization\\_subject.py]

Rules over one module:
- marker: a line matching `^# === 1\\.` (the numbered section markers of the first adapter layout);
- suffix: a NAME token ending `_13`, `_14a` or `_14b` (by `tokenize`);
- dup_name: a module-level name bound twice by `def`, `class`, assignment
  (plain and annotated targets; tuple targets unpacked) or import (bound
  name = `asname`, else the first dotted component). `AugAssign` modifies
  a binding and is not counted;
- dup_body: two module-level functions whose bodies, leading docstring
  excluded, have equal `ast.dump`.
Prints one line per problem, then `<n> problems`. Exit 0 only with 0
problems. Stdlib only.
"""

import argparse
import ast
import io
import re
import sys
import tokenize
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
DEFAULT = CLONE / "tests" / "characterization" / "_subject.py"
MARKER_RE = re.compile(r"^# === 1\.")
SUFFIX_RE = re.compile(r"_(13|14a|14b)$")


def _targets(node):
    if isinstance(node, ast.Name):
        yield node.id
    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            yield from _targets(elt)
    elif isinstance(node, ast.Starred):
        yield from _targets(node.value)


def _bindings(tree):
    """[(name, line)] of module-level def/class/assignment/import bindings, in order."""
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.append((node.name, node.lineno))
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                out.extend((n, node.lineno) for n in _targets(t))
        elif isinstance(node, ast.AnnAssign):
            out.extend((n, node.lineno) for n in _targets(node.target))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    continue
                out.append((alias.asname or alias.name.split(".")[0], node.lineno))
    return out


def check(text):
    problems = []
    for i, line in enumerate(text.splitlines(), start=1):
        if MARKER_RE.match(line):
            problems.append("marker: %d %s" % (i, line.rstrip()))
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.NAME and SUFFIX_RE.search(tok.string):
            problems.append("suffix: %d %s" % (tok.start[0], tok.string))
    tree = ast.parse(text)
    first = {}
    for name, line in _bindings(tree):
        if name in first:
            problems.append("dup_name: %s (lines %d, %d)" % (name, first[name], line))
        else:
            first[name] = line
    bodies = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                body = body[1:]
            key = "".join(ast.dump(stmt) for stmt in body)
            if key in bodies:
                problems.append("dup_body: %s = %s" % (bodies[key], node.name))
            else:
                bodies[key] = node.name
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", nargs="?", default=str(DEFAULT))
    a = ap.parse_args(argv)
    problems = check(Path(a.path).read_text(encoding="utf-8"))
    for p in problems:
        print(p)
    print("%d problems" % len(problems))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
