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

"""BW-01: Windows-binding rule (Win32 bindings live in `_win32.py` modules).

Checker `scripts/checks/windows_bindings.py [PATH ...]`: scans the
given files, or with no PATH every `*.py` under `variety/platform/windows/`, and reports
`from winreg import …`, `from subprocess import …`, and any `ctypes.WinDLL`,
`ctypes.windll`, `ctypes.OleDLL`, `ctypes.CDLL` outside a file named `_win32.py`. One line
`binding: <path>:<line>: <finding>` per finding; exit 1 on any, else 0.
"""

import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "windows_bindings.py"

PLANTED = (
    "import ctypes\n"
    "from winreg import SetValueEx\n"
    "from subprocess import Popen\n"
    "user32 = ctypes.WinDLL(\"user32\")\n"
    "import winreg\n"
    "winreg.SetValueEx(None, \"v\", 0, 1, \"x\")\n"
)

# The allowed forms: attribute access on winreg, and a loader inside _win32.py.
ACCESSOR = (
    "import ctypes\n"
    "user32 = ctypes.WinDLL(\"user32\")\n"
)


def _run(*paths):
    assert CHECKER.is_file(), "checker missing: %s" % CHECKER
    return subprocess.run([sys.executable, str(CHECKER), *map(str, paths)],
                          capture_output=True, text=True, cwd=CLONE, timeout=120)


def _findings(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("binding: ")]


@pytest.mark.parametrize("case", ["zero", "planted"])
def test_bw01_windows_bindings(case, tmp_path):
    """BW-01: [zero] default scope over the checked-out tree → 0 findings, exit 0;
    [planted] a module with `from winreg import`, `from subprocess import` and
    `ctypes.WinDLL` outside `_win32.py` (lines 2-4), an allowed `winreg.SetValueEx(...)`
    attribute call, and a sibling `_win32.py` holding `ctypes.WinDLL`, both passed →
    exactly 3 findings, all in bad_bindings.py at lines 2, 3, 4, exit 1."""
    if case == "zero":
        r = _run()
        assert _findings(r) == [] and r.returncode == 0, (r.stdout, r.stderr)
        return
    bad = tmp_path / "bad_bindings.py"
    bad.write_text(PLANTED, encoding="utf-8")
    accessor = tmp_path / "_win32.py"
    accessor.write_text(ACCESSOR, encoding="utf-8")
    r = _run(bad, accessor)
    assert r.returncode == 1, (r.stdout, r.stderr)
    f = _findings(r)
    assert len(f) == 3, f
    assert ["bad_bindings.py:%d:" % n in ln for n, ln in zip((2, 3, 4), f)] == [True] * 3, f
