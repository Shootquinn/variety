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

r"""Child bootstrap check: every host or member child goes through `tests/_harness/child.py`.

Usage: child_bootstrap.py [PATH ...]   (default: `tests` and `scripts/checks` under the clone root)

Stdlib only. AST over every `*.py` file under each PATH (a file PATH is checked alone). A
module is in scope when it calls `subprocess.run`, `Popen`, `check_output`, `call` or
`check_call` with `sys.executable` among the call's arguments and holds one of `NEEDLES` in a
string constant, or when such a call's argument list holds the adjacent string constants `"-m"`,
`"variety"`. A module in scope must also hold `child.py` in a string constant or import
the name `child` (from `tests._harness`); otherwise each such call is a violation, printed as
`<file>:<line>: subprocess.<name> with sys.executable runs a host or member without child.py`.
`EXEMPT` names the modules that run children without the wrapper, each with its reason.

Prints `checked: <n> (in scope: <m>)`: n modules with a `sys.executable` spawn call, m of them
holding a needle (exempt modules excluded from both). Exits 1 on any violation, else 0. Exit 2 on a PATH that does not exist or a file that does not parse.
"""

import ast
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]

NEEDLES = ("variety.host", "variety.headless", "variety.core.headless", "WindowsPlatform",
           "variety.platform.windows", "variety.qt")
DEFAULT_ROOTS = ("tests", "scripts/checks")
SPAWNERS = ("run", "Popen", "check_output", "call", "check_call")
EXEMPT = {
    "tests/core/test_import_guard.py": "import-measuring child (AG-01, AG-03): runs no host "
                                       "or member",
    "tests/platform/test_selector.py": "import-measuring child (PS-06): imports the selector "
                                       "only",
    "tests/checks/test_windows_bindings.py": "checker test: runs scripts/checks, not a host "
                                             "or member",
    "tests/checks/test_child_bootstrap_qt.py": "checker test (CH-02): runs scripts/checks, "
                                               "not a host or member",
    "tests/core/test_import_light.py": "import-measuring child (IL-01..IL-03): runs no host or "
                                       "member; IL-02 names the gui-scripts entry",
    "tests/core/test_quote_writer.py": "import-measuring child (QW-03) and checker run (QW-08): "
                                       "runs no host or member",
}


def _is_sys_executable(node):
    return (isinstance(node, ast.Attribute) and node.attr == "executable"
            and isinstance(node.value, ast.Name) and node.value.id == "sys")


def _m_variety(parts):
    """True when a list or tuple among the call's arguments holds "-m" then "variety"."""
    for part in parts:
        for n in ast.walk(part):
            if isinstance(n, (ast.List, ast.Tuple)):
                vals = [e.value if isinstance(e, ast.Constant) else None for e in n.elts]
                if any(a == "-m" and b == "variety" for a, b in zip(vals, vals[1:])):
                    return True
    return False


def _spawn_calls(tree):
    """(line, name, m_variety) of subprocess.<spawner>(...) calls with sys.executable in their
    args; m_variety marks a call whose argument list holds "-m", "variety"."""
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if not (isinstance(f, ast.Attribute) and f.attr in SPAWNERS
                and isinstance(f.value, ast.Name) and f.value.id == "subprocess"):
            continue
        parts = list(node.args) + [k.value for k in node.keywords]
        if any(_is_sys_executable(n) for part in parts for n in ast.walk(part)):
            lines.append((node.lineno, f.attr, _m_variety(parts)))
    return lines


def _strings(tree):
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _imports_child(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == "child" for a in node.names):
            return True
        if isinstance(node, ast.Import) and any(a.name.endswith("_harness.child")
                                                for a in node.names):
            return True
    return False


def _rel(path):
    try:
        return path.resolve().relative_to(CLONE).as_posix()
    except ValueError:
        return path.as_posix()


def check_file(path):
    """(spawns, in_scope, violations) for one file; violations are printable lines."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    calls = _spawn_calls(tree)
    if not calls:
        return False, False, []
    strings = _strings(tree)
    if not (any(needle in s for s in strings for needle in NEEDLES)
            or any(m for _line, _name, m in calls)):
        return True, False, []
    if any("child.py" in s for s in strings) or _imports_child(tree):
        return True, True, []
    return True, True, ["%s:%d: subprocess.%s with sys.executable runs a host or member without "
                  "child.py" % (path, line, name) for line, name, _m in calls]


def _files(paths):
    for p in paths:
        if p.is_file():
            yield p
        else:
            yield from sorted(p.rglob("*.py"))


def main(argv):
    paths = [Path(a) for a in argv] or [CLONE / r for r in DEFAULT_ROOTS]
    for p in paths:
        if not p.exists():
            print("no such path: %s" % p, file=sys.stderr)
            return 2
    checked, scoped, bad = 0, 0, []
    for f in _files(paths):
        if _rel(f) in EXEMPT:
            continue
        try:
            spawns, in_scope, violations = check_file(f)
        except (SyntaxError, UnicodeDecodeError) as e:
            print("cannot parse %s: %s" % (f, e), file=sys.stderr)
            return 2
        checked += spawns
        scoped += in_scope
        bad.extend(violations)
    for line in bad:
        print(line)
    print("checked: %d (in scope: %d)" % (checked, scoped))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
