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

"""PO-01: the upstream option list (`variety/PreferencesVarietyDialog.py` `apply`
`:956-1139` at `07dab4c`).

Interface this suite fixes: `tests/qt/upstream_pref_options.txt`,
UTF-8, one row a line, `option attr | tab | Glade id(s)`, sorted by attr; lines that start
with `#` and empty lines are no rows. `tab` is the notebook page id of the manifest
(`general_tab_box` ... `donate_box`). `Glade id(s)` is a comma-separated list of ids, each a
`PreferencesVarietyDialog.ui` entry of `tests/qt/glade_manifest.json` or a hand row of
`tests/qt/glade_manifest_hand.json`. `autostart` is no row (it is written through
`update_autostart`, `:1155-1164`).
"""

import ast
import json
from pathlib import Path

import pytest

from tests._harness import upstream_text

CLONE = Path(__file__).resolve().parents[2]
OPTIONS = CLONE / "tests" / "qt" / "upstream_pref_options.txt"
MANIFEST = CLONE / "tests" / "qt" / "glade_manifest.json"
HAND = CLONE / "tests" / "qt" / "glade_manifest_hand.json"
PREFS = "variety/PreferencesVarietyDialog.py"   # read at the upstream tag
ROWS = 57


def rows(path=OPTIONS):
    """`(attr, tab, [ids])` per row."""
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = [f.strip() for f in line.split("|")]
        assert len(fields) == 3, line
        out.append((fields[0], fields[1], [i.strip() for i in fields[2].split(",") if i.strip()]))
    return out


def option_attrs(path=PREFS):
    """The `X` of every `self.options.X = ...` (also augmented) in the dialog module, read
    through `upstream_text` (upstream files are read at the tag)."""
    found = set()
    for node in ast.walk(ast.parse(upstream_text.text(path))):
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else [])
        for t in targets:
            if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Attribute)
                    and t.value.attr == "options" and isinstance(t.value.value, ast.Name)
                    and t.value.value.id == "self"):
                found.add(t.attr)
    return found


def unresolved(listed, tabs):
    """`(attr, reason...)` for each row with no id, and for each id of a row whose tab in
    `tabs` (id → page id) is not the row's tab. A blank tab field names the row's attr."""
    bad = []
    for attr, tab, ids in listed:
        if not ids:
            bad.append((attr, "no id"))
        bad += [(attr, i, tabs.get(i, "unresolved")) for i in ids if not tab or tabs.get(i) != tab]
    return bad


def missing_rows(path=OPTIONS):
    """Option attrs of the dialog with no row in the file, sorted."""
    return sorted(option_attrs() - {attr for attr, _tab, _ids in rows(path)})


@pytest.mark.parametrize("case", ["count", "ast_equal", "ids_resolve", "missing_row"])
def test_po01_option_list(case, tmp_path):
    """PO-01 [count] 57 rows, sorted by attr, no attr twice, no `autostart` row; [ast_equal]
    the attr column equals the AST set of `self.options.X =` targets (57); [ids_resolve]
    every row holds at least one Glade id, every id is a Preferences entry of the manifest or
    a hand id, and the row's tab equals the tab of each id; control (known-bad): a copy of
    the list with the tab field of `clock_font` blanked → the check names that attr and no
    other; [missing_row] (known-bad) a copy with one row removed → `missing_rows` names the
    attr; the committed file → none."""
    listed = rows()
    attrs = [attr for attr, _tab, _ids in listed]
    if case == "count":
        assert len(listed) == ROWS, len(listed)
        assert attrs == sorted(attrs) and len(set(attrs)) == len(attrs), attrs
        assert "autostart" not in attrs
    elif case == "ast_equal":
        want = option_attrs()
        assert len(want) == ROWS, sorted(want)
        assert set(attrs) == want, sorted(set(attrs) ^ want)
    elif case == "ids_resolve":
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        hand = json.loads(HAND.read_text(encoding="utf-8"))
        tabs = {e["id"]: (e["tab"] or {}).get("id") for e in manifest["entries"]
                if e["file"] == "PreferencesVarietyDialog.ui"}
        tabs.update({r["id"]: (r.get("tab") or {}).get("id") for r in hand["rows"]})
        assert unresolved(listed, tabs) == []
        lines = OPTIONS.read_text(encoding="utf-8").splitlines(keepends=True)
        victim = next(i for i, line in enumerate(lines) if line.startswith("clock_font"))
        fields = lines[victim].rstrip("\r\n").split("|")
        lines[victim] = "|".join([fields[0], " ", fields[2]]) + "\n"
        copy = tmp_path / "upstream_pref_options.txt"
        copy.write_text("".join(lines), encoding="utf-8")
        named = {bad[0] for bad in unresolved(rows(copy), tabs)}
        assert named == {"clock_font"}, named
    else:
        assert missing_rows() == []
        lines = OPTIONS.read_text(encoding="utf-8").splitlines(keepends=True)
        victim = next(i for i, line in enumerate(lines) if line.startswith("clock_font"))
        copy = tmp_path / "upstream_pref_options.txt"
        copy.write_text("".join(lines[:victim] + lines[victim + 1:]), encoding="utf-8")
        assert missing_rows(copy) == [lines[victim].split("|")[0].strip()]
