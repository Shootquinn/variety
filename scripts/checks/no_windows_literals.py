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

r"""NL-01/NL-02 checker: no Windows literals in the core or the
Core-boundary list.

Usage: no_windows_literals.py [PATH ...]

Scans the given files, or with no PATH the Core-boundary list (`boundary_files()` from the
sibling core_boundary.py), case-insensitively for APPDATA, LOCALAPPDATA, WINDIR,
CREATE_NO_WINDOW and the named-pipe prefix `\\.\pipe` in its raw and its escaped source
spelling. Prints `literal: <path>:<line>: <literal>` per finding (one per line, first match);
exit 1 on any finding, else 0. Stdlib only.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_boundary import CLONE, boundary_files  # sibling module

LITERALS = re.compile(
    r"LOCALAPPDATA|APPDATA|WINDIR|CREATE_NO_WINDOW"
    r"|\\\\\\\\\.\\\\pipe"  # escaped spelling in source: "\\\\.\\pipe"
    r"|\\\\\.\\pipe",  # raw spelling: r"\\.\pipe"
    re.IGNORECASE,
)


def _display(path):
    p = Path(path).resolve()
    try:
        return p.relative_to(CLONE).as_posix()
    except ValueError:
        return str(p)


def findings(paths):
    out = []
    for path in paths:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            m = LITERALS.search(line)
            if m:
                out.append((_display(path), n, m.group(0)))
    return out


def main(argv):
    paths = [Path(a) for a in argv] if argv else boundary_files()
    found = findings(paths)
    for path, line, lit in found:
        print("literal: %s:%d: %s" % (path, line, lit))
    print("scanned %d file(s), %d finding(s)" % (len(paths), len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
