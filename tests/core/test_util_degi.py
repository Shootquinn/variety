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

"""UG-01..UG-06: `variety/Util.py` without gi.

UG-01 reads `Util.py` by AST, function bodies included. UG-02 is its
known-bad: the same checker on a planted source under `tmp_path`. UG-06 runs
`import variety.Util` in a fresh `py -I` interpreter with the clone root on
`sys.path` and no conftest, so the gi stub is absent.
"""

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
UTIL = CLONE / "variety" / "Util.py"


def gi_imports(source, filename="<src>"):
    """Line numbers of every `import gi...` / `from gi... import` anywhere in `source`."""
    hits = []
    for node in ast.walk(ast.parse(source, filename)):
        if isinstance(node, ast.Import):
            if any(a.name == "gi" or a.name.startswith("gi.") for a in node.names):
                hits.append(node.lineno)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level == 0 and (mod == "gi" or mod.startswith("gi.")):
                hits.append(node.lineno)
    return hits


def test_ug01_util_gi_free():
    """UG-01: no gi import in `variety/Util.py`, function bodies included."""
    assert gi_imports(UTIL.read_text(encoding="utf-8"), str(UTIL)) == []


def test_ug02_checker_fires(tmp_path):
    """UG-02 (known-bad): a planted `from gi.repository import Gdk` inside a function is found."""
    planted = tmp_path / "planted_util.py"
    planted.write_text("import os\n\n\ndef f():\n    from gi.repository import Gdk\n"
                       "    return Gdk\n", encoding="utf-8")
    assert gi_imports(planted.read_text(encoding="utf-8"), str(planted)) == [5]


def test_ug03_pictures_folder():
    """UG-03: `get_xdg_pictures_folder()` == `get_platform().known_folders()["pictures"]`."""
    from variety.platform import get_platform
    from variety.Util import Util
    assert Util.get_xdg_pictures_folder() == get_platform().known_folders()["pictures"]


def test_ug04_icon_name():
    """UG-04: `get_file_icon_name` → "folder" for any path."""
    from variety.Util import Util
    assert [Util.get_file_icon_name(p) for p in ("/xxx/yyy/zzz", "~", "~/Pictures")] == [
        "folder"] * 3


def test_ug05_pkexec_guarded(monkeypatch):
    """UG-05: on win32 `superuser_exec` raises PlatformUnsupported; `subprocess.check_call` never runs."""
    import variety.Util as util_module
    from variety.platform import PlatformUnsupported
    calls = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(util_module.subprocess, "check_call", lambda *a, **k: calls.append(a))
    with pytest.raises(PlatformUnsupported):
        util_module.Util.superuser_exec("cp", "a", "b")
    assert calls == []


def test_ug06_import_without_stub():
    """UG-06: `import variety.Util` in `py -I` without the stub exits 0; gi not loaded."""
    prog = ("import sys, json\nsys.path.insert(0, %r)\nimport variety.Util\n"
            "print(json.dumps({'gi': 'gi' in sys.modules}))" % str(CLONE))
    r = subprocess.run([sys.executable, "-I", "-c", prog], cwd=str(CLONE), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    assert lines and json.loads(lines[-1]) == {"gi": False}, r.stdout
