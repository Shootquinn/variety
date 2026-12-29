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

r"""Contrast wrapper: one child command under the stored Windows contrast theme, with the
prior state captured first and restored after. A named run after its notice. This file
holds the one `SPI_SETHIGHCONTRAST` call (CW-02).

Usage: contrast_run.py --state FILE --timeout S -- <child command>
       contrast_run.py --restore FILE | --verify FILE | --watchdog FILE --deadline S

`wrap(host, state_path, child_argv, timeout_s)`:
1. reads `SPI_GETHIGHCONTRAST`; contrast already on → 4, nothing set;
2. writes the state file `{"status": "captured", "captured": <host.capture()>, "differs":
   [], "recorded_changed": []}` and reads it back equal; a file that cannot be written → 4,
   nothing set;
3. starts the detached watchdog with deadline `timeout_s + WATCHDOG_MARGIN_S`;
4. sets `flags | HCF_HIGHCONTRASTON` with the scheme as read. `fWinIni` is `SPIF_SENDCHANGE`
   alone, so the change is not written to the user profile;
5. waits up to `ON_WAIT_S` for `SPI_GETHIGHCONTRAST` to read on and for the system colors to
   differ from the captured ones and hold still for `HOLD_S`; else 6 after the restore, and
   no child;
6. runs the child for at most `timeout_s`; past it the child is killed and the code is 5;
7. in a `finally` block: marks the state file `restoring`, sets the captured flags, waits up
   to `RESTORE_WAIT_S` for every `COMPARED` item to equal its captured value, restores once
   more on a mismatch, then marks the file `restored`, or writes `differs` and returns 3.
It returns the child's exit code unless 3, 4, 5 or 6 applies. A `KeyboardInterrupt` in the
child wait leaves `wrap` after the restore.

`restore(host, state_path)` is step 7 from a fresh process; `verify(host, state_path)`
compares and sets nothing (0 or 3). Both write `recorded_changed` to the state file, the
sorted `RECORDED` keys whose value is not the captured one, and print one line that names
them; no exit code depends on it (Windows stores the scheme name at a
switch, and a set call with the captured name leaves it).
`watchdog(host, state_path, deadline_s)` waits
`deadline_s`, then reads the state file: `restored` → 0, no call; `restoring` → it waits up to
`DEFER_S` for `restored`, then restores; anything else → it restores at once.

The host object has `get`, `set(flags, default_scheme)`, `capture`, `start_watchdog`,
`start_child`, `now` and `sleep`; `Host` is the real one, built in `main` alone, and every
wait goes through `host.now()` and `host.sleep()`. The reads, the state file and the
comparison are `scripts/qt/host_state.py`. No Qt import; no Win32 call at import time.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve()
if str(SCRIPT.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPT.parent))

import host_state  # noqa: E402
from host_state import COMPARED, RECORDED, SPI_GETHIGHCONTRAST  # noqa: E402,F401

SPI_SETHIGHCONTRAST = 0x0043
HCF_HIGHCONTRASTON = 0x00000001
SPIF_SENDCHANGE = 2
ON_WAIT_S = 30
HOLD_S = 2
RESTORE_WAIT_S = 60
WATCHDOG_MARGIN_S = 60
DEFER_S = 150
POLL_S = 0.5
WATCHDOG_STEP_S = 5


def _say(text, error=False):
    print("contrast_run: %s" % text, file=sys.stderr if error else sys.stdout, flush=True)


def _wait_on(host, before):
    """Item 5 of `wrap`: True once contrast reads on and the system colors, changed from
    `before`, have held still for `HOLD_S`; False after `ON_WAIT_S`."""
    start = host.now()
    colors, since = None, None
    while True:
        if host.get()["flags"] & HCF_HIGHCONTRASTON:
            now = host.capture()["sys_colors"]
            if now == before:
                colors = None
            elif now != colors:
                colors, since = now, host.now()
            elif host.now() - since >= HOLD_S:
                _say("on after %.1f s" % (host.now() - start))
                return True
        if host.now() - start >= ON_WAIT_S:
            return False
        host.sleep(POLL_S)


def _recorded_changed(captured, now):
    """The sorted `RECORDED` keys whose value in `now` is not the captured one; one stdout
    line names them."""
    changed = host_state.differs(captured, now, RECORDED)
    _say("recorded, not compared: %s" % (", ".join(changed) if changed else "no change"))
    return changed


def _mark(state_path, state):
    """Write the state file from `restore`. An `OSError` is one stderr line and nothing
    more: a file that cannot be written stops no set call and changes
    no exit code."""
    try:
        host_state.write_state(state_path, state)
    except OSError as e:
        _say("state file not written with status %r: %s: %s" % (
            state["status"], type(e).__name__, e), error=True)


def restore(host, state_path):
    """Item 7 of `wrap`. 0 with the file marked `restored`, or 3 with `differs` written.
    The exit code reads `differs` alone; a state-file write that fails is reported by `_mark`."""
    state = host_state.read_state(state_path)
    captured = state["captured"]
    state["status"] = "restoring"
    _mark(state_path, state)
    start, differs, now = host.now(), [], {}
    for attempt in (1, 2):
        host.set(captured["flags"], captured["default_scheme"])
        end = host.now() + RESTORE_WAIT_S
        while True:
            now = host.capture()
            differs = host_state.differs(captured, now)
            if not differs or host.now() >= end:
                break
            host.sleep(POLL_S)
        if not differs:
            _say("restored after %.1f s, %d set call(s)" % (host.now() - start, attempt))
            break
    state["differs"] = differs
    state["recorded_changed"] = _recorded_changed(captured, now)
    if not differs:
        state["status"] = "restored"
    _mark(state_path, state)
    if differs:
        _say("not restored after two set calls: %s" % ", ".join(differs), error=True)
        return 3
    return 0


def verify(host, state_path):
    """0 when every `COMPARED` item equals its captured value, else 3. Sets nothing; writes
    `recorded_changed` alone to the state file."""
    state, now = host_state.read_state(state_path), host.capture()
    state["recorded_changed"] = _recorded_changed(state["captured"], now)
    host_state.write_state(state_path, state)
    differs = host_state.differs(state["captured"], now, COMPARED)
    if differs:
        _say("differs from the captured state: %s" % ", ".join(differs), error=True)
        return 3
    _say("every compared item equals the captured state")
    return 0


def wrap(host, state_path, child_argv, timeout_s):
    read = host.get()
    if read["flags"] & HCF_HIGHCONTRASTON:
        _say("contrast is already on; nothing set", error=True)
        return 4
    state = {"status": "captured", "captured": host.capture(), "differs": [],
             "recorded_changed": []}
    try:
        host_state.write_state(state_path, state)
    except OSError as e:
        _say("state file: %s; nothing set" % e, error=True)
        return 4
    host.start_watchdog(state_path, timeout_s + WATCHDOG_MARGIN_S)
    code = 0
    try:
        host.set(read["flags"] | HCF_HIGHCONTRASTON, read["default_scheme"])
        if not _wait_on(host, state["captured"]["sys_colors"]):
            _say("contrast not on within %d s; child not started" % ON_WAIT_S, error=True)
            code = 6
        else:
            child = host.start_child(child_argv)
            try:
                code = child.wait(timeout_s)
            except subprocess.TimeoutExpired:
                child.kill()
                _say("child killed after %s s" % timeout_s, error=True)
                code = 5
    finally:
        restored = restore(host, state_path)
    return 3 if restored else code


def watchdog(host, state_path, deadline_s):
    end = host.now() + deadline_s
    while host.now() < end:
        host.sleep(min(WATCHDOG_STEP_S, end - host.now()))
    status = host_state.read_state(state_path)["status"]
    if status == "restored":
        return 0
    if status == "restoring":
        end = host.now() + DEFER_S
        while host.now() < end:
            host.sleep(min(WATCHDOG_STEP_S, end - host.now()))
            if host_state.read_state(state_path)["status"] == "restored":
                return 0
    _say("watchdog: state %r at the deadline; restoring" % status)
    return restore(host, state_path)


class Host:
    """The real host. `set` is the one `SPI_SETHIGHCONTRAST` site."""

    def get(self):
        return host_state.read_high_contrast()

    def set(self, flags, default_scheme):
        import ctypes

        user32 = host_state.user32()
        hc = host_state.high_contrast_struct()()
        hc.cbSize = ctypes.sizeof(hc)
        hc.dwFlags = flags
        hc.lpszDefaultScheme = default_scheme
        if not user32.SystemParametersInfoW(SPI_SETHIGHCONTRAST, hc.cbSize, ctypes.byref(hc),
                                            SPIF_SENDCHANGE):
            raise OSError(None, "SPI_SETHIGHCONTRAST failed", None, ctypes.get_last_error())

    def capture(self):
        return host_state.capture()

    def start_watchdog(self, state_path, deadline_s):
        """A detached process that outlives this one; its output goes to
        `<state file>.watchdog.log`."""
        argv = [sys.executable, str(SCRIPT), "--watchdog", str(state_path), "--deadline",
                str(deadline_s)]
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        with open(str(state_path) + ".watchdog.log", "w", encoding="utf-8") as log:
            try:
                subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB)
            except OSError:  # the job of this process allows no breakaway
                subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=flags)

    def start_child(self, argv):
        return subprocess.Popen(argv)

    def now(self):
        return time.monotonic()

    def sleep(self, seconds):
        time.sleep(seconds)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run a command under the contrast theme.")
    parser.add_argument("--state")
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--restore")
    parser.add_argument("--verify")
    parser.add_argument("--watchdog")
    parser.add_argument("--deadline", type=float)
    parser.add_argument("child", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    child = args.child[1:] if args.child[:1] == ["--"] else args.child
    modes = [name for name in ("state", "restore", "verify", "watchdog")
             if getattr(args, name) is not None]
    if len(modes) != 1:
        parser.error("give one of --state, --restore, --verify, --watchdog")
    if args.restore is not None:
        return restore(Host(), args.restore)
    if args.verify is not None:
        return verify(Host(), args.verify)
    if args.watchdog is not None:
        if args.deadline is None:
            parser.error("--watchdog needs --deadline")
        _say("watchdog: deadline in %s s" % args.deadline)
        return watchdog(Host(), args.watchdog, args.deadline)
    if args.timeout is None or not child:
        parser.error("--state needs --timeout and a child command after --")
    return wrap(Host(), args.state, child, args.timeout)


if __name__ == "__main__":
    sys.exit(main())
