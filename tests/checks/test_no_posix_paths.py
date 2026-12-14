r"""NP-01: no POSIX paths in the Core-boundary list or the shipped `variety.conf` (TP-5.4c,
`[5.4c]`; gameplan 5.4 zero and known-bads).

Checker `scripts/checks/no_posix_paths.py [PATH ...]` (5.4c production): scans the given files,
or with no PATH the Core-boundary list (`boundary_files()` from the sibling `core_boundary.py`)
plus `variety/data/config/variety.conf`. In `.py` files it reads string constants (docstrings
excluded); in other files every line. A hit is a value matching `^/(usr|etc|home|tmp|var|opt|bin)/`
or containing `~/.config`. Exclusions are named in the script with reasons. Prints
`posix: <path>:<line>: <text>` per hit and exits 1 on any, else 0.
"""

import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "no_posix_paths.py"
OPEN = "1e747dd"  # Step 5 <open> (Phase 2 branch base)
CONF = "variety/data/config/variety.conf"


def _run(*paths):
    assert CHECKER.is_file(), "checker missing: %s (5.4c implement)" % CHECKER
    return subprocess.run([sys.executable, str(CHECKER), *map(str, paths)],
                          capture_output=True, text=True, cwd=CLONE, timeout=120)


def _hits(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("posix: ")]


def _scanned():
    sys.path.insert(0, str(CLONE / "scripts" / "checks"))
    try:
        from core_boundary import boundary_files
    finally:
        sys.path.pop(0)
    return [p.relative_to(CLONE).as_posix() for p in boundary_files()] + [CONF]


@pytest.mark.parametrize("case", ["zero", "fixture", "baseline"])
def test_np01_no_posix_paths(case, tmp_path):
    """NP-01: [zero] the tree at the commit → exit 0, no hit; [fixture] a fixture module
    holding `"/usr/share/backgrounds"` → 1 hit naming the file and line 2, exit 1; [baseline]
    the checker over `git show <open>:` copies of the scanned files → exit 1 (list printed)."""
    if case == "zero":
        r = _run()
        assert _hits(r) == [] and r.returncode == 0, (r.stdout, r.stderr)
    elif case == "fixture":
        bad = tmp_path / "bad_posix.py"
        bad.write_text('"""Docstring /usr/share/doc is not a constant."""\n'
                       'FOLDER = "/usr/share/backgrounds"\n', encoding="utf-8")
        r = _run(bad)
        hits = _hits(r)
        assert r.returncode == 1 and len(hits) == 1, (r.stdout, r.stderr)
        assert "bad_posix.py:2:" in hits[0], hits
    else:
        copies = []
        for rel in _scanned():
            r = subprocess.run(["git", "show", "%s:%s" % (OPEN, rel)], capture_output=True,
                               cwd=CLONE, timeout=60)
            if r.returncode != 0:
                continue  # file added after <open>
            dest = tmp_path / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.stdout)
            copies.append(dest)
        assert copies, "no baseline copies"
        r = _run(*copies)
        print("NP-01 [baseline] hits at %s:\n%s" % (OPEN, "\n".join(_hits(r))))
        assert r.returncode == 1 and _hits(r), (r.stdout, r.stderr)
