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

"""Harness violations and the process-wide violation log (network and subject guards).

Violations derive from BaseException: upstream wraps gi calls in
`except Exception` and bare `except:` (Util.py:517, :585, :849;
ResizingDisplayModesPlugin.py:49; VarietyWindow.py:2565). An Exception
subclass would be swallowed and the fallback recorded as upstream behavior.
Bare `except:` still catches BaseException, so every violation is also logged
when raised, and the plugin's call wrapper fails any test whose log is not
empty at the end of its call phase.
"""

import threading

KINDS = ("network", "subject", "thread", "scheduler", "live", "process")

_lock = threading.Lock()
_log = []  # list of (kind, detail)


class HarnessViolation(BaseException):
    """Base of every harness violation. Not an Exception on purpose."""


class NetworkBlocked(HarnessViolation):
    """A non-loopback connection or DNS lookup was attempted."""


class SubjectFieldMissing(HarnessViolation):
    """A strict characterization subject field was read before it was set."""


class ThreadRuleViolation(HarnessViolation):
    """A UIPort or EngineFacade member was called off the Scheduler's owner thread."""


class SchedulerMissing(HarnessViolation):
    """Work reached the session's guard scheduler: the test set no scheduler."""


class LiveBlocked(HarnessViolation):
    """A registry write, desktop-changing process or SPI set outside a lifted live item."""


def record(kind, detail):
    if kind not in KINDS:
        raise ValueError("unknown violation kind %r" % (kind,))
    with _lock:
        _log.append((kind, str(detail)))


def raise_violation(kind, cls, detail):
    """Log, then raise `cls(detail)`."""
    record(kind, detail)
    raise cls(detail)


def entries():
    with _lock:
        return list(_log)


def clear():
    with _lock:
        _log.clear()


def consume(kind, start):
    """Remove entries of `kind` logged at index >= start; return them."""
    with _lock:
        head, tail = _log[:start], _log[start:]
        taken = [e for e in tail if e[0] == kind]
        _log[:] = head + [e for e in tail if e[0] != kind]
        return taken


def size():
    with _lock:
        return len(_log)
