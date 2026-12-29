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

"""RT-01..RT-04: every scheduling site outside the exempt list runs through the Scheduler.

Checker: `scripts/checks/no_gobject_scheduling.py [paths...]`. With no paths it
scans the production tree (`variety/`, `jumble/`, `variety_lib/`) and also
checks that every exempt-list entry still exists. It reports, by AST, calls
`<R>.<a>(` with `R` in {`GObject`, `GLib`} and `a` in {`timeout_add`,
`timeout_add_seconds`, `idle_add`}; `Gdk.<a>(` with `a` in
{`threads_add_idle`, `threads_add_timeout`, `threads_add_timeout_seconds`};
`Util.add_mainloop_task(`; and the decorator `@on_gtk`. The
receiver must be the bare name; aliased imports are not matched (accepted limit). Output: one `hit: <path>:<line> <spelling>` per hit, one
`exempt_missing: <entry>` per exempt entry absent from the tree, then
`scanned: <n> files` and `<n> hits`. Exit 0 only with 0 hits and 0
`exempt_missing`. `--list-exempt` prints the exempt literal
(`file: <path>`, `def: <path>::<name>`, `class: <path>::<name>`).

Fixtures: tests/checks/fixtures/scheduling/ (not `test_*`; parsed, never imported).
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "no_gobject_scheduling.py"
FIXTURES = CLONE / "tests" / "checks" / "fixtures" / "scheduling"

# RT-04: the exempt list; the five GTK entries left with their removed files.
EXEMPT = {
    "def: variety/Util.py::add_mainloop_task",
    "def: variety/Util.py::on_gtk",
}


def _run(*args):
    r = subprocess.run([sys.executable, str(CHECKER), *map(str, args)], cwd=str(CLONE),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120)
    assert re.search(r"^\d+ hits$", r.stdout, re.M) or "--list-exempt" in args, \
        "checker did not run (exit %d):\n%s%s" % (r.returncode, r.stdout, r.stderr)
    return r


def _lines(r, rule):
    return [ln for ln in r.stdout.splitlines() if ln.startswith(rule + ":")]


def test_rt01_production_tree_routed():
    """RT-01 (zero): 0 hits over the production tree outside the exempt list."""
    r = _run()
    scanned = re.search(r"^scanned: (\d+) files$", r.stdout, re.M)
    assert scanned and int(scanned.group(1)) > 0, r.stdout
    assert _lines(r, "hit") == [], r.stdout
    assert r.returncode == 0, r.stdout


@pytest.mark.parametrize("fixture, spelling", [
    ("bad_gobject_timeout_add.py", "GObject.timeout_add("),
    ("bad_gobject_idle_add.py", "GObject.idle_add("),
    ("bad_glib_timeout_add.py", "GLib.timeout_add("),
    ("bad_gdk_threads_add_idle.py", "Gdk.threads_add_idle("),
    ("bad_util_add_mainloop_task.py", "Util.add_mainloop_task("),
    ("bad_on_gtk.py", "@on_gtk"),
    ("bad_glib_idle_add.py", "GLib.idle_add("),
    ("bad_glib_timeout_add_seconds.py", "GLib.timeout_add_seconds("),
])
def test_rt02_known_bad_spelling(fixture, spelling):
    """RT-02 (known-bad): each scheduling spelling in a fixture file → exactly 1 hit naming it."""
    r = _run(FIXTURES / fixture)
    hits = _lines(r, "hit")
    assert len(hits) == 1, r.stdout
    assert hits[0].endswith(" " + spelling), hits
    assert fixture in hits[0], hits
    assert r.returncode == 1, r.stdout


def test_rt03_zero_fixture():
    """RT-03 (zero): a file scheduling through `scheduler.call_later`/`call_soon` → 0 hits, exit 0."""
    r = _run(FIXTURES / "zero_scheduler_call_later.py")
    assert _lines(r, "hit") == [], r.stdout
    assert re.search(r"^scanned: 1 files$", r.stdout, re.M), r.stdout
    assert r.returncode == 0, r.stdout


def test_rt04_exempt_list_literal_and_present():
    """RT-04: the exempt list equals the `EXEMPT` literal, and every listed file/def/class exists."""
    listed = {ln.strip() for ln in _run("--list-exempt").stdout.splitlines() if ln.strip()}
    assert listed == EXEMPT, sorted(listed ^ EXEMPT)
    r = _run()
    assert _lines(r, "exempt_missing") == [], r.stdout
