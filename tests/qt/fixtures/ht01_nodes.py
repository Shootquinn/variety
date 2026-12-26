"""Fixture file of HT-01 (TP-8.1; harness rule 22). Run by an inner pytest run only: the name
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
