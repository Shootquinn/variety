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

r"""ULG-01: the Windows UI language for the frozen catalogs, `variety_lib/uilang.py`.

Interface:
- `variety_lib.uilang.apply(environ=os.environ, ui_langid=None)`: when none of `LANGUAGE`,
  `LC_ALL`, `LC_MESSAGES`, `LANG` is set in `environ` (set = non-empty, as `gettext` reads
  them) and `locale.windows_locale` maps the id to a name, `environ["LANGUAGE"]` is set to
  that name; else `environ` is unchanged. `ui_langid=None` reads `GetUserDefaultUILanguage()`
  (Kernel32). It never raises.
- `packaging/windows/entry_gui.py` and `entry_cli.py` call `variety_lib.uilang.apply` at module
  level before their `from variety.qt.app import main`.
"""

import ast
import importlib
import locale
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
ENTRIES = (CLONE / "packaging" / "windows" / "entry_gui.py",
           CLONE / "packaging" / "windows" / "entry_cli.py")


def _uilang():
    return importlib.import_module("variety_lib.uilang")


def test_ulg01_maps():
    """[maps] env without the four variables, `ui_langid=0x0407` → `LANGUAGE == "de_DE"`, other
    keys unchanged."""
    env = {"PATH": r"C:\x", "TEMP": r"C:\t"}
    _uilang().apply(env, ui_langid=0x0407)
    assert env == {"PATH": r"C:\x", "TEMP": r"C:\t", "LANGUAGE": "de_DE"}, env


def test_ulg01_kept():
    """[kept] env with `LANG` set → env unchanged."""
    env = {"LANG": "fr_FR.UTF-8", "PATH": r"C:\x"}
    before = dict(env)
    _uilang().apply(env, ui_langid=0x0407)
    assert env == before, env


def test_ulg01_unknown():
    """[unknown] `ui_langid=0x7FFF` (not in `locale.windows_locale`) → env unchanged, no
    exception."""
    assert 0x7FFF not in locale.windows_locale
    env = {"PATH": r"C:\x"}
    _uilang().apply(env, ui_langid=0x7FFF)
    assert env == {"PATH": r"C:\x"}, env


def _resolves_to_apply(func, aliases):
    """True when the call target is `variety_lib.uilang.apply` under the module's imports."""
    if isinstance(func, ast.Attribute) and func.attr == "apply":
        base = func.value
        if isinstance(base, ast.Name):
            return aliases.get(base.id) == "variety_lib.uilang"
        if isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name):
            return aliases.get(base.value.id) == "variety_lib" and base.attr == "uilang"
    if isinstance(func, ast.Name):
        return aliases.get(func.id) == "variety_lib.uilang.apply"
    return False


def test_ulg01_entry_order():
    """[entry_order] each entry script (ast, module-level statements) calls
    `variety_lib.uilang.apply` before its `variety.qt.app` import."""
    for path in ENTRIES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        aliases = {}
        call_at = import_at = None
        for i, node in enumerate(tree.body):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname:
                        aliases[a.asname] = a.name
                    else:
                        top = a.name.split(".", 1)[0]
                        aliases[top] = top
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                if node.module == "variety.qt.app" and import_at is None:
                    import_at = i
                for a in node.names:
                    aliases[a.asname or a.name] = node.module + "." + a.name
            elif (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                  and call_at is None and _resolves_to_apply(node.value.func, aliases)):
                call_at = i
        assert import_at is not None, "%s: no variety.qt.app import" % path.name
        assert call_at is not None and call_at < import_at, (path.name, call_at, import_at)
