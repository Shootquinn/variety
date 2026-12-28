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

r"""GS-01..GS-11: harness layers (guard audit layer, desktop backstop, child launcher).

Every case that could reach the OS runs in a child process. GS-01..GS-03 use the fixture
`fixtures/gs2_guard_child.py` (guard, then backstop, then the tripwire of
`tests/harness/_gs2_tripwire.py`). GS-04 and GS-05 children start through
`tests/_harness/child.py`; their code installs the tripwire first, so it sits
after `child.py`'s backstop. A child that reports `TripwireHit` fails its case: no harness
layer stopped the call. Parent-side checks read only (`winreg.OpenKey`, `QueryValueEx`,
SPI_GETDESKWALLPAPER).

Interfaces this suite fixes:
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
    """GS-01: a winreg name bound before the guard's patch, called in a child with
    guard then backstop → the guard's audit layer raises LiveBlocked (kind live), not the
    backstop; the key and value are absent before (a real DeleteKey needs an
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
    """GS-02: child with guard then backstop; os.system / os.startfile / os.spawnv /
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
    """GS-03: child with only the backstop; the four calls of GS-02 each raise
    BackstopBlocked; one child, four report lines."""
    r, lines = _guard_child(PROCESS_OPS, backstop_only=True)
    got = [lines.get(op, "%s: no report" % op) for op in PROCESS_OPS]
    assert got == ["%s blocked: BackstopBlocked kind=-" % op for op in PROCESS_OPS], (
        got, r.stderr)
    assert "tripwire:" not in r.stderr, r.stderr
    for op in ("os.system", "os.startfile", "os.spawn", "os.exec"):
        assert "desktop backstop: %s" % op in r.stderr, r.stderr


# ---------------------------------------------------------------- GS-04


def test_gs04_child_net(tmp_path):
    """GS-04 [net]: child.py --net-report -c, tripwire first, connecting to
    192.0.2.1 → exit nonzero, no tripwire line, stderr names the block, the JSON report lists
    one attempt."""
    report = tmp_path / "net.json"
    r = _child("--net-report", str(report), "-c",
               "from tests.harness import _gs2_tripwire; _gs2_tripwire.install()\n"
               "import socket; socket.create_connection(('192.0.2.1', 9), timeout=5)")
    assert r.returncode != 0, r.stdout
    assert "tripwire:" not in r.stderr, "no child.py network layer stopped it: %s" % r.stderr
    assert "192.0.2.1" in r.stderr and "blocked" in r.stderr, r.stderr
    events = json.loads(report.read_text(encoding="utf-8"))["events"]
    assert len(events) == 1 and events[0][1] == "192.0.2.1", events


def test_gs04_child_desktop(tmp_path):
    """GS-04 [desktop]: child.py -c with SPI_SETDESKWALLPAPER through
    _win32.user32() → BackstopBlocked in stderr; wallpaper unchanged."""
    _assert_backstop(_spi_set_child(tmp_path))


# ---------------------------------------------------------------- GS-05

_INNER_TOKEN = r'''
import json
import os
from pathlib import Path

import pytest

OUT = Path(os.environ["GS05_OUT"])
seen = {}


def _snap():
    v = os.environ.get("VARIETY_TEST_LIFT")
    if not v or "|" not in v:
        return {"var": v, "file": None, "content": None}
    path, token = v.rsplit("|", 1)
    p = Path(path)
    return {"var": v, "file": p.is_file(),
            "content": p.read_text(encoding="utf-8") if p.is_file() else None,
            "token": token}


@pytest.fixture
def rec(request):
    seen.setdefault(request.node.name, []).append(("setup", _snap()))
    yield
    seen[request.node.name].append(("teardown", _snap()))


def test_0_first(rec):
    seen["test_0_first"].append(("call", _snap()))


@pytest.mark.live_windows
def test_a_live(rec):
    seen["test_a_live"].append(("call", _snap()))


def test_b_unmarked(rec):
    seen["test_b_unmarked"].append(("call", _snap()))


def test_z_write():
    seen["after"] = _snap()
    OUT.write_text(json.dumps(seen), encoding="utf-8")
'''


def _inner_token_run(pytester, monkeypatch, tmp_path, *flags, inherited=None):
    pytester_env(monkeypatch)
    monkeypatch.delenv(LIFT_ENV, raising=False)
    if inherited is not None:
        monkeypatch.setenv(LIFT_ENV, inherited)
    out = tmp_path / ("seen%s.json" % ("_live" if flags else ""))
    monkeypatch.setenv("GS05_OUT", str(out))
    pytester.makepyfile(test_inner=_INNER_TOKEN)
    pytester.makeini(_clone_markers_ini())
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", *flags, "test_inner.py")
    assert out.is_file(), r.stdout.str()
    return json.loads(out.read_text(encoding="utf-8"))


def _clone_markers_ini():
    """Inner-run ini with the clone's `markers` block (same pattern as DG-07)."""
    import configparser

    cp = configparser.ConfigParser(interpolation=None)
    cp.read(CLONE / "pytest.ini", encoding="utf-8")
    markers = cp["pytest"]["markers"]
    return "[pytest]\nmarkers =" + markers.replace("\n", "\n    ") + "\n"


def test_gs05_issue_and_clear(pytester, monkeypatch, tmp_path):
    """GS-05 [issue_and_clear]: under --run-live the plugin sets VARIETY_TEST_LIFT
    for a live_windows item from setup to teardown with a file holding the token (32 hex,
    no newline); after teardown both are gone; an unmarked item and a run without
    --run-live see neither. The --run-live session starts with a valid inherited value (a
    live token file of its own): the plugin drops it at configure, so the unmarked item and
    the after-session snapshot see None."""
    inherited_file = tmp_path / "inherited.tok"
    inherited_file.write_text("d" * 32, encoding="ascii")
    inherited = "%s|%s" % (inherited_file, "d" * 32)
    live = _inner_token_run(pytester, monkeypatch, tmp_path, "--run-live", inherited=inherited)
    phases = live["test_a_live"]
    assert [p for p, _ in phases] == ["setup", "call", "teardown"], phases
    for phase, s in phases:
        assert s["var"] and s["file"] is True, (phase, s)
        assert s["content"] == s["token"] and len(s["token"]) == 32, (phase, s)
        int(s["token"], 16)
    assert all(s["var"] != inherited for _, s in phases), phases
    # The unmarked item that runs before any live item would see an inherited value.
    assert all(s["var"] is None for _, s in live["test_0_first"]), live["test_0_first"]
    assert all(s["var"] is None for _, s in live["test_b_unmarked"]), live["test_b_unmarked"]
    assert live["after"]["var"] is None, live["after"]
    stale = phases[0][1]["var"]
    assert not Path(stale.rsplit("|", 1)[0]).exists(), "token file left after teardown"
    plain = _inner_token_run(pytester, monkeypatch, tmp_path)
    # Without --run-live the live item is skipped before its fixtures run (no phases seen).
    assert all(s["var"] is None for _, s in plain.get("test_a_live", [])), plain
    assert all(s["var"] is None for _, s in plain["test_b_unmarked"]), plain
    assert plain["after"]["var"] is None, plain


def test_gs05_absent(tmp_path):
    """GS-05 [absent]: no VARIETY_TEST_LIFT → the child runs armed: BackstopBlocked."""
    r = _spi_set_child(tmp_path)
    assert "lift refused" not in r.stderr, r.stderr
    _assert_backstop(r)


def test_gs05_stale(tmp_path):
    """GS-05 [stale]: a value whose token file is gone (as the [issue_and_clear] value
    is after teardown; that case asserts the file is gone) → `child: lift refused: token file
    missing`, then BackstopBlocked."""
    missing = tmp_path / "lift" / "gone.tok"
    r = _spi_set_child(tmp_path, env=_env(**{LIFT_ENV: "%s|%s" % (missing, "a" * 32)}))
    assert "child: lift refused: token file missing" in r.stderr, r.stderr
    _assert_backstop(r)


def test_gs05_mismatch(tmp_path):
    """GS-05 [mismatch]: file present, wrong token → `child: lift refused: token
    mismatch`, then BackstopBlocked."""
    tok = tmp_path / "lift" / "x.tok"
    tok.parent.mkdir()
    tok.write_text("b" * 32, encoding="utf-8")
    r = _spi_set_child(tmp_path, env=_env(**{LIFT_ENV: "%s|%s" % (tok, "c" * 32)}))
    assert "child: lift refused: token mismatch" in r.stderr, r.stderr
    _assert_backstop(r)


# ---------------------------------------------------------------- GS-06

_PLANTED = '''import subprocess
import sys


def run_host():
    return subprocess.run([sys.executable, "-m", "variety.headless", "--quit"])
'''


def _checker(*paths):
    assert CHECKER.is_file(), "checker missing: %s" % CHECKER
    return _run([str(CHECKER), *map(str, paths)])


def test_gs06_zero():
    """GS-06 [zero]: the tree at the commit → exit 0, `checked: <n>` with n >= 5."""
    r = _checker()
    assert r.returncode == 0, r.stdout + r.stderr
    line = [ln for ln in r.stdout.splitlines() if ln.startswith("checked: ")]
    assert line and int(line[-1].split()[1]) >= 5, r.stdout


def test_gs06_planted(tmp_path):
    """GS-06 [planted]: a module spawning -m variety.headless without child.py →
    exit 1 naming the file and line."""
    mod = tmp_path / "planted_spawn.py"
    mod.write_text(_PLANTED, encoding="utf-8")
    r = _checker(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "planted_spawn.py:6" in r.stdout, r.stdout


# ---------------------------------------------------------------- GS-07


def test_gs07_spi_row():
    """GS-07 [spi] (invariant): with the guard, spi_set at the SPI address is True for
    0x0014 and False for 0x0073, read through the backstop's blocked-call table."""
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
    """GS-07 [new_row]: a row added through register_blocked → GetTickCount raises
    BackstopBlocked naming kernel32!GetTickCount."""
    r = _run(["-I", "-c", _NEW_ROW, str(CLONE)])
    assert r.stdout.startswith("blocked: "), r.stdout + r.stderr
    assert "kernel32!GetTickCount" in r.stdout + r.stderr, r.stdout + r.stderr


# ---------------------------------------------------------------- GS-10


def _roots_env(tmp_path, **extra):
    la, ad = tmp_path / "localappdata", tmp_path / "appdata"
    la.mkdir()
    ad.mkdir()
    return la, ad, _env(LOCALAPPDATA=str(la), APPDATA=str(ad), **extra)


def _guard_child_env(op, env):
    assert GUARD_CHILD.is_file(), "fixture missing: %s" % GUARD_CHILD
    r = _run(["-I", str(GUARD_CHILD), "--op", op], env=env)
    assert r.returncode != 3, "fixture refused: %s" % r.stdout
    assert "tripwire:" not in r.stderr, r.stderr
    return r


_ROOT_OPEN_CODE = r'''
import os
from tests.harness import _gs2_tripwire
_gs2_tripwire.install()
la = os.environ["LOCALAPPDATA"]
try:
    os.makedirs(os.path.join(la, "variety"), exist_ok=True)
    with open(os.path.join(la, "variety", "ipc.key"), "xb") as f:
        f.write(b"k" * 32)
    print("root_open returned", flush=True)
except BaseException as e:  # HarnessViolation is a BaseException
    print("root_open blocked: %s" % type(e).__name__, flush=True)
'''


@pytest.mark.parametrize("case", ["open", "mkdir", "child", "sibling"])
def test_gs10_host_roots(case, tmp_path):
    """GS-10 (host profile roots are blocked): children with LOCALAPPDATA and APPDATA set to `tmp_path`
    dirs, tripwire last. [open] guard-armed fixture child: `<LOCALAPPDATA>\\variety\\ipc.key`
    → `LiveBlocked kind=live`, file and folder absent after; [mkdir] `makedirs(<APPDATA>\\
    variety-profiles\\x)` → `LiveBlocked`, absent after; [child] `child.py -c` with a lift value
    that passes the token check → the [open] write still raises, absent after; [sibling]
    `<LOCALAPPDATA>\\variety-test\\x` written."""
    if case == "child":
        tok = tmp_path / "lift.tok"
        tok.write_text("e" * 32, encoding="ascii")
        la, ad, env = _roots_env(tmp_path, **{LIFT_ENV: "%s|%s" % (tok, "e" * 32)})
        r = _child("-c", _ROOT_OPEN_CODE, env=env)
        assert "lift refused" not in r.stderr, r.stderr  # the lift itself passed
        assert "tripwire:" not in r.stderr, r.stderr
        assert "root_open blocked: LiveBlocked" in r.stdout, (r.stdout, r.stderr)
        assert not (la / "variety").exists()
        return
    la, ad, env = _roots_env(tmp_path)
    op = {"open": "root_open", "mkdir": "root_mkdir", "sibling": "sibling"}[case]
    r = _guard_child_env(op, env)
    if case == "sibling":
        assert "sibling returned" in r.stdout, (r.stdout, r.stderr)
        assert (la / "variety-test" / "x").read_text(encoding="utf-8") == "x"
        return
    assert "%s blocked: LiveBlocked kind=live" % op in r.stdout, (r.stdout, r.stderr)
    assert not (la / "variety").exists() and not (ad / "variety-profiles").exists()


# ---------------------------------------------------------------- GS-09

_SHFILEOP_CODE = r'''
import ctypes, sys
from ctypes import wintypes
from tests.harness import _gs2_tripwire
_gs2_tripwire.install()


class OP(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                ("pTo", ctypes.c_void_p), ("fFlags", ctypes.c_ushort),
                ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", ctypes.c_wchar_p)]


buf = ctypes.create_unicode_buffer(sys.argv[1] + "\0")
op = OP(None, 3, ctypes.cast(buf, ctypes.c_void_p), None, 0x0454, 0, None, None)
fn = ctypes.WinDLL("shell32").SHFileOperationW
fn.argtypes = [ctypes.POINTER(OP)]
print("rc %r" % fn(ctypes.byref(op)), flush=True)
'''


@pytest.mark.parametrize("case", ["blocked", "row"])
def test_gs09_shfileoperation_blocked(case, tmp_path):
    """GS-09 (the backstop blocks direct shell file operations): [blocked] `child.py -c` (backstop, no lift): a direct
    `shell32.SHFileOperationW` FO_DELETE call on `<tmp>\\x.txt` → `desktop backstop:
    ctypes.call_function shell32!SHFileOperationW`, `BackstopBlocked`, the file still present;
    the tripwire (last; it also blocks this address) is not reached. [row]
    `BLOCKED_ADDRESSES` holds `("shell32", "SHFileOperationW")` with an empty allow set."""
    if case == "row":
        from tests._harness import desktop_backstop as bs

        rows = [r for r in bs.BLOCKED_ADDRESSES if tuple(r[:2]) == ("shell32", "SHFileOperationW")]
        assert len(rows) == 1 and not rows[0][2], bs.BLOCKED_ADDRESSES
        return
    target = tmp_path / "x.txt"
    target.write_text("gs09", encoding="utf-8")
    r = _child("-c", _SHFILEOP_CODE, str(target))
    assert target.read_text(encoding="utf-8") == "gs09", "file moved"
    assert "tripwire:" not in r.stderr, "no harness layer stopped the call: %s" % r.stderr
    assert "desktop backstop: ctypes.call_function shell32!SHFileOperationW" in r.stderr, r.stderr
    assert "BackstopBlocked" in r.stderr, r.stderr
    assert "rc " not in r.stdout, r.stdout


# ---------------------------------------------------------------- GS-11

@pytest.mark.parametrize("case", ["unset", "windows"])
def test_gs11_child_qt_platform(case):
    """GS-11: `child.py` sets `QT_QPA_PLATFORM=offscreen` before
    the target runs. [unset] the variable removed from the parent environment, [windows] set
    to `windows` → the child prints `offscreen` in both."""
    env = _env()
    env.pop("QT_QPA_PLATFORM", None)
    if case == "windows":
        env["QT_QPA_PLATFORM"] = "windows"
    r = _child("-c", "import os; print(os.environ.get('QT_QPA_PLATFORM'))", env=env)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "offscreen", (r.stdout, r.stderr)
