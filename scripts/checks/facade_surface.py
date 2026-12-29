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

"""AL-08 scanner: the VarietyWindow surface read from outside it at 07dab4c.

Usage: py scripts\\checks\\facade_surface.py [--csv <method_allocation.csv>]
       [--facade <variety/core/facade.py>]

Five access paths, read through `git show 07dab4c:<file>`:
1. `\\bparent\\.(name)` in QuotesEngine.py, PreferencesVarietyDialog.py,
   ThumbsManager.py, ThumbsWindow.py;
2. `\\bwindow\\.(name)` in indicator.py (`create_menu(window)`);
3. `(self.variety | get_variety() | jumble.parent).(name)` in variety/plugins/**
   (plugins receive the window through `set_variety`, VarietyWindow.py:382);
4. `\\bmain_window\\.(name)` in ThumbsManager.py (static
   `create_rating_menu(file, main_window)`, called at ThumbsManager.py:170 and
   VarietyWindow.py:791);
5. `\\b(variety_window | window | VARIETY_WINDOW)\\.(name)` in variety/__init__.py
   (dbus service :99, bootstrap :128, :260, :262).
Every place VarietyWindow passes `self` at 07dab4c lands in one of them.
Prints one count line per source, `parent union`, `union`, then each name.

With --csv: a name is mapped when it is a member of `EngineFacade` (AST of
--facade, default variety/core/facade.py: class-body defs and annotated
names) or when the CSV has a `facade` row for it whose destination is not
`EngineFacade.*` and whose note gives the reason (an exclusion). Prints
`unmapped name: <n>` per unmapped name and `unmapped: <count>`; exit 0 only
with 0 unmapped. Stdlib only.
"""

import argparse
import ast
import csv
import re
import subprocess
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
UPSTREAM = "07dab4c"
PARENT_FILES = ("QuotesEngine.py", "PreferencesVarietyDialog.py", "ThumbsManager.py",
                "ThumbsWindow.py")
PARENT_RE = re.compile(r"\bparent\.([A-Za-z_]\w*)")
WINDOW_RE = re.compile(r"\bwindow\.([A-Za-z_]\w*)")
PLUGIN_RE = re.compile(r"(?:\bself\.variety|\bget_variety\(\)|\bjumble\.parent)\.([A-Za-z_]\w*)")
MAIN_WINDOW_RE = re.compile(r"\bmain_window\.([A-Za-z_]\w*)")
INIT_RE = re.compile(r"\b(?:variety_window|window|VARIETY_WINDOW)\.([A-Za-z_]\w*)")


def _git(*args):
    return subprocess.run(["git", "-C", str(CLONE), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def _show(path):
    return _git("show", "%s:%s" % (UPSTREAM, path))


def scan():
    """Return [(label, names)] in report order."""
    out = []
    for f in PARENT_FILES:
        out.append((f, set(PARENT_RE.findall(_show("variety/" + f)))))
    out.append(("indicator.py", set(WINDOW_RE.findall(_show("variety/indicator.py")))))
    plugin_names = set()
    for p in _git("ls-tree", "-r", "--name-only", UPSTREAM, "variety/plugins").splitlines():
        if p.endswith(".py"):
            plugin_names |= set(PLUGIN_RE.findall(_show(p)))
    out.append(("plugins", plugin_names))
    out.append(("ThumbsManager.py main_window",
                set(MAIN_WINDOW_RE.findall(_show("variety/ThumbsManager.py")))))
    out.append(("__init__.py", set(INIT_RE.findall(_show("variety/__init__.py")))))
    return out


def facade_members(path):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EngineFacade"),
               None)
    if cls is None:
        raise SystemExit("%s: no class EngineFacade" % path)
    names = set()
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return {n for n in names if not n.startswith("_")}


def exclusions(csv_path):
    with open(csv_path, newline="", encoding="utf-8") as f:
        return {r["method"] for r in csv.DictReader(f)
                if r["kind"] == "facade" and not r["destination"].startswith("EngineFacade.")
                and r["note"].strip()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--csv")
    ap.add_argument("--facade", default=str(CLONE / "variety" / "core" / "facade.py"))
    a = ap.parse_args(argv)
    groups = scan()
    parent_union = set().union(*(names for label, names in groups if label in PARENT_FILES))
    union = set().union(*(names for _, names in groups))
    for label, names in groups:
        print("%s: %d" % (label, len(names)))
        if label == PARENT_FILES[-1]:
            print("parent union: %d" % len(parent_union))
    print("union: %d" % len(union))
    for n in sorted(union):
        print("  %s  [%s]" % (n, ", ".join(label for label, names in groups if n in names)))
    if not a.csv:
        return 0
    if not Path(a.facade).is_file():
        print("facade module missing: %s" % a.facade)
        return 1
    mapped = facade_members(a.facade) | exclusions(a.csv)
    unmapped = sorted(union - mapped)
    for n in unmapped:
        print("unmapped name: %s" % n)
    print("unmapped: %d" % len(unmapped))
    return 0 if not unmapped else 1


if __name__ == "__main__":
    sys.exit(main())
