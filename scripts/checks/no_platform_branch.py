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

r"""NL-03 checker (Core boundary): no platform branch in the core.

Usage: no_platform_branch.py [ROOT]

Parses every `.py` file under `ROOT/variety/core` (ROOT defaults to the clone) and reports each
reference to `os.name` or `sys.platform` (attribute access, or `from os import name` /
`from sys import platform`). `EXCLUSIONS` names the accepted sites by (repo path, enclosing
function) with a reason; each is printed as `excluded: <path>:<function>: <reason>`. Prints
`branch: <path>:<line>: <source line>` per hit and `scanned <n> file(s), <m> hit(s)`; exit 1 on
any hit, else 0. Stdlib only.
"""

import ast
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]

# (repo path, enclosing function) -> reason.
EXCLUSIONS = {
    ("variety/core/engine.py", "_maybe_copy_script"):
        "hook example suffix: on Windows the commented <script>.bat.example is copied, never the "
        "bash script; named Core-boundary exception",
}

TARGETS = {("os", "name"), ("sys", "platform")}


def _sites(tree):
    """(line, enclosing function name or "") for each platform reference."""
    out = []

    def visit(node, func):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func = node.name
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and (node.value.id, node.attr) in TARGETS:
            out.append((node.lineno, func))
        elif isinstance(node, ast.ImportFrom) and any(
                (node.module, a.name) in TARGETS for a in node.names):
            out.append((node.lineno, func))
        for child in ast.iter_child_nodes(node):
            visit(child, func)

    visit(tree, "")
    return out


def findings(root):
    root = Path(root).resolve()
    files = sorted((root / "variety" / "core").rglob("*.py"))
    hits, used = [], set()
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(root).as_posix()
        lines = text.splitlines()
        for line, func in _sites(ast.parse(text)):
            if (rel, func) in EXCLUSIONS:
                used.add((rel, func))
                continue
            hits.append((rel, line, lines[line - 1].strip()))
    return files, hits, used


def main(argv):
    root = argv[1] if len(argv) > 1 else CLONE
    files, hits, used = findings(root)
    for (rel, func), reason in sorted(EXCLUSIONS.items()):
        if (rel, func) in used:
            print("excluded: %s:%s: %s" % (rel, func, reason))
    for rel, line, text in hits:
        print("branch: %s:%d: %s" % (rel, line, text))
    print("scanned %d file(s), %d hit(s)" % (len(files), len(hits)))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
