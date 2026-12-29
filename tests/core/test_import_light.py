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

"""IL-01..IL-03: `import variety` is light. The dbus/gi bootstrap check of
`variety/gtk_main.py` is retired with that file, which is removed.

IL-01, IL-02 and IL-03 [submodule_first] run in a fresh `py -I` interpreter
with the clone root on `sys.path` and no conftest, so the gi stub is absent
unless the child installs it.
"""

import json
import logging
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]


def _child(code, timeout=120):
    prog = "import sys\nsys.path.insert(0, %r)\n%s" % (str(CLONE), code)
    r = subprocess.run([sys.executable, "-I", "-c", prog], cwd=str(CLONE),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    return r


def _last_json(r):
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    assert lines, "no result line (exit %d):\n%s%s" % (r.returncode, r.stdout, r.stderr)
    return json.loads(lines[-1])


def test_il01_import_variety_without_stub():
    """IL-01: `import variety` without the stub exits 0; gi, dbus, cairo not loaded."""
    r = _child("import json\nimport variety\n"
               "print(json.dumps({m: m in sys.modules for m in ('gi', 'dbus', 'cairo')}))")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _last_json(r) == {"gi": False, "dbus": False, "cairo": False}


def test_il02_entry_point_intact_and_lazy():
    """IL-02: `variety.main` callable; `variety.gtk_main` not imported by `import variety`;
    the pyproject script entry is `variety = "variety.qt.app:main"` under `gui-scripts`
    (moved from `variety:main`; SP-01)."""
    r = _child("import json\nimport variety\n"
               "print(json.dumps({'callable': callable(getattr(variety, 'main', None)),"
               " 'gtk_main': 'variety.gtk_main' in sys.modules}))")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _last_json(r) == {"callable": True, "gtk_main": False}
    with open(CLONE / "pyproject.toml", "rb") as f:
        scripts = tomllib.load(f)["project"].get("gui-scripts", {})
    assert scripts.get("variety") == "variety.qt.app:main"


_SUBMODULE_FIRST = """
import json, logging
import variety.Options
print(json.dumps({"cls": type(logging.getLogger("variety")).__name__}))
"""


@pytest.mark.parametrize("mode", ["in_process", "submodule_first"])
def test_il03_logger_class_is_safelogger(mode):
    """IL-03: SafeLogger is the logger class after `import variety` and when a submodule is imported first."""
    if mode == "in_process":
        import variety  # noqa: F401
        assert logging.getLoggerClass().__name__ == "SafeLogger"
        return
    r = _child(_SUBMODULE_FIRST)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _last_json(r) == {"cls": "SafeLogger"}
