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

"""TA-10 [override], module 2 of 2: the override reads a combo box. `currentIndex` is no
method of `QWidget`, `QAbstractItemModel`, `QAction`, `QLayout` or `QPixmap` themselves (it
comes from the full GUI name set). Never imported."""

from tests.checks.fixtures.qt_thread.override.base import Base


class Sub(Base):
    def __init__(self, box):
        self.box = box

    def check(self):
        return self.box.currentIndex() >= 0  # hit: self.box.currentIndex
