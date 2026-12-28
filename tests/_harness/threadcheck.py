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

"""Thread-rule fakes.

`ThreadCheckingUIPort(scheduler)`: a UIPort with every protocol member. A
call on the scheduler's owner thread is recorded in `calls` as
`(name, args, kwargs)` and returns `returns.get(name)` (default None). A call
off the owner thread logs and raises `ThreadRuleViolation` (kind `thread`)
before recording, so upstream code that swallows it still fails its test.

`thread_checked(obj, scheduler, *, any_thread=())`: a proxy for an
EngineFacade (or any object). A callable public attribute is wrapped and
checked at call time; a non-callable public attribute is checked at access
time. Names in `any_thread` (`variety.core.facade.ANY_THREAD` for the engine)
pass from any thread.

A harness module: `tests/core/conftest.py` exposes both as fixtures, and
`_subject.py` `ui` rebinds to `ThreadCheckingUIPort`.
"""

import functools
import threading
import typing

from tests._harness import violations
from tests._harness.violations import ThreadRuleViolation
from variety.core.ui_port import UIPort

__all__ = ["ThreadCheckingUIPort", "thread_checked", "check_owner"]


def check_owner(scheduler, what):
    """Raise ThreadRuleViolation (logged, kind `thread`) unless on the owner thread."""
    me = threading.get_ident()
    owner = scheduler.owner_thread()
    if me != owner:
        violations.raise_violation(
            "thread", ThreadRuleViolation,
            "%s called on thread %s (%s); scheduler owner is %s"
            % (what, me, threading.current_thread().name, owner))


def _member(name):
    def call(self, *args, **kwargs):
        check_owner(self._scheduler, "UIPort.%s" % name)
        self.calls.append((name, args, kwargs))
        return self.returns.get(name)

    call.__name__ = call.__qualname__ = name
    call.__doc__ = getattr(UIPort, name).__doc__
    return call


class ThreadCheckingUIPort:
    """Recording UIPort that enforces the threading rule."""

    def __init__(self, scheduler):
        self._scheduler = scheduler
        self.calls = []
        self.returns = {}

    def names(self):
        """Member names called so far, in order."""
        return [c[0] for c in self.calls]


for _name in sorted(typing.get_protocol_members(UIPort)):
    setattr(ThreadCheckingUIPort, _name, _member(_name))
del _name


class _ThreadChecked:
    __slots__ = ("_obj", "_scheduler", "_label", "_any_thread")

    def __init__(self, obj, scheduler, any_thread=()):
        object.__setattr__(self, "_obj", obj)
        object.__setattr__(self, "_scheduler", scheduler)
        object.__setattr__(self, "_label", type(obj).__name__)
        object.__setattr__(self, "_any_thread", frozenset(any_thread))

    def __getattr__(self, name):
        value = getattr(self._obj, name)
        if name.startswith("_") or name in self._any_thread:
            return value
        what = "%s.%s" % (self._label, name)
        if callable(value):
            scheduler = self._scheduler

            @functools.wraps(value)
            def checked(*args, **kwargs):
                check_owner(scheduler, what)
                return value(*args, **kwargs)

            return checked
        check_owner(self._scheduler, what)
        return value

    def __setattr__(self, name, value):
        if not name.startswith("_"):
            check_owner(self._scheduler, "%s.%s =" % (self._label, name))
        setattr(self._obj, name, value)

    def __repr__(self):
        return "<thread_checked %r>" % (self._obj,)


def thread_checked(obj, scheduler, *, any_thread=()):
    """Proxy `obj`; its public members other than `any_thread` may be used only on
    `scheduler`'s owner thread."""
    return _ThreadChecked(obj, scheduler, any_thread)
