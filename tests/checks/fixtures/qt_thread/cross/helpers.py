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

"""TA-10 [indirect], Discovery (v) and (iii) through imports: the helpers `cross/job.py`
calls from its worker. Each marked line is a hit. Never imported."""


def touch(label):
    label.setText("x")  # hit: label.setText


def mark(label):
    label.setText("y")  # hit: label.setText


class Loader:
    def __init__(self, label):
        self.label = label

    def work(self):
        self.label.setText("z")  # hit: self.label.setText
