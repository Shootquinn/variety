r"""NL-03: no platform branch in the core (S21 4, `[5.3] fix`; W2-SE1 N-6; Core boundary).

Plan row NL-02 of "S21 fix rows (S20r)"; numbered NL-03 here because NL-02 is the Phase 1
known-bad row of `test_no_windows_literals.py`. Checker `scripts/checks/no_platform_branch.py
[ROOT]`: AST over `ROOT/variety/core/**`, every `os.name` / `sys.platform` reference outside
the named exception `core/engine.py` `_maybe_copy_script` is a hit; exit 1 on any hit.
"""

import subprocess
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "no_platform_branch.py"
PLANTED = 'import sys\n\n\ndef pick():\n    if sys.platform == "win32":\n        return 1\n    return 0\n'


def _run(*args):
    return subprocess.run([sys.executable, str(CHECKER), *map(str, args)],
                          capture_output=True, text=True, cwd=CLONE, timeout=120)


def _hits(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("branch: ")]


def test_nl03_no_platform_branch_in_core(tmp_path):
    """NL-03 (plan NL-02): [zero] the clone → exit 0, 0 hits, the `_maybe_copy_script`
    exclusion printed with its reason; known-bad: a planted `if sys.platform == "win32"` in a
    fixture core module → exit 1, exactly 1 hit naming it."""
    r = _run()
    assert r.returncode == 0 and _hits(r) == [], r.stdout + r.stderr
    assert "excluded: variety/core/engine.py:_maybe_copy_script: hook example suffix" in r.stdout, \
        r.stdout
    core = tmp_path / "variety" / "core"
    core.mkdir(parents=True)
    (core / "planted.py").write_text(PLANTED, encoding="utf-8")
    bad = _run(tmp_path)
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert _hits(bad) == ['branch: variety/core/planted.py:5: if sys.platform == "win32":'], \
        bad.stdout
