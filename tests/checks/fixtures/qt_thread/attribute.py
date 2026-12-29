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

"""TA-10 [indirect], Discovery (iii): the worker calls `self.loader.work()`, the method of
a class of the same module, and that method calls a widget method. The method's line is the
hit. Never imported."""

from PySide6.QtCore import QRunnable


class Loader:
    def __init__(self, label):
        self.label = label

    def work(self):
        self.label.setText("x")  # hit: self.label.setText


class Job(QRunnable):
    def __init__(self, loader):
        super().__init__()
        self.loader = loader

    def run(self):
        self.loader.work()
