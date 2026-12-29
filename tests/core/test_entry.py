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

"""MN-01, SP-01: the `python -m variety` entry and the script entry (PyPA
entry-points specification, `gui_scripts`)."""

import ast
import tomllib
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
MAIN = CLONE / "variety" / "__main__.py"
PYPROJECT = CLONE / "pyproject.toml"


def test_mn01_main_module():
    """MN-01: `variety/__main__.py` holds one `from variety.qt.app import main` and one `main()`
    call inside `if __name__ == "__main__"`; no other top-level statement (docstring allowed)."""
    assert MAIN.is_file(), "missing: %s" % MAIN
    body = ast.parse(MAIN.read_text(encoding="utf-8")).body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    assert len(body) == 2, ast.dump(ast.Module(body=body, type_ignores=[]))
    imp, guard = body
    assert isinstance(imp, ast.ImportFrom) and imp.module == "variety.qt.app", ast.dump(imp)
    assert [a.name for a in imp.names] == ["main"] and imp.names[0].asname is None
    assert isinstance(guard, ast.If), ast.dump(guard)
    t = guard.test
    assert (isinstance(t, ast.Compare) and isinstance(t.left, ast.Name)
            and t.left.id == "__name__" and isinstance(t.ops[0], ast.Eq)
            and isinstance(t.comparators[0], ast.Constant)
            and t.comparators[0].value == "__main__"), ast.dump(t)
    assert not guard.orelse and len(guard.body) == 1, ast.dump(guard)
    call = guard.body[0]
    assert (isinstance(call, ast.Expr) and isinstance(call.value, ast.Call)
            and isinstance(call.value.func, ast.Name) and call.value.func.id == "main"
            and not call.value.args and not call.value.keywords), ast.dump(call)


def test_sp01_gui_script():
    """SP-01: `project.gui-scripts.variety == "variety.qt.app:main"`; `project.scripts` holds
    no `variety`."""
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    assert project.get("gui-scripts", {}).get("variety") == "variety.qt.app:main", project
    assert "variety" not in project.get("scripts", {}), project.get("scripts")


def test_en01_main_reaches_qt_host(monkeypatch):
    """EN-01 [main] (`variety/__init__.py:62-66`): `variety.main()`
    calls `variety.qt.app.main` once with no argument, and a `SystemExit(7)` that function
    raises leaves `variety.main()` with code 7 (the real one ends in `sys.exit`,
    `variety/qt/app.py:66`). Both modules are stand-ins: no PySide6 import, and a
    `variety.gtk_main` stand-in records a call the entry must not make."""
    import sys
    import types

    import pytest

    import variety
    import variety.qt

    qt_calls, gtk_calls = [], []

    def qt_main(*args, **kwargs):
        qt_calls.append((args, kwargs))
        raise SystemExit(7)

    def gtk_main():
        gtk_calls.append(1)
        return 0

    app = types.ModuleType("variety.qt.app")
    app.main = qt_main
    gtk = types.ModuleType("variety.gtk_main")
    gtk.main = gtk_main
    monkeypatch.setitem(sys.modules, "variety.qt.app", app)
    monkeypatch.setattr(variety.qt, "app", app, raising=False)
    monkeypatch.setitem(sys.modules, "variety.gtk_main", gtk)
    monkeypatch.setattr(variety, "gtk_main", gtk, raising=False)
    with pytest.raises(SystemExit) as raised:
        variety.main()
    assert raised.value.code == 7
    assert qt_calls == [((), {})] and gtk_calls == [], (qt_calls, gtk_calls)
