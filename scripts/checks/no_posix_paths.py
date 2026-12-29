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

r"""NP-01 checker: no POSIX paths in the Core-boundary list or the shipped
`variety.conf`.

Usage: no_posix_paths.py [PATH ...]

Scans the given files, or with no PATH the Core-boundary list (`boundary_files()` from the
sibling core_boundary.py) plus `variety/data/config/variety.conf`. In `.py` files it reads
string constants (module, class and function docstrings excluded); in other files every line.
A hit is a value holding `/usr/`, `/etc/`, `/home/`, `/tmp/`, `/var/`, `/opt/` or `/bin/` at
its start or after a space, `|`, `=`, `:` or quote, or holding `~/.config`. `EXCLUSIONS` names
the accepted hits by (repo path, constant or line text) with a reason. Prints
`posix: <path>:<line>: <text>` per hit and `scanned <n> file(s), <m> hit(s)`; exit 1 on any
hit, else 0. Stdlib only.
"""

import ast
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_boundary import CLONE, boundary_files  # sibling module

CONF = CLONE / "variety" / "data" / "config" / "variety.conf"

POSIX = re.compile(r"(?:^|[\s|=:\"'])/(?:usr|etc|home|tmp|var|opt|bin)/|~/\.config")

# (repo path, exact constant value or line text) -> reason. Each entry is a site the [zero]
# run lists that is not a POSIX path the core uses on Windows.
EXCLUSIONS = {
    # variety/profile.py:5
    ('variety/profile.py',
     '~/.config/variety/'):
        'DEFAULT_PROFILE_PATH: upstream default; Windows roots come from known_folders()',
    # variety/profile.py:6
    ('variety/profile.py',
     '~/.config/variety-profiles'):
        'DEFAULT_PROFILES_ROOT: upstream default; Windows roots come from known_folders()',
    # variety/profile.py:81
    ('variety/profile.py',
     '~/.config/autostart'):
        'Linux .desktop autostart path; Windows autostart is the Run key',
    # variety/Util.py:719
    ('variety/Util.py',
     '/home/'):
        'is_home_encrypted ecryptfs probe (Linux); caller: variety/qt/preferences/customize.py',
    # variety/Util.py:719
    ('variety/Util.py',
     '/home/.ecryptfs/'):
        'is_home_encrypted ecryptfs probe (Linux); caller: variety/qt/preferences/customize.py',
    # variety/data/config/variety.conf:213
    ('variety/data/config/variety.conf',
     '# quotes_unix_cmd = /bin/python3 ~/scripts/life_calendar.py'):
        'commented quotes_unix_cmd example for the Unix command quote source (POSIX feature)',
}


def _display(path):
    p = Path(path).resolve()
    try:
        return p.relative_to(CLONE).as_posix()
    except ValueError:
        return str(p)


def _docstring_ids(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _py_hits(text):
    tree = ast.parse(text)
    docs = _docstring_ids(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docs and POSIX.search(node.value):
            yield node.lineno, node.value


def _line_hits(text):
    for n, line in enumerate(text.splitlines(), 1):
        if POSIX.search(line):
            yield n, line


def findings(paths):
    out = []
    for path in paths:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        rel = _display(path)
        hits = _py_hits(text) if str(path).endswith(".py") else _line_hits(text)
        for line, value in hits:
            if (rel, value) not in EXCLUSIONS:
                out.append((rel, line, value))
    return out


def main(argv):
    paths = [Path(a) for a in argv] if argv else list(boundary_files()) + [CONF]
    found = findings(paths)
    for path, line, value in found:
        print("posix: %s:%d: %s" % (path, line, value.strip()[:120]))
    print("scanned %d file(s), %d hit(s)" % (len(paths), len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
