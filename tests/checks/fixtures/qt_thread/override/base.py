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

"""TA-10 [override], module 1 of 2: a `threading.Thread` target calls `self.check()`. The
subclass of `sub.py` overrides `check`. The target also calls `self._gather()`, a base method
whose body is `raise NotImplementedError`: it is a worker function (a subclass that does
not override it runs the base body on the thread). Never imported."""

import threading


class Base:
    def begin(self):
        threading.Thread(target=self._check_all).start()

    def _check_all(self):
        self._gather()
        return self.check()

    def check(self):
        return True

    def _gather(self):
        raise NotImplementedError()
