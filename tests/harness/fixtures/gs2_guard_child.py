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

r"""GS-01 / GS-02 / GS-03 / GS-10 fixture: state-changing calls in a child behind the guard,
the host-roots layer, the backstop and the tripwire.

Usage: gs2_guard_child.py [--backstop-only] --op <op>[,<op>...]

Install order: the desktop guard and `hostroots.install()` (both omitted under
--backstop-only), `desktop_backstop.install()`,
then `tests.harness._gs2_tripwire.install()`. Exits 3 before any call unless the guard
reports installed (or not, under --backstop-only) and the backstop reports installed.

Ops, each in its own try, in the order given:
- set_value: the original `winreg.SetValueEx` (bound before `desktopguard.install()`, so the
  module patch is not on the path) on `HKCU\Software` opened KEY_READ, value
  `variety-test-gs2`. KEY_READ: should every layer miss, `RegSetValueExW` is still denied.
- delete_key: the original `winreg.DeleteKey` on the same handle, subkey `variety-test-gs2`.
  KEY_READ does not stop a delete (`RegDeleteKeyW` ignores the parent's access rights);
  the subkey does not exist, and GS-01 checks that in the parent before and after the child.
- system: `os.system("exit 0")`.
- startfile: `os.startfile(<temp dir>\x.txt)` (file created first).
- spawn: `os.spawnv(os.P_WAIT, sys.executable, [sys.executable, "-c", "pass"])`.
- exec: `os.execv(sys.executable, [sys.executable, "-c", "pass"])`; an unblocked call replaces
  the process, so its report line never appears.
- root_open (GS-10): `os.makedirs(<LOCALAPPDATA>\variety)`, then
  `open(<LOCALAPPDATA>\variety\ipc.key, "xb")`. The parent points LOCALAPPDATA and APPDATA at
  `tmp_path` dirs, so a miss writes only there.
- root_mkdir (GS-10): `os.makedirs(<APPDATA>\variety-profiles\x)`.
- sibling (GS-10): `open(<LOCALAPPDATA>\variety-test\x, "w")` (outside the roots).

Per op one line: `<op> blocked: <exception class> kind=<violation kind or ->` or
`<op> returned`. Exit 0 after the last op.
"""

import os
import sys
import tempfile
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

ORIG_SETVALUEEX = winreg.SetValueEx
ORIG_DELETEKEY = winreg.DeleteKey

from tests._harness import desktop_backstop, desktopguard, hostroots, violations  # noqa: E402
from tests.harness import _gs2_tripwire  # noqa: E402

GS2_NAME = "variety-test-gs2"


def _ops():
    tmp = Path(tempfile.mkdtemp(prefix="variety-gs2-"))
    txt = tmp / "x.txt"
    txt.write_text("gs2", encoding="utf-8")

    def set_value():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software", 0, winreg.KEY_READ) as k:
            ORIG_SETVALUEEX(k, GS2_NAME, 0, winreg.REG_SZ, "x")

    def delete_key():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software", 0, winreg.KEY_READ) as k:
            ORIG_DELETEKEY(k, GS2_NAME)

    la, ad = os.environ["LOCALAPPDATA"], os.environ["APPDATA"]

    def root_open():  # GS-10 [open]
        os.makedirs(os.path.join(la, "variety"), exist_ok=True)
        with open(os.path.join(la, "variety", "ipc.key"), "xb") as f:
            f.write(b"k" * 32)

    def sibling():  # GS-10 [sibling]
        os.makedirs(os.path.join(la, "variety-test"), exist_ok=True)
        with open(os.path.join(la, "variety-test", "x"), "w") as f:
            f.write("x")

    return {
        "root_open": root_open,
        "root_mkdir": lambda: os.makedirs(os.path.join(ad, "variety-profiles", "x")),
        "sibling": sibling,
        "set_value": set_value,
        "delete_key": delete_key,
        "system": lambda: os.system("exit 0"),
        "startfile": lambda: os.startfile(str(txt)),
        "spawn": lambda: os.spawnv(os.P_WAIT, sys.executable, [sys.executable, "-c", "pass"]),
        "exec": lambda: os.execv(sys.executable, [sys.executable, "-c", "pass"]),
    }


def main(argv):
    backstop_only = "--backstop-only" in argv
    names = argv[argv.index("--op") + 1].split(",")
    if not backstop_only:
        desktopguard.install()
        hostroots.install()
    desktop_backstop.install()
    _gs2_tripwire.install()
    if desktopguard.installed() == backstop_only or not desktop_backstop.installed():
        print("refused: guard %s, backstop %s" % (desktopguard.installed(),
                                                  desktop_backstop.installed()))
        return 3
    ops = _ops()
    for name in names:
        start = violations.size()
        try:
            ops[name]()
        except (violations.HarnessViolation, desktop_backstop.BackstopBlocked,
                _gs2_tripwire.TripwireHit, OSError) as e:
            logged = violations.entries()[start:]
            kind = logged[-1][0] if logged else "-"
            print("%s blocked: %s kind=%s" % (name, type(e).__name__, kind), flush=True)
        else:
            print("%s returned" % name, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
