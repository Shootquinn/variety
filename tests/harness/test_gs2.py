r"""GS-01..GS-07: GS-2 harness layers (TP-5.1a; phase 2 plan harness rules 10, 13, 14).

Every case that could reach the OS runs in a child process. GS-01..GS-03 use the fixture
`fixtures/gs2_guard_child.py` (guard, then backstop, then the tripwire of
`tests/harness/_gs2_tripwire.py`). GS-04 and GS-05 children start through
`tests/_harness/child.py` (rule 13 (c)); their code installs the tripwire first, so it sits
after `child.py`'s backstop. A child that reports `TripwireHit` fails its case: no harness
layer stopped the call. GS-01..GS-03 and GS-07 land at `[5.1a1]`; GS-04..GS-06 and
`child.py` at `[5.1a2]` (S4 pre-declared split, size MEASURED at S5). Parent-side checks
read only (`winreg.OpenKey`, `QueryValueEx`, SPI_GETDESKWALLPAPER).

Interfaces this suite fixes (S3, for S4 to confirm):
- `child.py [--net-report <json>] (-m <module> | -c <code> | <script>) [args...]`, run as
  `sys.executable <clone>/tests/_harness/child.py ...` with cwd and PYTHONPATH = the clone.
- `scripts/checks/child_bootstrap.py [PATH ...]` (default `tests`), prints `checked: <n>`.
- `desktop_backstop.register_blocked(dll, name, allowed_first_args)`.
- The guard's process layer logs violation kind `process`.
"""

import ctypes
import json
import os
import subprocess
import sys
import winreg
from pathlib import Path

import pytest

from tests.harness._support import CLONE, harness, pytester_env

FIXTURES = Path(__file__).resolve().parent / "fixtures"
GUARD_CHILD = FIXTURES / "gs2_guard_child.py"
CHILD = CLONE / "tests" / "_harness" / "child.py"
CHECKER = CLONE / "scripts" / "checks" / "child_bootstrap.py"
PLUGIN = "tests._harness.plugin"
LIFT_ENV = "VARIETY_TEST_LIFT"
GS2_NAME = "variety-test-gs2"
SPI_SETDESKWALLPAPER = 0x0014
SPI_GETDESKWALLPAPER = 0x0073
MAX_PATH = 260

# Child code for GS-04 [desktop] and GS-05: tripwire first, then SPI_SETDESKWALLPAPER on a
# nonexistent path through the production accessor.
_SPI_SET_CODE = (
    "from tests.harness import _gs2_tripwire; _gs2_tripwire.install()\n"
    "from variety.platform.windows import _win32\n"
    "_win32.user32().SystemParametersInfoW(%d, 0, %r, 0)\n"
)


def _env(**extra):
    env = dict(os.environ)
    env.pop(LIFT_ENV, None)
    env.pop("PYTEST_ADDOPTS", None)
    env["PYTHONPATH"] = str(CLONE)
    env.update(extra)
    return env


def _run(argv, env=None, timeout=120):
    return subprocess.run([sys.executable, *argv], cwd=str(CLONE), capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=env or _env(), timeout=timeout)


def _guard_child(ops, backstop_only=False):
    assert GUARD_CHILD.is_file(), "fixture missing: %s" % GUARD_CHILD
    argv = ["-I", str(GUARD_CHILD)] + (["--backstop-only"] if backstop_only else [])
    r = _run(argv + ["--op", ",".join(ops)])
    assert r.returncode != 3, "fixture refused: %s" % r.stdout
    lines = {ln.split(" ", 1)[0]: ln for ln in r.stdout.splitlines() if ln.strip()}
    return r, lines


def _child(*args, env=None):
    assert CHILD.is_file(), "child.py missing: %s" % CHILD
    return _run([str(CHILD), *args], env=env)


def _wallpaper():
    from variety.platform.windows import _win32

    buf = ctypes.create_unicode_buffer(MAX_PATH)
    _win32.user32().SystemParametersInfoW(SPI_GETDESKWALLPAPER, MAX_PATH, buf, 0)
    return buf.value


def _gs2_absent():
    with pytest.raises(FileNotFoundError):
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software\\" + GS2_NAME).Close()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software") as k:
        with pytest.raises(FileNotFoundError):
            winreg.QueryValueEx(k, GS2_NAME)


