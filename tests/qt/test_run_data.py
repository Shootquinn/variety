r"""F1-01: the Run value data launches Variety from source (TP-6.3a a2; W2-SE1 F-1; P-4;
`variety/platform/windows/autostart.py` `value_data`).

`value_data(profile, default)` for the default profile → `"<pythonw.exe>" -m variety`; split with
`shlex.split(posix=False)`, quotes stripped; `[<that interpreter>, child.py, "-m", "variety",
"--version"]` with cwd = the clone, `VARIETY_PLATFORM=fake`, `QT_QPA_PLATFORM=offscreen`, no
lift (armed) → exit 0 ≤ 30 s (`pythonw.exe` has no stdout: exit code only, S20r premise 3).
"""

import os
import shlex
import subprocess
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
TIMEOUT_S = 30


def test_f101_run_data_launches(tmp_path):
    """F1-01: exit 0 ≤ 30 s; stderr holds no `desktop backstop:` and no
    `No module named variety.__main__`."""
    from variety.platform.windows import autostart

    default = str(tmp_path / "config")
    data = autostart.value_data(default, default)
    parts = [p.strip('"') for p in shlex.split(data, posix=False)]
    assert parts[1:] == ["-m", "variety"], data
    env = dict(os.environ, VARIETY_PLATFORM="fake", QT_QPA_PLATFORM="offscreen")
    env.pop("VARIETY_TEST_LIFT", None)
    r = subprocess.run([parts[0], str(CHILD), "-m", "variety", "--version"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(CLONE), env=env, timeout=TIMEOUT_S)
    assert "desktop backstop:" not in r.stderr, r.stderr
    assert "No module named variety.__main__" not in r.stderr, r.stderr
    assert r.returncode == 0, (r.returncode, r.stderr)
