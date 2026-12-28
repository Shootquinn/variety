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

"""QC-01: the Qt test platform (offscreen platform and the `qt` marker of `tests/qt/`).

[offscreen] inside a `qt` item the platform is `offscreen`. [marker] a pytester inner run of a
copy of `tests/qt/conftest.py` with one unmarked test in its directory: `-m "not qt"`
deselects it, `-m qt` runs it.
"""

from pathlib import Path

HERE = Path(__file__).resolve().parent

_INNER = '''
def test_inner():
    assert True
'''


def test_qc01_offscreen(request):
    """QC-01 [offscreen]: `QGuiApplication.platformName() == "offscreen"` in a `qt` item."""
    from PySide6.QtGui import QGuiApplication

    assert request.node.get_closest_marker("qt") is not None
    assert QGuiApplication.platformName() == "offscreen", QGuiApplication.platformName()


def test_qc01_marker(pytester):
    """QC-01 [marker]: the copied conftest marks its directory's items `qt` by directory."""
    conftest = (HERE / "conftest.py").read_text(encoding="utf-8")
    pytester.makeini("[pytest]\nmarkers =\n    qt: needs a Qt application (offscreen)\n")
    sub = pytester.mkpydir("qtdir")
    (sub / "conftest.py").write_text(conftest, encoding="utf-8")
    (sub / "test_inner.py").write_text(_INNER, encoding="utf-8")
    r = pytester.runpytest_subprocess("-m", "not qt", "-p", "no:cacheprovider")
    r.assert_outcomes(passed=0)
    assert "1 deselected" in r.stdout.str(), r.stdout.str()
    r = pytester.runpytest_subprocess("-m", "qt", "-p", "no:cacheprovider")
    r.assert_outcomes(passed=1)


# ---- HT-01: teardown of the `tests/qt` builder ---------------------------------------------------
# Interface:
# - `_builder.build` and `_builder.build_prefs` record each `Shell` they return; an autouse
#   fixture of `tests/qt/conftest.py` runs after each node: `Shell.close()` on each recorded
#   shell, `close()` and `deleteLater()` on every top-level widget the node left, one
#   `sendPostedEvents(None, DeferredDelete)`. A module that holds `QT_TEARDOWN = False` is
#   left alone (the control of [per_node]).
# - `pytest_sessionfinish` prints `qt widgets alive at session end: <n>` and writes `<n>` to
#   the file `--qt-widget-count <path>` names.
# The inner runs are `python -m pytest tests/qt/fixtures/ht01_nodes.py` from the clone, with
# `--basetemp` under this node's `tmp_path`.

HT01_NODES = "tests/qt/fixtures/ht01_nodes.py"
HT01_LINE = "qt widgets alive at session end: "
# The fixture file starts with 0 widgets and holds 225 after one rig (`HT01 base 0`).
HT01_BOUND = 0


def _ht01_run(tmp_path, tag, *args, off=False):
    import os
    import subprocess
    import sys

    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("HT01_TEARDOWN_OFF", None)
    if off:
        env["HT01_TEARDOWN_OFF"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "pytest", HT01_NODES, "-p", "no:cacheprovider", "-rA", "-s",
         "--basetemp", str(tmp_path / tag), *args],
        cwd=str(HERE.parents[1]), capture_output=True, text=True, encoding="utf-8",
        errors="replace", env=env, timeout=120)


def _ht01_base(stdout):
    found = [line.split()[-1] for line in stdout.splitlines() if "HT01 base " in line]
    assert len(found) == 1, stdout[-2000:]
    return int(found[0])


def test_ht01_per_node(tmp_path):
    """HT-01 [per_node]. The three nodes of `ht01_nodes.py` each build a
    Preferences rig and leave it open: the inner run passes 3, so nodes 2 and 3 started
    with the widget count node 1 started with. Control: with `HT01_TEARDOWN_OFF=1` (the
    module's `QT_TEARDOWN` False) the same run fails nodes 2 and 3 and exits 1."""
    r = _ht01_run(tmp_path, "on")
    assert r.returncode == 0 and " 3 passed" in r.stdout, (r.returncode, r.stdout[-3000:])
    assert _ht01_base(r.stdout) >= 0
    r = _ht01_run(tmp_path, "off", off=True)
    assert r.returncode == 1, (r.returncode, r.stdout[-3000:])
    assert " 2 failed" in r.stdout and " 1 passed" in r.stdout, r.stdout[-3000:]
    assert r.stdout.count("widgets, node 1 with") >= 2, r.stdout[-3000:]


def test_ht01_session_line(tmp_path):
    """HT-01 [session_line]. The inner run prints `qt widgets alive at session
    end: <n>` once and writes `<n>` to the `--qt-widget-count` file; `<n>` equals the
    count node 1 started with and is at most `HT01_BOUND`."""
    count_file = tmp_path / "count.txt"
    r = _ht01_run(tmp_path, "line", "--qt-widget-count", str(count_file))
    assert r.returncode == 0, (r.returncode, r.stdout[-3000:], r.stderr[-2000:])
    lines = [line for line in r.stdout.splitlines() if HT01_LINE in line]
    assert len(lines) == 1, r.stdout[-3000:]
    printed = int(lines[0].split(HT01_LINE)[1].split()[0])
    assert count_file.read_text(encoding="utf-8").strip() == str(printed)
    assert printed == _ht01_base(r.stdout), (printed, r.stdout[-1500:])
    assert printed <= HT01_BOUND, printed
