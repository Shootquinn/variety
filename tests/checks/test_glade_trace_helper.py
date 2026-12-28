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

"""GT-01: the Glade trace helper: each Glade widget has a Qt widget of a mapped class or a
waiver.

Interface: `tests/_harness/glade_trace.py`, no PySide6 import.
- `trace(entries, widgets, waivers, names=None) -> (missing, extra, wrong_class)`.
  `entries`: manifest entries (`id`, `class`; a hand row of kind `repeated` also carries
  `kind` and stands for one widget per name in `names[id]`, each named by its `pattern` with
  `<name>` replaced; a `repeated` entry whose id is no key of `names` raises `ValueError`
  naming the id; an entry with `tab_label` true needs no widget).
  `widgets`: sidecar-shaped dicts (`objectName`, `class`; the `widgets`
  list `scripts/qt/capture_screens.py` `sidecar_widgets` writes); a widget with an empty
  `objectName` is no element. `waivers`: the ids of `tests/qt/glade_waivers.csv`.
  `missing`: sorted ids of entries with no widget and no waiver; `extra`: sorted
  `objectName`s with no entry and no waiver; `wrong_class`: sorted `(id, Gtk class, Qt
  class)` where the Qt class is not in `A7[Gtk class]`.
- `A7`: the one copy of the substitution table, Gtk class → tuple of Qt classes.
- `SIGNALS`: Gtk signal → Qt signal (`"clicked(bool)"`), or a dict by Qt class for `changed`.
- `NON_WIDGET`: the Gtk classes that need no widget (`GtkListStore`, `GtkSizeGroup`,
  `GtkTreeSelection`, `GtkTreeViewColumn`, `GtkCellRenderer*` (by prefix), `GtkAdjustment`,
  `GtkTextBuffer`, `GtkBox`, `GtkGrid`, `GtkAlignment`, `GtkFileFilter`). Every class of the
  committed manifest and hand file is a key of `A7` or one of these.
"""

import ast
import json
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
HELPER = CLONE / "tests" / "_harness" / "glade_trace.py"
MANIFEST = CLONE / "tests" / "qt" / "glade_manifest.json"
HAND = CLONE / "tests" / "qt" / "glade_manifest_hand.json"

ENTRIES = [
    {"file": "Fixture.ui", "line": 5, "id": "enable", "class": "GtkSwitch"},
    {"file": "Fixture.ui", "line": 9, "id": "name", "class": "GtkEntry"},
    {"file": "Fixture.ui", "line": 14, "id": "btn_ok", "class": "GtkButton"},
    {"file": "Fixture.ui", "line": 20, "id": "store", "class": "GtkListStore"},  # needs no widget
    {"file": "Fixture.ui", "line": 26, "id": "page_label", "class": "GtkLabel",
     "tab_label": True},  # a notebook tab label: no widget
]
WIDGETS = [
    {"objectName": "enable", "class": "QCheckBox"},
    {"objectName": "name", "class": "QLineEdit"},
    {"objectName": "btn_ok", "class": "QPushButton"},
    {"objectName": "", "class": "QWidget"},  # a Qt-internal child: no element
]
REPEATED = {"id": "filter_<name>", "kind": "repeated", "pattern": "filter_<name>",
            "class": "GtkCheckButton", "count_source": "options.filters",
            "source": "variety/PreferencesVarietyDialog.py:303-317"}


def _helper():
    from tests._harness import glade_trace

    return glade_trace


def _filters(*names):
    return [{"objectName": "filter_%s" % n, "class": "QCheckBox"} for n in names]


@pytest.mark.parametrize("case", ["forward", "reverse", "waived", "a7", "repeated"])
def test_gt01_trace(case):
    """GT-01, fixture manifest of 5 entries (3 widgets, a `GtkListStore` and a `tab_label`
    entry with no widget). Zero first: the three widgets → three empty lists.
    [forward] the `name` widget removed → `missing` names
    it. [reverse] a widget `rogue` with no entry and no waiver → `extra` names it. [waived]
    the same with `rogue` waived → empty. [a7] `GtkSwitch` against `QCheckBox` passes, against
    `QPushButton` → `wrong_class`; the module holds `A7`, `SIGNALS` and no PySide6 import;
    every class of the committed manifest entries and hand rows is a key of `A7` or a
    `NON_WIDGET` class (`GtkCellRenderer` by prefix), and `GtkFileFilter` is one.
    [repeated] one `repeated` entry with three names: three widgets → empty; two → `missing`
    names the third; four → `extra` names the fourth; no `names`, or `names` without the
    entry's id → `ValueError` whose text holds `filter_<name>`."""
    trace = _helper().trace
    assert trace(ENTRIES, WIDGETS, set()) == ([], [], [])
    rogue = WIDGETS + [{"objectName": "rogue", "class": "QPushButton"}]
    if case == "forward":
        widgets = [w for w in WIDGETS if w["objectName"] != "name"]
        assert trace(ENTRIES, widgets, set()) == (["name"], [], [])
    elif case == "reverse":
        assert trace(ENTRIES, rogue, set()) == ([], ["rogue"], [])
    elif case == "waived":
        assert trace(ENTRIES, rogue, {"rogue"}) == ([], [], [])
        widgets = [w for w in WIDGETS if w["objectName"] != "name"]
        assert trace(ENTRIES, widgets, {"name"}) == ([], [], [])
    elif case == "a7":
        helper = _helper()
        swapped = [dict(w, **{"class": "QPushButton"}) if w["objectName"] == "enable" else w
                   for w in WIDGETS]
        assert trace(ENTRIES, swapped, set()) == ([], [], [("enable", "GtkSwitch",
                                                              "QPushButton")])
        assert "QCheckBox" in helper.A7["GtkSwitch"], helper.A7.get("GtkSwitch")
        assert "GtkListStore" in helper.NON_WIDGET
        assert helper.SIGNALS["clicked"] == "clicked(bool)", helper.SIGNALS.get("clicked")
        assert helper.SIGNALS["toggled"] == "toggled(bool)"
        assert helper.SIGNALS["value-changed"] == "valueChanged(int)"
        assert isinstance(helper.SIGNALS["changed"], dict), helper.SIGNALS.get("changed")
        tree = ast.parse(HELPER.read_text(encoding="utf-8"))
        imported = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
                    for a in n.names]
        imported += [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        assert not [m for m in imported if m.split(".")[0] == "PySide6"], imported
        assert "GtkFileFilter" in helper.NON_WIDGET
        classes = {e["class"] for e in json.loads(MANIFEST.read_text(encoding="utf-8"))["entries"]}
        classes |= {r["class"] for r in json.loads(HAND.read_text(encoding="utf-8"))["rows"]}
        unknown = sorted(c for c in classes if c not in helper.A7 and c not in helper.NON_WIDGET
                         and not c.startswith("GtkCellRenderer"))
        assert unknown == [], unknown
    else:
        entries = ENTRIES + [REPEATED]
        names = {"filter_<name>": ["keep", "gray", "blur"]}
        three = WIDGETS + _filters("keep", "gray", "blur")
        assert trace(entries, three, set(), names) == ([], [], [])
        two = WIDGETS + _filters("keep", "gray")
        assert trace(entries, two, set(), names) == (["filter_blur"], [], [])
        four = WIDGETS + _filters("keep", "gray", "blur", "sepia")
        assert trace(entries, four, set(), names) == ([], ["filter_sepia"], [])
        with pytest.raises(ValueError, match="filter_<name>"):
            trace(entries, WIDGETS, set())
        with pytest.raises(ValueError, match="filter_<name>"):
            trace(entries, WIDGETS, set(), {})
