r"""SM-01: from-source smoke (TP-6.3a a2; DR-1; FC-20; gameplan 6.3 known-bad).

`scripts/checks/from_source_smoke.py` (6.3a production): step 1 `child.py -m variety --version`
→ exit 0 with the version on stdout; step 2 `child.py -c <driver>` with `VARIETY_PLATFORM=fake`,
`QT_QPA_PLATFORM=offscreen` runs `variety.qt.app.main(["--profile", <tmp>])` and quits after
2 s → exit 0 ≤ 60 s, `variety.log` in the temp profile. Exit 0 when both pass, else 1 naming
the step. Under `--no-path-fix` (S10 ruling 1) step 1 runs a bare `sys.executable -m variety
--version` with no `child.py`, no `cwd` and no `PYTHONPATH` change, so `variety` imports only
from the caller's working directory (the [not_importable] known-bad). Both cases carry
`timeout(150)`: `pytest.ini` `timeout = 60` is under `TIMEOUT_S` (S10 FIX-3).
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
    `No module named` (S10 ruling 1)."""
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
