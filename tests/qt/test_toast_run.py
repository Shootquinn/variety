"""TN-02: the toast run, dry (TP-7.1f1; [Q-23]; plan rules 18, 19; TP-7.1b mechanism (i),
(iii); probe 7i). Offscreen `child.py` children only: no toast, no observer process.

Interface this suite fixes (DECLARED, red stage S9): `scripts/qt/toast_run.py`
- CLI `toast_run.py --out <json> [--dry-run] [--state-override N]`. `--dry-run` replaces
  `QSystemTrayIcon.showMessage` with a spy, starts no observer and grabs nothing.
  `--state-override N` stands for the `SHQueryUserNotificationState` read and is accepted
  with `--dry-run` only (exit 2 without it). Without `--dry-run` the script exits 2 when
  the Qt platform is `offscreen`.
- Before case A the notification state is read; a state other than 5
  (`QUNS_ACCEPTS_NOTIFICATIONS`), or `ToastEnabled` present and 0, stops with exit 4 and no
  `showMessage` call.
- Cases, each on a `Shell` from `tests/qt/_builder.py`, each title holding the run's token
  (8 hex digits) and the case letter: A `refresh_tray(TrayState(icon=None))`, then one
  `notify`; B one `notify`, then `refresh_tray(TrayState(icon="Light"))`; C two `notify`
  calls, then the refresh.
- The record at `--out`: `{"dry_run": bool, "token": str, "notification_state": int,
  "stopped": str | null, "observers_started": int, "verdict": "PASS" | "FAIL" | null,
  "cases": {"A" | "B" | "C": {"calls": [{"title": str, "message": str, "visible": bool,
  "icon_null": bool}, ...], ...}}}`; `visible` is the tray icon's `isVisible()` and
  `icon_null` its `icon().isNull()` at the `showMessage` call (S10 FIX-6: the two
  preconditions of NI-1). `--dry-run` sets `variety.qt.shell.tray_available` to return
  True (probe 7i: `isSystemTrayAvailable()` is False offscreen). A
  stopped run holds `"cases": {}`. Exit 0 for a dry run that made the 1, 1 and 2 calls.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
SCRIPT = CLONE / "scripts" / "qt" / "toast_run.py"
TIMEOUT_S = 60


def _run(out, *extra):
    assert SCRIPT.is_file(), "missing: %s" % SCRIPT
    env = dict(os.environ, VARIETY_PLATFORM="fake", QT_QPA_PLATFORM="offscreen")
    env.pop("VARIETY_TEST_LIFT", None)
    return subprocess.run([sys.executable, str(CHILD), str(SCRIPT), "--out", str(out), *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=str(CLONE), env=env, timeout=TIMEOUT_S)


@pytest.mark.timeout(150)
@pytest.mark.parametrize("case", ["dry", "dnd_stop"])
def test_tn02_toast_run_dry(case, tmp_path):
    """TN-02 (RED-B). [dry] `--dry-run --state-override 5` → exit 0; the spy holds 1, 1 and 2
    calls for A, B, C, each with `visible` True, `icon_null` False and a title holding the
    token and the case letter; 0 observers started; no file but the record under the output
    folder. Controls:
    `--state-override 5` without `--dry-run` → exit 2, and a run without `--dry-run`
    offscreen → exit 2, each with no record. [dnd_stop] `--dry-run --state-override 4` →
    exit 4, `stopped` names the state, 0 calls, 0 observers."""
    out = tmp_path / "run" / "toast_run.json"
    out.parent.mkdir()
    if case == "dnd_stop":
        r = _run(out, "--dry-run", "--state-override", "4")
        assert r.returncode == 4, (r.returncode, r.stdout, r.stderr)
        record = json.loads(out.read_text(encoding="utf-8"))
        assert record["notification_state"] == 4 and "4" in record["stopped"], record
        assert record["cases"] == {} and record["observers_started"] == 0, record
        assert record["verdict"] is None, record
        return
    for extra in (("--state-override", "5"), ()):
        r = _run(out, *extra)
        assert r.returncode == 2, (extra, r.returncode, r.stdout, r.stderr)
        assert not out.exists(), extra
    r = _run(out, "--dry-run", "--state-override", "5")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    record = json.loads(out.read_text(encoding="utf-8"))
    token = record["token"]
    assert re.fullmatch(r"[0-9a-f]{8}", token), token
    assert record["dry_run"] is True and record["stopped"] is None, record
    assert record["notification_state"] == 5 and record["observers_started"] == 0, record
    assert sorted(record["cases"]) == ["A", "B", "C"], sorted(record["cases"])
    calls = {name: record["cases"][name]["calls"] for name in "ABC"}
    assert {name: len(c) for name, c in calls.items()} == {"A": 1, "B": 1, "C": 2}, calls
    for name, made in calls.items():
        for call in made:
            assert call["visible"] is True and call["icon_null"] is False, (name, call)
            assert token in call["title"] and name in call["title"].replace(token, ""), call
    assert len({c["title"] for made in calls.values() for c in made}) == 4, calls
    assert sorted(p.name for p in out.parent.iterdir()) == ["toast_run.json"]
    assert "pwsh" not in r.stderr and "backstop" not in r.stderr, r.stderr
