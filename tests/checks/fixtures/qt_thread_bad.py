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

"""TA-10 [known_bad]: a `QRunnable` whose `run` calls a
widget method. Read as text by `scripts/checks/qt_thread_audit.py`; never imported. The line
that must be reported ends with a hit mark (`tests/checks/test_qt_thread_audit.py`)."""

from PySide6.QtCore import QRunnable


class Job(QRunnable):
    def __init__(self, label):
        super().__init__()
        self.label = label

    def run(self):
        self.label.setText("x")  # hit: self.label.setText
