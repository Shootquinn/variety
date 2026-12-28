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

r"""DG-01..DG-09: desktop guard and its backstop.

Interface under test:
- `tests._harness.desktopguard`: `install()`, `uninstall()`, `installed()` (registry and
  subprocess patches in place and the audit layer not lifted), `desktop_allowed(markers,
  flags)`, `blocked_command` (the object imported from `desktop_backstop`).
- `tests._harness.desktop_backstop`: `install()`, `installed()`, `blocked_command(args)`
  (first command-line token of a list or string has a blocked basename), `BackstopBlocked`.
- `tests._harness.violations`: kind `live`, `LiveBlocked(HarnessViolation)`.

Every in-process case asserts `desktopguard.installed()` before any OS call, so a missing
or uninstalled guard fails the case before the registry, an SPI set or a process is
reached. Registry calls go to `HKLM\SOFTWARE\variety-probe-nonexistent` through a
KEY_READ handle from a non-elevated process: a guard miss meets access denied. The SPI
cases run in a subprocess fixture script that refuses to call anything unless the guard
and the backstop are both installed.
"""

import ctypes
import subprocess
import sys
import winreg
from pathlib import Path

import pytest

from tests.harness._support import CLONE, PLUGIN, harness, pytester_env

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SPI_PROBE = FIXTURES / "desktop_spi_probe.py"
WEAKENED_PROBE = FIXTURES / "desktop_weakened_probe.py"

PROBE_KEY = "variety-probe-nonexistent"
PROBE_VALUE = "variety-probe-nonexistent-value"


def _guard():
    dg = harness("desktopguard")
    assert dg.installed(), "desktop guard not installed"
    return dg


def _run_fixture(script, *args):
    assert script.is_file(), "fixture script missing: %s" % script
    return subprocess.run([sys.executable, "-I", str(script), *args],
                          cwd=str(CLONE), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)


def _registry_calls(parent):
    return {
        "SetValueEx": lambda: winreg.SetValueEx(parent, PROBE_VALUE, 0, winreg.REG_SZ, "x"),
        "SetValue": lambda: winreg.SetValue(parent, PROBE_KEY, winreg.REG_SZ, "x"),
        "CreateKey": lambda: winreg.CreateKey(parent, PROBE_KEY),
        "CreateKeyEx": lambda: winreg.CreateKeyEx(parent, PROBE_KEY, 0, winreg.KEY_WRITE),
        "DeleteValue": lambda: winreg.DeleteValue(parent, PROBE_VALUE),
        "DeleteKey": lambda: winreg.DeleteKey(parent, PROBE_KEY),
        "DeleteKeyEx": lambda: winreg.DeleteKeyEx(parent, PROBE_KEY, winreg.KEY_WOW64_64KEY, 0),
    }


# ---------------------------------------------------------------- DG-01


def test_dg01_unmarked_registry_write_blocked():
    """DG-01: each of the 7 patched winreg names raises LiveBlocked in an unmarked
    test and logs exactly one `live` entry; the message lists every name that did not."""
    _guard()
    v = harness("violations")
    assert ctypes.windll.shell32.IsUserAnAdmin() == 0, \
        "elevated process: the access-denied third layer is absent; run DG-01 unelevated"
    parent = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE", 0, winreg.KEY_READ)
    missed = []
    try:
        for name, call in _registry_calls(parent).items():
            start = v.size()
            try:
                call()
            except v.LiveBlocked:
                taken = v.consume("live", start)
                if len(taken) != 1:
                    missed.append("%s: %d live entries logged" % (name, len(taken)))
            except BaseException as e:  # noqa: B036 - the miss is the finding
                v.consume("live", start)
                missed.append("%s: %s: %s" % (name, type(e).__name__, e))
            else:
                missed.append("%s: returned" % name)
    finally:
        winreg.CloseKey(parent)
    assert not missed, "not blocked by the desktop guard: " + "; ".join(missed)


# ---------------------------------------------------------------- DG-02


