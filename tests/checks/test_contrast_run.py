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

"""CW-01, CW-02: the contrast wrapper (steps 1-7 of `wrap` in `scripts/qt/contrast_run.py`;
Microsoft Learn `HIGHCONTRASTW` structure, winuser.h). Every row drives the wrapper with a
fake host object and a fake clock: no `SystemParametersInfoW` call, no child process, no
real wait.

Interface this suite fixes: `scripts/qt/contrast_run.py` imports
with no PySide6 and no Win32 call at module level, and holds:
- Constants `SPI_GETHIGHCONTRAST` 0x42, `SPI_SETHIGHCONTRAST` 0x43, `HCF_HIGHCONTRASTON` 1,
  `SPIF_SENDCHANGE` 2, `ON_WAIT_S` 30, `HOLD_S` 2, `RESTORE_WAIT_S` 60,
  `WATCHDOG_MARGIN_S` 60, `DEFER_S` 150; `RECORDED`, the six captured keys that are recorded
  and not compared (`default_scheme`, `high_contrast_scheme`,
  `previous_high_contrast_scheme`, `last_high_contrast_theme`, `pre_high_contrast_scheme`,
  `high_contrast_key`); `COMPARED`, the nine keys compared after a restore (Windows
  stores the scheme name at the first switch and no set call puts it back, so
  `default_scheme` is recorded).
- The host object (the real one is built in `main` alone):
  `get() -> {"flags": int, "default_scheme": str}` (`SPI_GETHIGHCONTRAST`);
  `set(flags, default_scheme)` (the one `SPI_SETHIGHCONTRAST` site; it passes the constant
  `SPIF_SENDCHANGE` as `fWinIni`, which CW-02 resolves by AST);
  `capture() -> dict` (`flags`, `registry_flags`, `current_theme`, `wallpaper`,
  `wallpaper_style`, `apps_use_light_theme`, `system_uses_light_theme`, `accent_color`,
  `sys_colors` (31 integers) and the `RECORDED` keys; `high_contrast_key` is every value of
  the `HighContrast` registry key as name → [type, data]);
  `start_watchdog(state_path, deadline_s)`; `start_child(argv)` → an object with
  `wait(timeout)` (the exit code; `subprocess.TimeoutExpired` past the timeout) and `kill()`;
  `now() -> float` seconds and `sleep(seconds)`, the wrapper's one clock.
- The state file, JSON: `{"status": "captured" | "restoring" | "restored", "captured":
  <capture() before the change>, "differs": [<key>, ...], "recorded_changed": [<key>, ...]}`.
  `recorded_changed` is the sorted `RECORDED` keys whose value differs from
  the captured one; `restore` and `verify` write it and print one stdout line that names
  the keys. No exit code depends on it.
- `wrap(host, state_path, child_argv, timeout_s) -> int`: steps 1-7. 0 or the child's exit
  code; 3 a captured item differs after two restores (stderr and `differs` name each); 4
  (step 5 waits until `SPI_GETHIGHCONTRAST` reads on and the system colors,
  changed from the captured ones, have held still for `HOLD_S`; step 7 waits up to
  `RESTORE_WAIT_S` after each restore call before the second one or exit 3)
  contrast already on, or the state file cannot be written (no `set`, no watchdog, no
  child); 5 the child passed the timeout (killed); 6 on was not read within `ON_WAIT_S`
  (restored, no child). A `KeyboardInterrupt` in the child wait leaves after the restore.
- `restore(host, state_path) -> int` (`--restore`): sets the stored flags and compares; 0 or
  3. `verify(host, state_path) -> int` (`--verify`): compares, no `set`; 0 or 3.
- `watchdog(host, state_path, deadline_s) -> int` (`--watchdog <file> --deadline <s>`): waits
  `deadline_s` on the host clock, then reads the state file: `restored` → no call;
  `restoring` → waits up to `DEFER_S` more for `restored`, then restores; else restores.
"""

