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

"""TA-10 [indirect], Discovery (v) and (iii) through imports:
the worker calls `touch`, bound by `from .helpers import touch`; `helpers.mark`, bound by
`from . import helpers`; and `self.loader.work()`, the method of a class bound by
`from .helpers import Loader`. The three live in `helpers.py`, and each calls a widget
method there. This file holds no hit. Never imported."""

from PySide6.QtCore import QRunnable

from . import helpers
from .helpers import Loader, touch


class Job(QRunnable):
    def __init__(self, label):
        super().__init__()
        self.label = label
        self.loader = Loader(label)

    def run(self):
        touch(self.label)
        helpers.mark(self.label)
        self.loader.work()
