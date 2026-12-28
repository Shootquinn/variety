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

"""TA-10 [callable_arg] (audit discovery (iv)): the first argument of a `.list(` call is a
function of `variety/core/thumbs.py`, bare or inside `functools.partial`. A bound method and
a lambda are one hit each. Never imported."""

import functools

from variety.core import thumbs as core_thumbs


class Window:
    def read_rows(self):
        return []

    def bad_method(self, loader):
        loader.list(self.read_rows)  # hit: loader.list

    def bad_lambda(self, loader):
        loader.list(lambda: [])  # hit: loader.list

    def good(self, loader, folder):
        loader.list(functools.partial(core_thumbs.list_downloads, folder))
