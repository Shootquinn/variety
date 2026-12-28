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

"""The session's guard scheduler (SH-04).

`install()` makes `GuardScheduler()` the current scheduler
(`variety.core.scheduler.set_current`). Every method logs a violation of kind
`scheduler` and raises `SchedulerMissing` (a HarnessViolation, so upstream's
`except Exception` cannot swallow it, and the phase wrappers fail the test
even when a bare `except:` does). A test that needs a scheduler sets one
through monkeypatch (core fixture `scheduler`; adapter `sync_timers` /
`dispatch`), which restores the guard at teardown.
"""

from tests._harness.violations import SchedulerMissing, raise_violation
from variety.core import scheduler as _scheduler_module


class GuardScheduler:
    """Scheduler stand-in that fails every use."""

    def _missing(self, what):
        raise_violation("scheduler", SchedulerMissing,
                        "SchedulerMissing: %s with no scheduler set for this test"
                        " (set one through monkeypatch)" % what)

    def call_soon(self, fn, *args):
        self._missing("call_soon(%r)" % (fn,))

    def call_later(self, delay_ms, fn, *args):
        self._missing("call_later(%r, %r)" % (delay_ms, fn))

    def cancel(self, handle):
        self._missing("cancel(%r)" % (handle,))

    def owner_thread(self):
        self._missing("owner_thread()")


def install():
    """Make a GuardScheduler current; return it."""
    guard = GuardScheduler()
    _scheduler_module.set_current(guard)
    return guard