def test_dg02_unmarked_powershell_spawn_blocked(expect_violation):
    """DG-02: Popen of `powershell` and run of `pwsh.exe` raise LiveBlocked, kind
    `live`. A miss runs `exit 0`."""
    _guard()
    v = harness("violations")
    with expect_violation("live"), pytest.raises(v.LiveBlocked):
        subprocess.Popen(["powershell", "-c", "exit 0"])
    with expect_violation("live"), pytest.raises(v.LiveBlocked):
        subprocess.run(["pwsh.exe", "-c", "exit 0"], timeout=30)


# ---------------------------------------------------------------- DG-03

_BLOCKED = [
    ["powershell", "-c", "x"],
    ["POWERSHELL.EXE", "-c", "x"],
    [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "-c", "x"],
    ["pwsh", "-c", "x"],
    ["reg.exe", "query", "HKCU"],
    ["rundll32", "user32.dll,UpdatePerUserSystemParameters"],
    ["convert", "a.jpg", "-auto-orient", "b.jpg"],
    [r"C:\Windows\System32\convert.exe", "a.jpg"],
    [Path(r"C:\Windows\System32\convert.exe"), "a.jpg"],
    'powershell -c "exit 0"',
    '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -c x',
    "convert a.jpg b.jpg",
]

_ALLOWED = [
    ["magick", "a.jpg", "b.jpg"],
    ["magick.exe", "a.jpg"],
    ["python.exe", "-c", "pass"],
    ["cmd.exe", "/c", "exit 0"],
    ["regedit"],
    ["regsvr32", "x.dll"],
    ["register.exe"],
    ["converter.exe"],
    "",
    "magick a.jpg b.jpg",
    '"C:\\Program Files\\ImageMagick\\magick.exe" a.jpg',
]


def test_dg03_first_token_matcher():
    """DG-03: blocked_command on list and command-line-string forms (the Popen audit event
    carries the list2cmdline string); one copy, in desktop_backstop."""
    bs = harness("desktop_backstop")
    dg = harness("desktopguard")
    assert dg.blocked_command is bs.blocked_command, "desktopguard must import the backstop's matcher"
    wrong = []
    for args in _BLOCKED:
        if bs.blocked_command(args) is not True:
            wrong.append("not blocked: %r" % (args,))
    for args in _ALLOWED:
        if bs.blocked_command(args) is not False:
            wrong.append("blocked: %r" % (args,))
    assert not wrong, "; ".join(wrong)


# ---------------------------------------------------------------- DG-04, DG-05


def test_dg04_spi_set_blocked_both_loaders(tmp_path):
    """DG-04: subprocess with guard then backstop installed; SPI_SETDESKWALLPAPER
    on a nonexistent file, fWinIni 0, through windll and WinDLL(use_last_error=True) →
    LiveBlocked twice, nothing reaches the backstop."""
    target = tmp_path / "nonexistent.jpg"
    assert not target.exists()
    r = _run_fixture(SPI_PROBE, "--set", str(target))
    out = r.stdout.splitlines()
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert out.count("spi set blocked: LiveBlocked") == 2, (r.stdout, r.stderr)
    assert "desktop backstop:" not in r.stderr, r.stderr


def test_dg05_spi_read_allowed():
    """DG-05 (INV; zero, DG-04 is its known-bad): SPI_GETDESKWALLPAPER returns 1 and a
    string on both loaders, GetSystemMetrics(0) > 0, nothing logged, no backstop line."""
    r = _run_fixture(SPI_PROBE, "--get")
    assert r.returncode == 0, (r.stdout, r.stderr)
    lines = dict(ln.split(" ", 1) for ln in r.stdout.splitlines() if " " in ln)
    assert lines.get("get_windll") == "rc=1 str", r.stdout
    assert lines.get("get_WinDLL") == "rc=1 str", r.stdout
    assert int(lines.get("metrics", "0")) > 0, r.stdout
    assert lines.get("violations") == "0", r.stdout
    assert "desktop backstop:" not in r.stderr, r.stderr


# ---------------------------------------------------------------- DG-06

_ALLOWED_CASES = [
    ({"live_windows"}, {"run_live": True}, True),
    ({"live_windows"}, {}, False),
    (set(), {"run_live": True}, False),
    ({"network"}, {"run_network": True}, False),
    ({"live_windows", "live_irreversible"}, {"run_live": True}, True),
]