import ast
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "qt" / "contrast_run.py"
FLAGS = 126  # HIGHCONTRASTW.dwFlags read with contrast off on a test host
OFF_COLORS = list(range(100, 131))
ON_COLORS = list(range(200, 231))
CHILD_ARGV = ["py", "capture_screens.py", "--require-high-contrast"]
T0 = 1000.0


def _module():
    assert SCRIPT.is_file(), "missing: %s" % SCRIPT
    before = {name for name in sys.modules if name.startswith("PySide6")}
    spec = importlib.util.spec_from_file_location("contrast_run_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert {name for name in sys.modules if name.startswith("PySide6")} == before
    return module


class FakeChild:
    def __init__(self, host, result):
        self.host, self.result, self.waits, self.kills = host, result, [], 0

    def wait(self, timeout=None):
        self.waits.append(timeout)
        self.host.log.append("child_wait")
        if self.result == "timeout":
            self.host.t += timeout
            raise subprocess.TimeoutExpired(CHILD_ARGV, timeout)
        if self.result == "interrupt":
            raise KeyboardInterrupt
        self.host.t += 5
        return self.result

    def kill(self):
        self.kills += 1
        self.host.log.append("child_kill")


class FakeHost:
    """The host object of `contrast_run`: flags, captured items, a clock; every call logged."""

    def __init__(self, flags=FLAGS, child=0, never_on=False, stuck=None, on_lag=0, off_lag=0,
                 scheme_at_switch=None):
        self.flags, self.scheme, self.t = flags, "", T0
        # Windows stores this name at the first switch on, and a
        # set call with the captured empty name leaves it
        self.scheme_at_switch = scheme_at_switch
        self.child, self.never_on, self.stuck = child, never_on, stuck
        # the system colors trail a set call by `on_lag` / `off_lag` seconds
        self.on_lag, self.off_lag = on_lag, off_lag
        self.colors = list(ON_COLORS if flags & 1 else OFF_COLORS)
        self.arriving = None  # (clock, colors)
        self.child_started = []
        self.changed = False
        self.log, self.sets, self.watchdogs, self.children = [], [], [], []
        self.on_sleep = None
        self.recorded = "High Contrast Black"

    def get(self):
        self.log.append("get")
        return {"flags": self.flags, "default_scheme": self.scheme}

    def set(self, flags, default_scheme):
        self.log.append("set")
        self.sets.append((self.t, flags, default_scheme))
        if flags & 1:
            if self.never_on:
                return
            self.changed = True
            self.recorded = "High Contrast White"  # Windows writes it at a switch
            if self.scheme_at_switch is not None:
                self.scheme = self.scheme_at_switch
            self.arriving = (self.t + self.on_lag, list(ON_COLORS))
        else:
            self.arriving = (self.t + self.off_lag, list(OFF_COLORS))
        self.flags = flags

    def capture(self):
        self.log.append("capture")
        if self.arriving and self.t >= self.arriving[0]:
            self.colors, self.arriving = self.arriving[1], None
        items = {"flags": self.flags, "default_scheme": self.scheme,
                 "registry_flags": str(self.flags), "current_theme": "aero.theme",
                 "wallpaper": "C:\\w\\img0.jpg", "wallpaper_style": "10",
                 "apps_use_light_theme": 1, "system_uses_light_theme": 1,
                 "accent_color": 4292311040,
                 "sys_colors": list(self.colors),
                 "high_contrast_scheme": self.recorded,
                 "previous_high_contrast_scheme": "", "last_high_contrast_theme": "",
                 "pre_high_contrast_scheme": "",
                 "high_contrast_key": {"Flags": [1, str(self.flags)],
                                       "High Contrast Scheme": [1, self.recorded]}}
        if self.stuck and self.changed:
            items[self.stuck] = "hcblack.theme"
        return items

    def start_watchdog(self, state_path, deadline_s):
        state = json.loads(Path(state_path).read_text(encoding="utf-8"))
        self.log.append("watchdog")
        self.watchdogs.append((str(state_path), deadline_s, state))

    def start_child(self, argv):
        self.log.append("child")
        self.child_started.append(self.t)
        self.children.append(FakeChild(self, self.child))
        self.children[-1].argv = list(argv)
        return self.children[-1]

    def now(self):
        return self.t

    def sleep(self, seconds):
        assert seconds > 0, seconds
        self.t += seconds
        assert self.t < T0 + 7200, "the wrapper waits without end"
        if self.on_sleep:
            self.on_sleep(self)


def _status(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_state(path, status, host):
    """A state file in the declared form, captured with contrast off."""
    off = FakeHost().capture()
    Path(path).write_text(json.dumps({"status": status, "captured": off, "differs": []}),
                          encoding="utf-8")
    host.flags, host.changed, host.colors = FLAGS | 1, True, list(ON_COLORS)


WRAP_CASES = ["order", "flags", "restore_ok", "restore_child_fail", "restore_timeout",
              "restore_interrupt", "already_on", "state_unwritable", "never_on",
              "verify_mismatch", "restore_mode", "watchdog_started"]
WATCHDOG_CASES = ["watchdog_restores", "watchdog_noop", "watchdog_defers"]


@pytest.mark.parametrize("case", WRAP_CASES + WATCHDOG_CASES)
def test_cw01_contrast_wrapper(case, tmp_path, capsys):
    """CW-01, 15 cases against `FakeHost`. [order] the first `get` comes before the
    watchdog start, the state file read `captured` with the read flags at the watchdog start,
    and no `set` comes before it; with the colors arriving 5 s after the set call the child
    starts no earlier than 5 s + `HOLD_S` after it; [flags] the first `set` is
    (126 | 1, the read scheme) (`fWinIni`: CW-02);
    [restore_ok] child exit 0 → the last `set` is (126, the read scheme), exit 0, state
    `restored`, with a `RECORDED` key changed by the switch; the captured keys equal
    `COMPARED` | `RECORDED`; with the colors back 20 s after the restore call:
    exactly two `set` calls, exit 0, `differs` empty; `recorded_changed` names
    the recorded keys the switch changed, on stdout too, and with a host whose scheme name
    goes "" → `High Contrast Black` at the first switch and stays: exit 0, `differs` empty,
    `recorded_changed` holds `default_scheme`; a state-file write that raises
    `OSError` stops no restore: at the write of `restoring` → one stderr line,
    the last `set` is (126, the read scheme), exit 0, state `restored`; at the last write →
    one stderr line, exit 0, the file still reads `restoring`; at the last write with an
    item that differs → exit 3; [restore_child_fail] child exit
    1 → restore, exit 1; [restore_timeout] → `wait(600)`, one `kill`, restore, exit 5;
    [restore_interrupt] `KeyboardInterrupt` in the wait → restore, state `restored`, the
    interrupt leaves `wrap`; [already_on] (zero) flags 127 → exit 4, 0 `set`, no watchdog, no
    child; [state_unwritable] (zero) the state path is a folder → the same; [never_on] the
    host ignores the on bit → 30 s of host clock, restore, exit 6, no child; [verify_mismatch]
    (known-bad) `current_theme` differs after the switch → 3 `set` calls, the third no
    earlier than `RESTORE_WAIT_S` after the second, exit 3, stderr and
    `differs` name it, state not `restored`; [restore_mode] then `verify` → 3, 0 `set`, and
    with the item back `restore` → one `set` of the stored flags, exit 0, `restored`,
    `verify` → 0, each `verify` writing `recorded_changed` and leaving `status` and
    `differs`; [watchdog_started] timeout 600 → deadline 660, timeout 45 → 105.
    [watchdog_restores] state `captured` at the deadline → one `set` (126, "") no earlier
    than the deadline, state `restored`; [watchdog_noop] (zero) state `restored` → 0 `set`;
    [watchdog_defers] state `restoring`: marked `restored` 100 s past the deadline → 0 `set`;
    never marked → one `set`, no earlier than 150 s past the deadline."""
    cr = _module()
    assert (cr.SPI_GETHIGHCONTRAST, cr.SPI_SETHIGHCONTRAST, cr.HCF_HIGHCONTRASTON,
            cr.SPIF_SENDCHANGE) == (0x42, 0x43, 1, 2)
    assert (cr.ON_WAIT_S, cr.HOLD_S, cr.RESTORE_WAIT_S, cr.WATCHDOG_MARGIN_S,
            cr.DEFER_S) == (30, 2, 60, 60, 150)
    state = tmp_path / "contrast_state.json"
    on, off = (FLAGS | 1, ""), (FLAGS, "")
    compared = {"flags", "registry_flags", "current_theme", "wallpaper",
                "wallpaper_style", "apps_use_light_theme", "system_uses_light_theme",
                "accent_color", "sys_colors"}
    recorded = {"default_scheme", "high_contrast_scheme", "previous_high_contrast_scheme",
                "last_high_contrast_theme", "pre_high_contrast_scheme", "high_contrast_key"}
    assert set(cr.COMPARED) == compared and len(cr.COMPARED) == 9, cr.COMPARED
    assert set(cr.RECORDED) == recorded and len(cr.RECORDED) == 6, cr.RECORDED
    switched = ["high_contrast_key", "high_contrast_scheme"]  # what the fake's switch changes

    if case in WATCHDOG_CASES:
        host = FakeHost()
        deadline = 660
        if case == "watchdog_restores":
            _write_state(state, "captured", host)
            assert cr.watchdog(host, str(state), deadline) == 0
            assert [s[1:] for s in host.sets] == [off], host.sets
            assert host.sets[0][0] >= T0 + deadline, host.sets
            assert _status(state)["status"] == "restored"
        elif case == "watchdog_noop":
            _write_state(state, "restored", host)
            assert cr.watchdog(host, str(state), deadline) == 0
            assert host.sets == [] and host.t >= T0 + deadline, (host.sets, host.t)
        else:
            _write_state(state, "restoring", host)
            seen = []

            def mark(h):
                seen.append((h.t, len(h.sets)))
                if h.t >= T0 + deadline + 100 and _status(state)["status"] == "restoring":
                    _write_state(state, "restored", h)

            host.on_sleep = mark
            assert cr.watchdog(host, str(state), deadline) == 0
            assert host.sets == [], host.sets
            assert T0 + deadline + 100 <= host.t < T0 + deadline + cr.DEFER_S + 5, host.t
            late = FakeHost()
            _write_state(state, "restoring", late)
            late.on_sleep = lambda h: seen.append((h.t, len(h.sets)))
            assert cr.watchdog(late, str(state), deadline) == 0
            assert [s[1:] for s in late.sets] == [off], late.sets
            assert late.sets[0][0] >= T0 + deadline + cr.DEFER_S, late.sets
            assert all(count == 0 for t, count in seen if t < T0 + deadline + cr.DEFER_S)
            assert _status(state)["status"] == "restored"
        return

    if case in ("already_on", "state_unwritable"):
        host = FakeHost(flags=FLAGS | 1 if case == "already_on" else FLAGS)
        target = state if case == "already_on" else tmp_path
        assert cr.wrap(host, str(target), CHILD_ARGV, 600) == 4
        assert host.sets == [] and host.watchdogs == [] and host.children == [], host.log
        return

    if case == "watchdog_started":
        for timeout in (600, 45):
            host = FakeHost()
            assert cr.wrap(host, str(state), CHILD_ARGV, timeout) == 0
            assert [(p, d) for p, d, _s in host.watchdogs] == [
                (str(state), timeout + cr.WATCHDOG_MARGIN_S)], host.watchdogs
        return

    if case == "never_on":
        host = FakeHost(never_on=True)
        assert cr.wrap(host, str(state), CHILD_ARGV, 600) == 6
        assert host.children == [], host.log
        assert [s[1:] for s in host.sets] == [on, off], host.sets
        assert host.sets[1][0] >= T0 + cr.ON_WAIT_S, host.sets
        assert _status(state)["status"] == "restored"
        return

    if case in ("verify_mismatch", "restore_mode"):
        host = FakeHost(stuck="current_theme")
        assert cr.wrap(host, str(state), CHILD_ARGV, 600) == 3
        assert [s[1:] for s in host.sets] == [on, off, off], host.sets
        assert host.sets[2][0] >= host.sets[1][0] + cr.RESTORE_WAIT_S, host.sets
        saved = _status(state)
        assert saved["status"] != "restored" and saved["differs"] == ["current_theme"], saved
        assert saved["recorded_changed"] == switched, saved
        assert "current_theme" in capsys.readouterr().err
        if case == "restore_mode":
            fresh = FakeHost(flags=FLAGS | 1, stuck="current_theme")
            fresh.changed = True
            fresh.recorded = "hc2"
            fresh.scheme = "High Contrast #2"
            assert cr.verify(fresh, str(state)) == 3
            assert fresh.sets == [], fresh.sets
            after = _status(state)
            assert after == dict(saved, recorded_changed=["default_scheme"] + switched), after
            out = capsys.readouterr().out
            assert all(key in out for key in ["default_scheme"] + switched), out
            fresh.stuck = None
            assert cr.restore(fresh, str(state)) == 0
            assert [s[1:] for s in fresh.sets] == [off], fresh.sets
            assert _status(state)["status"] == "restored"
            assert cr.verify(fresh, str(state)) == 0
            assert len(fresh.sets) == 1, fresh.sets
            assert _status(state) == dict(after, status="restored", differs=[]), _status(state)
        return

    child = {"restore_child_fail": 1, "restore_timeout": "timeout",
             "restore_interrupt": "interrupt"}.get(case, 0)
    host = FakeHost(child=child, on_lag=5 if case == "order" else 0)
    if case == "restore_interrupt":
        with pytest.raises(KeyboardInterrupt):
            cr.wrap(host, str(state), CHILD_ARGV, 600)
    else:
        code = cr.wrap(host, str(state), CHILD_ARGV, 600)
        assert code == {"restore_child_fail": 1, "restore_timeout": 5}.get(case, 0), code
    assert [s[1:] for s in host.sets] == [on, off], host.sets
    assert _status(state)["status"] == "restored", _status(state)
    assert host.flags == FLAGS
    assert len(host.children) == 1 and host.children[0].argv == CHILD_ARGV, host.log
    assert host.children[0].waits == [600], host.children[0].waits
    assert host.children[0].kills == (1 if case == "restore_timeout" else 0)
    if case == "order":
        log = host.log
        assert log[0] == "get" and log.count("watchdog") == 1, log
        assert log.index("get") < log.index("watchdog") < log.index("set"), log
        assert log.index("set") < log.index("child") < log.index("child_wait"), log
        assert len(log) - 1 - log[::-1].index("set") > log.index("child_wait"), log
        at_start = host.watchdogs[0][2]
        assert at_start["status"] == "captured", at_start
        assert at_start["captured"]["flags"] == FLAGS, at_start
        assert at_start["captured"]["sys_colors"] == OFF_COLORS, at_start
        assert host.child_started[0] >= host.sets[0][0] + 5 + cr.HOLD_S, (
            host.child_started, host.sets)
    elif case == "flags":
        assert host.sets[0][1] == FLAGS | cr.HCF_HIGHCONTRASTON
        assert host.sets[0][2:] == ("",), host.sets
    elif case == "restore_ok":
        saved = _status(state)
        assert saved["differs"] == [] and saved["recorded_changed"] == switched, saved
        out = capsys.readouterr().out
        assert all(key in out for key in switched) and "default_scheme" not in out, out
        assert host.recorded == "High Contrast White"
        assert saved["captured"]["high_contrast_scheme"] == "High Contrast Black", saved
        assert set(saved["captured"]) == set(cr.COMPARED) | set(cr.RECORDED), saved
        slow = FakeHost(off_lag=20)
        assert cr.wrap(slow, str(state), CHILD_ARGV, 600) == 0
        assert [s[1:] for s in slow.sets] == [on, off], slow.sets
        assert _status(state) == dict(saved, status="restored", differs=[]), _status(state)
        named = FakeHost(scheme_at_switch="High Contrast Black")
        assert cr.wrap(named, str(state), CHILD_ARGV, 600) == 0
        assert [s[1:] for s in named.sets] == [on, off], named.sets
        assert named.scheme == "High Contrast Black" and named.flags == FLAGS
        kept = _status(state)
        assert kept["status"] == "restored" and kept["differs"] == [], kept
        assert kept["captured"]["default_scheme"] == "", kept
        assert kept["recorded_changed"] == ["default_scheme"] + switched, kept
        assert "default_scheme" in capsys.readouterr().out
        real = cr.host_state.write_state
        for fails_at, stuck, want_code, want_status in (
                (2, None, 0, "restored"), (3, None, 0, "restoring"),
                (3, "current_theme", 3, "restoring")):
            writes = []

            def write_state(path, content, writes=writes, fails_at=fails_at):
                writes.append(content["status"])
                if len(writes) == fails_at:
                    raise OSError(13, "Access is denied")
                return real(path, content)

            failing = FakeHost(stuck=stuck)
            cr.host_state.write_state = write_state
            try:
                code = cr.wrap(failing, str(state), CHILD_ARGV, 600)
            finally:
                cr.host_state.write_state = real
            assert code == want_code, (fails_at, stuck, code)
            assert writes[:2] == ["captured", "restoring"] and len(writes) == 3, writes
            assert [s[1:] for s in failing.sets] == [on] + [off] * (2 if stuck else 1), (
                fails_at, failing.sets)
            assert failing.flags == FLAGS, failing.flags
            assert _status(state)["status"] == want_status, (fails_at, _status(state))
            err = capsys.readouterr().err
            assert err.count("state file") == 1 and "Access is denied" in err, err


# ---- CW-02 ------------------------------------------------------------------------------------

SET_VALUE = 0x43
SCAN_ROOTS = ("variety", "scripts", "tests")
SET_OWNER = "scripts/qt/contrast_run.py"
SET_TEXT = re.compile(r"SystemParametersInfo\w*[^\n]*?(?:0x0*43\b|\b67\b|SETHIGHCONTRAST)")
SHELL_SUFFIXES = (".ps1", ".bat", ".cmd")


def _constants(tree):
    """Module-level and class-level `NAME = <int>` assignments of one file."""
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and type(node.value.value) is int:
            for target in node.targets:
                name = getattr(target, "id", getattr(target, "attr", None))
                if name:
                    found[name] = node.value.value
    return found


def _value(node, constants):
    """The integer an argument stands for: a literal, a name or attribute bound in the file,
    `SPI_SETHIGHCONTRAST` by name, an `a | b` of those, or a call's first argument
    (`UINT(0x43)`); None when unknown."""
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, (ast.Name, ast.Attribute)):
        name = node.id if isinstance(node, ast.Name) else node.attr
        if name == "SPI_SETHIGHCONTRAST":
            return SET_VALUE
        return constants.get(name)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left, right = _value(node.left, constants), _value(node.right, constants)
        return None if left is None or right is None else left | right
    if isinstance(node, ast.Call) and node.args:
        return _value(node.args[0], constants)
    return None


def set_sites(root):
    """`(file, line, fWinIni)` of every `SystemParametersInfoW` call under the three roots of
    `root` whose first argument is 0x43, and `(file, line, "text")` for a shell script line
    that names the call with the value."""
    sites = []
    for top in SCAN_ROOTS:
        for path in sorted((Path(root) / top).rglob("*")):
            if "__pycache__" in path.parts or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if path.suffix in SHELL_SUFFIXES:
                text = path.read_text(encoding="utf-8", errors="replace")
                sites += [(rel, number, "text") for number, line in
                          enumerate(text.splitlines(), 1) if SET_TEXT.search(line)]
            if path.suffix != ".py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            constants = _constants(tree)
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and node.args
                        and getattr(node.func, "attr", getattr(node.func, "id", None))
                        == "SystemParametersInfoW"
                        and _value(node.args[0], constants) == SET_VALUE):
                    win_ini = _value(node.args[3], constants) if len(node.args) > 3 else None
                    sites.append((rel, node.lineno, win_ini))
    return sites


