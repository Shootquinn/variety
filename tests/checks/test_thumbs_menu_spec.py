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

"""TC-00: the thumbnail context menu spec against upstream
(`variety/ThumbsManager.py:76-275`).

`tests/qt/thumbs_menu_spec.json` is written from upstream by hand. This node reads
`variety/ThumbsManager.py` as text and by AST; nothing here imports it or a Qt module. The
text comes through `tests/_harness/upstream_text.py`: the file at the tag
`characterization-dr2`.
"""

import ast
import json
from pathlib import Path

import pytest

from tests._harness import upstream_text

CLONE = Path(__file__).resolve().parents[2]
SPEC = CLONE / "tests" / "qt" / "thumbs_menu_spec.json"
UPSTREAM = "variety/ThumbsManager.py"
NOT_LABELS = {"Could not set EXIF rating"}  # the notification text of `:240`
LOOP_LINE = {"SIZES": "str(size)", "LIMITS": "str(limit)", "STARS": '"\\u2605" * rating'}


def _upstream_text():
    return upstream_text.text(UPSTREAM)


def _class(tree):
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ThumbsManager")


def _assigned(cls, name):
    return next(n.value for n in cls.body if isinstance(n, ast.Assign)
                and n.targets[0].id == name)


def _gettext_strings(node):
    """The `(string, line)` of each `_("...")` call under `node`."""
    return [(n.args[0].value, n.lineno) for n in ast.walk(node)
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_"
            and n.args and isinstance(n.args[0], ast.Constant)]


def _upstream_labels(tree):
    """The label set upstream builds: the `_()` strings of `create_menu` and
    `create_rating_menu`, the names of `POSITION_NAMES`, `str()` of each of `SIZES` and
    `LIMITS`, and the star rows of `range(5, 0, -1)`."""
    cls = _class(tree)
    functions = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
    labels = set()
    for name in ("create_menu", "create_rating_menu"):
        labels |= {text for text, _line in _gettext_strings(functions[name])}
    labels -= NOT_LABELS
    labels |= {text for text, _line in _gettext_strings(_assigned(cls, "POSITION_NAMES"))}
    names = {"range": range, "UNLIMITED": ast.literal_eval(_assigned(cls, "UNLIMITED"))}
    for name in ("SIZES", "LIMITS"):
        code = compile(ast.Expression(_assigned(cls, name)), UPSTREAM, "eval")
        labels |= {str(value) for value in eval(code, {"__builtins__": {}}, names)}  # noqa: S307
    labels |= {"★" * rating for rating in range(5, 0, -1)}
    return labels


def test_tc00_menu_spec_names_upstream():
    """TC-00. `source_lines` is the file's line count. Each entry's `source` line holds its
    label string (`&` as upstream's `_`); a loop entry's line holds the loop's item
    expression; a separator's line appends a `SeparatorMenuItem`; the `basename` entry's
    line reads `os.path.basename(file)`; each origin label is on its line. The sources of
    the top-level entries rise in spec order. The spec's label set equals the set upstream
    builds, read by AST; `create_menu` holds two `str()` loops (`SIZES`, `LIMITS`), the
    position loop reads `POSITION_NAMES` and the rating loop multiplies the star. The helper
    names its tag when a path is not in it."""
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    text = _upstream_text()
    lines = text.splitlines()
    with pytest.raises(LookupError, match=upstream_text.TAG):
        upstream_text.text("variety/no_such_module_of_the_tag.py")
    assert spec["source_file"] == UPSTREAM
    assert spec["source_lines"] == len(lines), len(lines)
    wrong = []
    for e in spec["entries"]:
        line = lines[e["source"] - 1]
        if e["kind"] == "separator":
            holds = "SeparatorMenuItem" in line and e["label"] == "" and e["id"] is None
        elif e.get("dynamic") == "basename":
            holds = "os.path.basename(file)" in line and e["label"] is None
        elif e.get("dynamic") == "origin":
            holds = "Gtk.MenuItem(label)" in line and e["when"] == "metadata"
        elif e.get("loop") in LOOP_LINE:
            holds = LOOP_LINE[e["loop"]] in line
        else:
            holds = '"%s"' % e["label"].replace("&", "_") in line
        if not holds:
            wrong.append((e["id"], e["source"], line.strip()))
    wrong += [(o["label"], o["source"]) for o in spec["origin_labels"]
              if '"%s"' % o["label"] not in lines[o["source"] - 1]]
    assert wrong == [], wrong
    top = [e["source"] for e in spec["entries"] if e["path"] == []]
    assert top == sorted(top) and len(set(top)) == len(top), top
    ids = [e["id"] for e in spec["entries"] if e["id"] is not None]
    assert len(ids) == len(set(ids)), ids
    assert {e["kind"] for e in spec["entries"]} == {"action", "check", "separator", "submenu"}
    labels = {e["label"].replace("&", "_") for e in spec["entries"] if e["label"]}
    labels |= {o["label"] for o in spec["origin_labels"]}
    upstream = _upstream_labels(ast.parse(text))
    assert labels == upstream, sorted(labels ^ upstream)
    by_loop = {}
    for e in spec["entries"]:
        by_loop.setdefault(e.get("loop"), []).append(e["label"])
    assert by_loop["SIZES"] == [str(60 + 30 * i) for i in range(9)]
    assert by_loop["LIMITS"] == ["10", "50", "100", "200", "500", "1000", "2000", "Unlimited"]
    assert by_loop["POSITIONS"] == ["Bottom", "Top", "Left", "Right"]
    assert by_loop["STARS"] == ["★" * n for n in range(5, 0, -1)]
    assert sum(line.count("str(size)") + line.count("str(limit)")
               for line in lines[75:229]) == 2