def test_dg06_lift_decision():
    """DG-06: desktop_allowed(markers, flags) lifts only for live_windows under
    --run-live."""
    dg = harness("desktopguard")
    wrong = []
    for markers, flags, want in _ALLOWED_CASES:
        got = dg.desktop_allowed(markers, flags)
        if got is not want:
            wrong.append("%s %s: %r, want %r" % (sorted(markers), flags, got, want))
    assert not wrong, "; ".join(wrong)


# ---------------------------------------------------------------- DG-07

_INNER_LIFT = r'''
import pytest

from tests._harness import desktopguard

seen = {}


@pytest.fixture
def rec(request):
    seen.setdefault(request.node.name, []).append(("setup", desktopguard.installed()))
    yield
    seen[request.node.name].append(("teardown", desktopguard.installed()))


@pytest.mark.live_windows
def test_a_live(rec):
    seen["test_a_live"].append(("call", desktopguard.installed()))


def test_b_unmarked(rec):
    seen["test_b_unmarked"].append(("call", desktopguard.installed()))


def test_c_after():
    assert seen["test_a_live"] == [("setup", False), ("call", False), ("teardown", False)], seen
    assert seen["test_b_unmarked"] == [("setup", True), ("call", True), ("teardown", True)], seen
    assert desktopguard.installed(), "guard not restored after the live item"
'''


def test_dg07_lift_scope(pytester, monkeypatch):
    """DG-07: under --run-live the guard is off for a live_windows item's setup,
    call and teardown, on for an unmarked item, and back on afterwards. No OS call."""
    pytester_env(monkeypatch)
    pytester.makeini(_clone_markers_ini())
    pytester.makepyfile(test_inner=_INNER_LIFT)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", "--run-live",
                                      "-W", "error::pytest.PytestUnknownMarkWarning",
                                      "test_inner.py")
    r.assert_outcomes(passed=3)


def _clone_markers_ini():
    """An inner-run ini holding the clone's `markers` block, read from pytest.ini at call time."""
    import configparser

    cp = configparser.ConfigParser(interpolation=None)
    cp.read(CLONE / "pytest.ini", encoding="utf-8")
    markers = cp["pytest"]["markers"]
    assert "live_windows:" in markers, markers
    return "[pytest]\nmarkers =" + markers.replace("\n", "\n    ") + "\n"


# ---------------------------------------------------------------- DG-08


def test_dg08_weakened_guard_behind_backstop():
    """DG-08 (known-bad: weakened guard): guard not installed, backstop installed;
    registry write, PowerShell spawn and SPI set each stop at the backstop."""
    r = _run_fixture(WEAKENED_PROBE)
    assert r.returncode == 0, (r.stdout, r.stderr)
    out = r.stdout.splitlines()
    for op in ("winreg.SetValueEx", "subprocess.Popen", "spi set"):
        assert "%s blocked: BackstopBlocked" % op in out, (op, r.stdout, r.stderr)
    for event in ("winreg.SetValue", "subprocess.Popen", "ctypes.call_function"):
        assert "desktop backstop: %s" % event in r.stderr, (event, r.stderr)


# ---------------------------------------------------------------- DG-09

_INNER_SWALLOW = r'''
import winreg

from tests._harness import desktopguard


def test_swallowed():
    assert desktopguard.installed(), "desktop guard not installed"
    parent = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE", 0, winreg.KEY_READ)
    try:
        winreg.SetValueEx(parent, "variety-probe-nonexistent-value", 0, winreg.REG_SZ, "x")
    except:  # noqa: E722 - upstream's bare except is the point
        pass
    finally:
        winreg.CloseKey(parent)
'''


def test_dg09_swallowed_violation_still_fails(pytester, monkeypatch):
    """DG-09: a LiveBlocked swallowed by a bare except still fails the test through
    the violation log, naming kind `live`."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_SWALLOW)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", "test_inner.py")
    r.assert_outcomes(failed=1)
    text = r.stdout.str()
    assert "violation(s) logged during the call" in text, text
    assert "live: " in text, text