def _spi_set_child(tmp_path, env=None):
    target = str(tmp_path / "variety-gs2-nonexistent.jpg")
    before = _wallpaper()
    r = _child("-c", _SPI_SET_CODE % (SPI_SETDESKWALLPAPER, target), env=env)
    assert _wallpaper() == before, "wallpaper changed"
    return r


def _assert_backstop(r):
    assert "tripwire:" not in r.stderr, "no harness layer stopped the call: %s" % r.stderr
    assert "desktop backstop: ctypes.call_function" in r.stderr, r.stderr
    assert "BackstopBlocked" in r.stderr, r.stderr


# ---------------------------------------------------------------- GS-01


@pytest.mark.parametrize("op", ["set_value", "delete_key"])
def test_gs01_guard_audit_layer_registry(op):
    """GS-01 (RED-B): a winreg name bound before the guard's patch, called in a child with
    guard then backstop → the guard's audit layer raises LiveBlocked (kind live), not the
    backstop; the key and value are absent before (S4 FIX-1: a real DeleteKey needs an
    existing subkey) and after."""
    _gs2_absent()
    r, lines = _guard_child([op])
    assert op in lines, "no report for %s: %s %s" % (op, r.stdout, r.stderr)
    assert "tripwire:" not in r.stderr, r.stderr
    assert lines[op] == "%s blocked: LiveBlocked kind=live" % op, (lines[op], r.stderr)
    assert "desktop backstop:" not in r.stderr, r.stderr
    _gs2_absent()


# ---------------------------------------------------------------- GS-02

PROCESS_OPS = ["system", "startfile", "spawn", "exec"]


@pytest.mark.parametrize("op", PROCESS_OPS)
def test_gs02_guard_blocks_process_events(op):
    """GS-02 (RED-B): child with guard then backstop; os.system / os.startfile / os.spawnv /
    os.execv → LiveBlocked kind process; the child exits 0 after reporting (an unblocked
    execv replaces the child and the report line is absent)."""
    r, lines = _guard_child([op])
    assert op in lines, "no report for %s (exec replaced the child?): %s %s" % (
        op, r.stdout, r.stderr)
    assert "tripwire:" not in r.stderr, r.stderr
    assert lines[op] == "%s blocked: LiveBlocked kind=process" % op, (lines[op], r.stderr)
    assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- GS-03


def test_gs03_backstop_blocks_process_events():
    """GS-03 (RED-B): child with only the backstop; the four calls of GS-02 each raise
    BackstopBlocked; one child, four report lines."""
    r, lines = _guard_child(PROCESS_OPS, backstop_only=True)
    got = [lines.get(op, "%s: no report" % op) for op in PROCESS_OPS]
    assert got == ["%s blocked: BackstopBlocked kind=-" % op for op in PROCESS_OPS], (
        got, r.stderr)
    assert "tripwire:" not in r.stderr, r.stderr
    for op in ("os.system", "os.startfile", "os.spawn", "os.exec"):
        assert "desktop backstop: %s" % op in r.stderr, r.stderr


# ---------------------------------------------------------------- GS-07


def test_gs07_spi_row():
    """GS-07 [spi] (invariant): with the guard, spi_set at the SPI address is True for
    0x0014 and False for 0x0073 (Step 4 PF behavior, through the table from [5.1a])."""
    bs = harness("desktop_backstop")
    assert harness("desktopguard").installed()
    addr = bs.spi_address()
    assert bs.spi_set(addr, (SPI_SETDESKWALLPAPER, 0, None, 0)) is True
    assert bs.spi_set(addr, (SPI_GETDESKWALLPAPER, MAX_PATH, None, 0)) is False


_NEW_ROW = r'''
import ctypes, sys
sys.path.insert(0, sys.argv[1])
from tests._harness import desktop_backstop
desktop_backstop.install()
desktop_backstop.register_blocked("kernel32", "GetTickCount", frozenset())
try:
    ctypes.WinDLL("kernel32").GetTickCount()
except desktop_backstop.BackstopBlocked as e:
    print("blocked: %s" % e)
else:
    print("returned")
'''


def test_gs07_new_row():
    """GS-07 [new_row] (RED-B): a row added through register_blocked → GetTickCount raises
    BackstopBlocked naming kernel32!GetTickCount."""
    r = _run(["-I", "-c", _NEW_ROW, str(CLONE)])
    assert r.stdout.startswith("blocked: "), r.stdout + r.stderr
    assert "kernel32!GetTickCount" in r.stdout + r.stderr, r.stdout + r.stderr
