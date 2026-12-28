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

"""The IPC handler thread on `QtScheduler` (`variety/host.py` `make_ipc_handler`): the
handler posts each command to the GUI thread."""

import threading

from tests.qt._util import spin


class _FakeEngine:
    def __init__(self, scheduler):
        self.scheduler = scheduler
        self.dispatched = []

    def query(self, argv):
        return ""

    def dispatch(self, argv, initial_run):
        self.dispatched.append((list(argv), threading.get_ident()))


def test_n101_handler_posts_to_gui_thread():
    """Handler called from a `threading.Thread` with `["--next"]` returns before
    dispatch runs; `engine.dispatch` then runs once on the GUI thread."""
    from variety import host
    from variety.qt.scheduler import QtScheduler

    s = QtScheduler()
    s.start()
    try:
        engine = _FakeEngine(s)
        handler = host.make_ipc_handler(engine)
        seen = {}

        def body():
            seen["reply"] = handler(["--next"])
            seen["at_return"] = list(engine.dispatched)

        t = threading.Thread(target=body)
        t.start()
        t.join(5)
        assert seen.get("reply") == "" and seen.get("at_return") == [], seen
        assert spin(lambda: engine.dispatched), "dispatch did not run within 2 s"
        assert engine.dispatched == [(["--next"], threading.get_ident())], engine.dispatched
    finally:
        s.stop(1)
