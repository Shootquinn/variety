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

r"""Child-process bootstrap: network hook, backstops and the live lift check for children.

Usage: child.py [--net-report <json>] (-m <module> | -c <code> | <script>) [args...]

The one bootstrap for every child process that runs a host or a backend member. Run as
`sys.executable <clone>\tests\_harness\child.py ...`; the clone root is put first on
`sys.path` (works under `-I` too). In this order:
1. Network hook (`sys.addaudithook` on `socket.getaddrinfo` / `socket.connect`): a non-loopback
   lookup or connect is recorded as `[event, host]`, writes `child: network blocked: <event>
   <host>` to stderr and raises `GuardBlocked` (an OSError) before it runs. With
   `--net-report <json>` the report `{"events": [...]}` is written at start and rewritten on
   each event (a force-exit kill skips `finally`; the `run_guarded.py` contract).
   Loopback and host None pass (`_host`, `_loopback` from `tests/core/fixtures/net_backstop.py`).
2. `net_backstop.install()`, then `hostroots.install()` (writes under the host's
   Variety roots blocked). Neither is lifted.
3. `desktop_backstop.install()`, unless the lift check passes: the variable
   `VARIETY_TEST_LIFT=<file>|<token>` names an existing file whose content equals the token.
   The plugin issues it to a `live_windows` item under `--run-live` and deletes the file at
   the item's teardown end. A value that fails the check writes `child: lift refused:
   <reason>` (`malformed value`, `token file missing`, `token mismatch`) and the child runs
   armed.
4. `QT_QPA_PLATFORM=offscreen` in the child's environment, lifted or not (GS-11):
   no child shows a Qt window on the desktop, whatever the parent's value.
5. The target: `runpy.run_module(<module>, run_name="__main__", alter_sys=True)`,
   `runpy.run_path(<script>, run_name="__main__")` or `exec` of `<code>` as `__main__`, with
   `sys.argv = [<module, script or "-c">, *args]`.
Exit code: the target's `SystemExit` code (None → 0); an uncaught exception prints its
traceback and exits 1.
"""

import hmac
import json
import os
import runpy
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
if str(CLONE) not in sys.path:
    sys.path.insert(0, str(CLONE))

from tests._harness import desktop_backstop, hostroots  # noqa: E402
from tests.core.fixtures import net_backstop  # noqa: E402

LIFT_ENV = "VARIETY_TEST_LIFT"
NET_EVENTS = ("socket.getaddrinfo", "socket.connect")
USAGE = "usage: child.py [--net-report <json>] (-m <module> | -c <code> | <script>) [args...]"


class GuardBlocked(OSError):
    """A non-loopback lookup or connect in a child.py child."""


def lift_check(value):
    """(True, None) when the value names an existing token file holding its token, else
    (False, reason). None or empty → (False, None): no lift asked."""
    if not value:
        return False, None
    path, sep, token = value.rpartition("|")
    if not sep or not path or not token:
        return False, "malformed value"
    if not os.path.isfile(path):
        return False, "token file missing"
    try:
        with open(path, encoding="ascii") as f:
            content = f.read()
    except (OSError, UnicodeDecodeError):
        return False, "token file missing"
    if not hmac.compare_digest(content.encode("ascii", "replace"),
                               token.encode("ascii", "replace")):
        return False, "token mismatch"
    return True, None


def _install_network(report):
    events = []

    def write():
        if report:
            with open(report, "w", encoding="utf-8") as f:
                json.dump({"events": events}, f)

    def hook(event, args):
        if event not in NET_EVENTS:
            return
        host = net_backstop._host(event, args)
        if net_backstop._loopback(host):
            return
        events.append([event, host])
        write()
        sys.stderr.write("child: network blocked: %s %s\n" % (event, host))
        sys.stderr.flush()
        raise GuardBlocked("child: %s %r blocked" % (event, host))

    write()
    sys.addaudithook(hook)
    net_backstop.install()


def _parse(argv):
    report = None
    if argv[:1] == ["--net-report"]:
        if len(argv) < 2:
            return None
        report, argv = argv[1], argv[2:]
    if not argv:
        return None
    if argv[0] in ("-m", "-c"):
        if len(argv) < 2:
            return None
        return report, argv[0], argv[1], argv[2:]
    return report, "script", argv[0], argv[1:]


def main(argv):
    parsed = _parse(argv)
    if parsed is None:
        print(USAGE, file=sys.stderr)
        return 2
    report, mode, target, args = parsed
    _install_network(report)
    hostroots.install()
    lifted, reason = lift_check(os.environ.get(LIFT_ENV))
    if reason:
        sys.stderr.write("child: lift refused: %s\n" % reason)
        sys.stderr.flush()
    if not lifted:
        desktop_backstop.install()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    try:
        if mode == "-m":
            sys.argv = [target, *args]
            runpy.run_module(target, run_name="__main__", alter_sys=True)
        elif mode == "-c":
            sys.argv = ["-c", *args]
            exec(compile(target, "<string>", "exec"), {"__name__": "__main__"})  # noqa: S102
        else:
            sys.argv = [target, *args]
            runpy.run_path(target, run_name="__main__")
    except SystemExit as e:
        if e.code is None:
            return 0
        return e.code if isinstance(e.code, int) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
