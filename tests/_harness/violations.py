"""Harness violations and the process-wide violation log (TP-1.2 rules 1, 2).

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
    """A strict characterization subject field was read before it was set (TP-1.4)."""


class ThreadRuleViolation(HarnessViolation):
    """A UIPort or EngineFacade member was called off the Scheduler's owner thread (TP-2.1 rule 5)."""


class SchedulerMissing(HarnessViolation):
    """Work reached the session's guard scheduler: the test set no scheduler (TP-2.2b rule 8)."""


class LiveBlocked(HarnessViolation):
    """A registry write, desktop-changing process or SPI set outside a lifted live item (TP-4.0 rule 9)."""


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
