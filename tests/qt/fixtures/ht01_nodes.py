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

"""Fixture file of HT-01 (widget teardown). Run by an inner pytest run only: the name
matches no `python_files` pattern, so a session collects it only when its path is given.

Three nodes. Each builds a `build_prefs` rig (Preferences dialog built) on a
`ManualScheduler` and leaves it open. Node 1 prints `HT01 base <n>`, the count of
`QApplication.allWidgets()` before it built anything; nodes 2 and 3 assert the count before
they build equals that base. `QT_TEARDOWN` is the flag the autouse teardown of
`tests/qt/conftest.py` reads from the node's module: False (set here when the environment
holds `HT01_TEARDOWN_OFF=1`) leaves the node's widgets alone.
"""

import os

import pytest

QT_TEARDOWN = os.environ.get("HT01_TEARDOWN_OFF") != "1"
BASE = []


@pytest.mark.parametrize("node", [1, 2, 3])
def test_ht01_node(node, tmp_path):
    from PySide6.QtWidgets import QApplication

    from tests.qt import _builder
    from variety.core.scheduler import ManualScheduler

    count = len(QApplication.allWidgets())
    if node == 1:
        BASE.append(count)
        print("HT01 base %d" % count)
    assert count == BASE[0], "node %d starts with %d widgets, node 1 with %d" % (
        node, count, BASE[0])
    rig = _builder.build_prefs(tmp_path / "profile", scheduler=ManualScheduler())
    assert rig.prefs is not None and len(QApplication.allWidgets()) > count + 100
