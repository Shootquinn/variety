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

"""TA-10 [thread_kinds]: the three ways a function reaches a thread. `f` is a
`threading.Thread` target, `work` the first argument of a pool `start`, `Reader.run` the
`run` of a `QThread` subclass. All three are found; 0 hits. Never imported."""

import threading

from PySide6.QtCore import QThread


def f():
    return 1


def work():
    return 2


class Reader(QThread):
    def run(self):
        return 3


def begin(pool):
    threading.Thread(target=f).start()
    pool.start(work)
    Reader().start()
