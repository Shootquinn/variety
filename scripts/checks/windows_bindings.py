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

r"""BW-01 checker: Windows bindings by attribute access at call time.

Usage: windows_bindings.py [PATH ...]

Scans the given files, or with no PATH every `*.py` under `variety/platform/windows/`, and
reports:
- `from winreg import ...` and `from subprocess import ...` (the desktop guard and the
  mocks patch the module attribute; an early-bound name escapes both);
- `ctypes.WinDLL`, `ctypes.windll`, `ctypes.OleDLL`, `ctypes.CDLL`, and the same names
  imported `from ctypes`, in any file not named `_win32.py` (the one accessor module).
Prints `binding: <path>:<line>: <finding>` per finding; exit 1 on any, else 0. Stdlib only.
"""

import ast
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
SCOPE = CLONE / "variety" / "platform" / "windows"
ACCESSOR = "_win32.py"
EARLY_BOUND = ("winreg", "subprocess")
LOADERS = frozenset({"WinDLL", "windll", "OleDLL", "CDLL"})


def _display(path):
    p = Path(path).resolve()
    try:
        return p.relative_to(CLONE).as_posix()
    except ValueError:
        return str(p)


def file_findings(path):
    path = Path(path)
    tree = ast.parse(path.read_bytes(), filename=str(path))
    accessor = path.name == ACCESSOR
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            if node.module in EARLY_BOUND:
                out.append((node.lineno, "from %s import %s"
                            % (node.module, ", ".join(a.name for a in node.names))))
            elif node.module == "ctypes" and not accessor:
                hit = [a.name for a in node.names if a.name in LOADERS]
                if hit:
                    out.append((node.lineno, "from ctypes import %s outside %s"
                                % (", ".join(hit), ACCESSOR)))
        elif (isinstance(node, ast.Attribute) and not accessor and node.attr in LOADERS
              and isinstance(node.value, ast.Name) and node.value.id == "ctypes"):
            out.append((node.lineno, "ctypes.%s outside %s" % (node.attr, ACCESSOR)))
    return sorted(out)


def main(argv):
    paths = [Path(a) for a in argv] if argv else sorted(SCOPE.rglob("*.py"))
    count = 0
    for path in paths:
        for line, finding in file_findings(path):
            print("binding: %s:%d: %s" % (_display(path), line, finding))
            count += 1
    print("scanned %d file(s), %d finding(s)" % (len(paths), count))
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
