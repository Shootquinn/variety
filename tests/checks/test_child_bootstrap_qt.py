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

"""CH-02: child-bootstrap checker reach for the Qt shell
(`scripts/checks/child_bootstrap.py` `NEEDLES`, `DEFAULT_ROOTS`).

[qt_needle] a planted module spawning `-m variety.qt.app` without child.py → exit 1 naming file
and line; [m_variety] a planted `Popen` with the adjacent constants `-m`, `variety` → exit 1;
[default_roots] the checker with no PATH scans `tests` and `scripts/checks` (its count equals
the two roots' counts, `from_source_smoke.py` among them) and exits 0 at the commit.
This module is an `EXEMPT` row in the checker (checker test: runs scripts/checks).
"""

import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "child_bootstrap.py"
SMOKE = CLONE / "scripts" / "checks" / "from_source_smoke.py"

_PLANTED = {
    "qt_needle": ('import subprocess\nimport sys\n\n\ndef go():\n'
                  '    subprocess.run([sys.executable, "-m", "variety.qt.app"])\n', "run"),
    "m_variety": ('import subprocess\nimport sys\n\n\ndef go():\n'
                  '    subprocess.Popen([sys.executable, "-m", "variety", "--version"])\n',
                  "Popen"),
}


def _checker(*paths):
    return subprocess.run([sys.executable, str(CHECKER), *map(str, paths)], capture_output=True,
                          text=True, cwd=str(CLONE), timeout=120)


def _checked(r):
    line = [ln for ln in r.stdout.splitlines() if ln.startswith("checked: ")]
    assert line, r.stdout + r.stderr
    return int(line[-1].split()[1])


@pytest.mark.parametrize("case", ["qt_needle", "m_variety"])
def test_ch02_planted(case, tmp_path):
    """CH-02 [qt_needle], [m_variety] (known-bad): exit 1 naming `planted_<case>.py:6`."""
    src, name = _PLANTED[case]
    (tmp_path / ("planted_%s.py" % case)).write_text(src, encoding="utf-8")
    r = _checker(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert ("planted_%s.py:6: subprocess.%s" % (case, name)) in r.stdout, r.stdout


def test_ch02_default_roots():
    """CH-02 [default_roots] (zero): no PATH → exit 0; count = tests + scripts/checks; the
    smoke script is counted."""
    assert SMOKE.is_file(), "missing: %s" % SMOKE
    r = _checker()
    assert r.returncode == 0, r.stdout + r.stderr
    parts = _checked(_checker(CLONE / "tests")) + _checked(_checker(CLONE / "scripts" / "checks"))
    assert _checked(r) == parts, (r.stdout, parts)
    assert _checked(_checker(SMOKE)) == 1, "from_source_smoke.py has no sys.executable spawn"