def set_findings(root):
    """CW-02: a set site outside `contrast_run.py`, or one whose `fWinIni` is not 2."""
    return [site for site in set_sites(root) if site[0] != SET_OWNER or site[2] != 2]


def test_cw02_one_set_site(tmp_path):
    """CW-02. Controls first, in a planted tree: a call with the literal outside the
    wrapper (1 hit); the wrapper's call with `fWinIni` 2 → a site, no
    hit; the same call with `SPIF_UPDATEINIFILE | SPIF_SENDCHANGE` (3) → 1 hit; the same
    call with `fWinIni` a parameter the scan cannot resolve → 1 hit; a
    `SPI_GETHIGHCONTRAST` call and a `SPI_SETDESKWALLPAPER` call → no site; a `.ps1` line
    naming the call with 0x0043 → 1 hit. Then the clone: 0 findings, and
    `scripts/qt/contrast_run.py` holds every set site, at least one."""
    owner = tmp_path / SET_OWNER
    for folder in ("variety", "scripts/qt", "tests"):
        (tmp_path / folder).mkdir(parents=True)
    owner.write_text("SPI_SETHIGHCONTRAST = 0x0043\nSPIF_SENDCHANGE = 2\n"
                     "ok = user32.SystemParametersInfoW(SPI_SETHIGHCONTRAST, size, ref,"
                     " SPIF_SENDCHANGE)\n"
                     "user32.SystemParametersInfoW(0x0042, size, ref, 0)\n", encoding="utf-8")
    (tmp_path / "variety" / "wallpaper.py").write_text(
        "user32.SystemParametersInfoW(0x0014, 0, path, 3)\n", encoding="utf-8")
    assert set_sites(tmp_path) == [(SET_OWNER, 3, 2)]
    assert set_findings(tmp_path) == []
    (tmp_path / "tests" / "planted.py").write_text(
        "windll.user32.SystemParametersInfoW(0x43, n, byref(hc), 2)\n", encoding="utf-8")
    assert set_findings(tmp_path) == [("tests/planted.py", 1, 2)]
    (tmp_path / "tests" / "planted.py").unlink()
    owner.write_text(owner.read_text(encoding="utf-8")
                     + "SPIF_UPDATEINIFILE = 1\n"
                       "user32.SystemParametersInfoW(SPI_SETHIGHCONTRAST, size, ref,"
                       " SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)\n", encoding="utf-8")
    assert set_findings(tmp_path) == [(SET_OWNER, 6, 3)]
    handed = "\n".join(owner.read_text(encoding="utf-8").splitlines()[:4]) + "\n"
    owner.write_text(handed + "def set(flags, scheme, win_ini):\n"
                              "    user32.SystemParametersInfoW(SPI_SETHIGHCONTRAST, size, ref,"
                              " win_ini)\n", encoding="utf-8")
    assert set_findings(tmp_path) == [(SET_OWNER, 6, None)]
    owner.write_text("\n".join(owner.read_text(encoding="utf-8").splitlines()[:4]) + "\n",
                     encoding="utf-8")
    (tmp_path / "scripts" / "qt" / "switch.ps1").write_text(
        "[Win32]::SystemParametersInfo(0x0043, $size, [ref]$hc, 2)\n", encoding="utf-8")
    assert set_findings(tmp_path) == [("scripts/qt/switch.ps1", 1, "text")]
    findings = set_findings(CLONE)
    assert findings == [], findings
    sites = set_sites(CLONE)
    assert sites and {rel for rel, _line, _ini in sites} == {SET_OWNER}, sites
