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

r"""NL-01, NL-02: no Windows literals in the core or the Core-boundary list.

Checker `scripts/checks/no_windows_literals.py [PATH ...]`: scans the
given files, or with no PATH the Core-boundary list (`boundary_files()` from its sibling
`scripts/checks/core_boundary.py`), case-insensitively for `APPDATA`, `LOCALAPPDATA`,
`WINDIR`, `CREATE_NO_WINDOW`, `\\.\pipe` (also its escaped source spelling); prints one
line `literal: <path>:<line>: <literal>` per finding and exits 1 on any, else 0.
"""

import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "no_windows_literals.py"
CORE = CLONE / "variety" / "core"


def _run(*paths):
    assert CHECKER.is_file(), "checker missing: %s" % CHECKER
    return subprocess.run([sys.executable, str(CHECKER), *map(str, paths)],
                          capture_output=True, text=True, cwd=CLONE, timeout=120)


def _findings(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("literal: ")]


@pytest.mark.parametrize("scope", ["core", "boundary"])
def test_nl01_no_windows_literals(scope):
    """NL-01 (zero): [core] every file under variety/core → 0 findings, exit 0; [boundary]
    the Core-boundary list (checker default) → 0 findings, exit 0."""
    if scope == "core":
        r = _run(*sorted(CORE.rglob("*.py")))
    else:
        r = _run()
    assert _findings(r) == [] and r.returncode == 0, (r.stdout, r.stderr)


NL02_LINES = {
    "APPDATA": 'base = os.environ["APPDATA"]\n',
    "LOCALAPPDATA": 'base = os.environ.get("LocalAppData")\n',
    "WINDIR": 'w = os.environ["windir"]\n',
    "CREATE_NO_WINDOW": "flags = subprocess.CREATE_NO_WINDOW\n",
    "pipe": 'name = r"\\\\.\\pipe\\variety"\n',
    "pipe_escaped": 'name = "\\\\\\\\.\\\\pipe\\\\variety"\n',
}


@pytest.mark.parametrize("case", list(NL02_LINES))
def test_nl02_planted_literal_reported(case, tmp_path):
    """NL-02 (known-bad): one fixture line per literal, plus the escaped spelling of the
    pipe prefix → the checker reports it at line 2 and exits 1."""
    bad = tmp_path / ("bad_%s.py" % case)
    bad.write_text("import os, subprocess\n" + NL02_LINES[case], encoding="utf-8")
    r = _run(bad)
    assert r.returncode == 1, (r.stdout, r.stderr)
    f = _findings(r)
    assert len(f) == 1 and (":2:" in f[0]), f
