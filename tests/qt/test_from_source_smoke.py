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

r"""SM-01: from-source smoke (the app starts from the source tree; the known-bad is a run
where `variety` does not import).

`scripts/checks/from_source_smoke.py`: step 1 `child.py -m variety --version`
→ exit 0 with the version on stdout; step 2 `child.py -c <driver>` with `VARIETY_PLATFORM=fake`,
`QT_QPA_PLATFORM=offscreen` runs `variety.qt.app.main(["--profile", <tmp>])` and quits after
2 s → exit 0 ≤ 60 s, `variety.log` in the temp profile. Exit 0 when both pass, else 1 naming
the step. Under `--no-path-fix` step 1 runs a bare `sys.executable -m variety
--version` with no `child.py`, no `cwd` and no `PYTHONPATH` change, so `variety` imports only
from the caller's working directory (the [not_importable] known-bad). Both cases carry
`timeout(150)`: `pytest.ini` `timeout = 60` is under `TIMEOUT_S`.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
SMOKE = CLONE / "scripts" / "checks" / "from_source_smoke.py"
TIMEOUT_S = 120


def _env(**over):
    env = dict(os.environ, VARIETY_PLATFORM="fake", QT_QPA_PLATFORM="offscreen")
    env.pop("VARIETY_TEST_LIFT", None)
    env.update(over)
    return env


@pytest.mark.timeout(150)
def test_sm01_smoke():
    """SM-01 [smoke]: `child.py scripts\\checks\\from_source_smoke.py` → exit 0, both steps
    named on stdout."""
    assert SMOKE.is_file(), "missing: %s" % SMOKE
    r = subprocess.run([sys.executable, str(CHILD), str(SMOKE)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(CLONE), env=_env(),
                       timeout=TIMEOUT_S)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert "step 1" in r.stdout and "step 2" in r.stdout, out
    assert "desktop backstop:" not in r.stderr, out


@pytest.mark.timeout(150)
def test_sm01_not_importable(tmp_path):
    """SM-01 [not_importable] (known-bad): the script from a `tmp_path` working directory, with
    `PYTHONPATH` cleared and `--no-path-fix` → exit 1 naming step 1; the output holds
    `No module named`."""
    assert SMOKE.is_file(), "missing: %s" % SMOKE
    env = _env()
    env.pop("PYTHONPATH", None)
    r = subprocess.run([sys.executable, str(CHILD), str(SMOKE), "--no-path-fix"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(tmp_path), env=env, timeout=TIMEOUT_S)
    out = r.stdout + r.stderr
    assert r.returncode == 1, out
    assert "step 1" in out, out
    assert "No module named" in out, out
