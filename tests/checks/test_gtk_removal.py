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

"""RM-01: the GTK modules are gone.

The removal list is `tests/checks/gtk_removal_list.txt` (19 paths).
Checkers of this module:
- `tracked(paths)`: the paths `git ls-files` still lists;
- `path_readers(roots)`: `(file, line, removed path, form)` of every working-tree name of a
  removed file in the `.py` files under `roots`. Forms: `chain`, a `/` expression or an
  `os.path.join(` call whose string parts end with a removed path, or a single-part `/`
  expression that ends with a removed file's name; `call`, a removed path handed to `open(`,
  `Path(`, `read_text(` or `read_bytes(`; `name`, any other string constant equal to a
  removed path or to a removed file's name (`"FolderChooser.py"`). A `name` is no finding
  in a file that imports `tests._harness.upstream_text` (the path is the helper's argument)
  or in a file of `NAMES_ONLY`. `chain` and `call` are findings everywhere outside
  `READER_EXCEPTIONS`.
"""

import ast
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from tests.checks.test_requirements_core import FORBIDDEN
from tests.core.test_import_guard import removal_list, scan_files

CLONE = Path(__file__).resolve().parents[2]
PY = sys.executable
UI = CLONE / "variety" / "data" / "ui"
UI_FILES = ["AboutVarietyDialog.ui", "AddConfigurableDialog.ui", "AddFlickrDialog.ui",
            "AddWallhavenDialog.ui", "EditFavoriteOperationsDialog.ui",
            "PreferencesVarietyDialog.ui", "PrivacyNoticeDialog.ui", "WelcomeDialog.ui"]
SCAN_ROOTS = ("variety", "variety_lib", "tests", "scripts")
PACKAGING = ("setup.py", "pyproject.toml", "MANIFEST.in", "setup.cfg")
UPSTREAM_TEXT = "tests/_harness/upstream_text.py"
SELF = "tests/checks/test_gtk_removal.py"   # the control's planted names

# Files whose text is parsed by a test and never imported (B-02 reads the two as text,
# `tests/characterization/test_adapter_boundary.py:149-150`).
IMPORT_FIXTURES = {
    "tests/characterization/fixtures/boundary/bad_import_window.py",
    "tests/characterization/fixtures/boundary/bad_from_import_window.py",
}
# Pinned exceptions of [text_readers]: files that read a removed path on purpose. None remain.
READER_EXCEPTIONS = {}
# Files that name a removed path in a list a test compares and open no file;
# each entry must still hold such a name (a stale entry fails the node).
NAMES_ONLY = {
    "scripts/checks/allocation_complete.py": "reads `git show 07dab4c:<path>`",
    "scripts/checks/facade_surface.py": "reads `git show 07dab4c:<path>`",
    "tests/checks/test_allocation_complete.py": "row labels of the `07dab4c` count table",
}


def tracked(paths):
    r = subprocess.run(["git", "-C", str(CLONE), "ls-files", "--", *paths],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return [line for line in r.stdout.splitlines() if line.strip()]


def _python_files(root, folders):
    found = []
    for folder in folders:
        found.extend(p for p in (Path(root) / folder).rglob("*.py")
                     if "__pycache__" not in p.parts)
    return sorted(found)


def _parts(node):
    """The string parts of a `/` chain or an `os.path.join(` call, left to right; a part
    that is no string constant is None."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _parts(node.left) + _parts(node.right)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "join" and ast.unparse(node.func.value).endswith("path")):
        return [p for a in node.args for p in _parts(a)]
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.replace("\\", "/").split("/")
    return [None]


def path_readers(root, folders, removed, names_only=None):
    """[(file, line, removed path, form)]; see the module text. `names_only`: the files
    whose `name` rows are left out, default `NAMES_ONLY`."""
    names_only = NAMES_ONLY if names_only is None else names_only
    root = Path(root)
    removed = list(removed)
    names = {p.rsplit("/", 1)[1]: p for p in removed}
    found = []
    for path in _python_files(root, folders):
        rel = path.relative_to(root).as_posix()
        if rel in (UPSTREAM_TEXT, SELF):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_helper = any(
            (isinstance(n, ast.ImportFrom) and n.module
             and (n.module.endswith("upstream_text")
                  or "upstream_text" in [a.name for a in n.names]))
            or (isinstance(n, ast.Import)
                and any(a.name.endswith("upstream_text") for a in n.names))
            for n in ast.walk(tree))
        chained, called, rows = set(), set(), []
        for node in ast.walk(tree):
            chain = isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
            join = (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "join")
            if chain or join:
                parts = _parts(node)
                tail = []
                for part in reversed(parts):
                    if part is None:
                        break
                    tail.insert(0, part)
                text = "/".join(tail)
                hit = [p for p in removed if text == p or text.endswith("/" + p)]
                if not hit and len(tail) == 1 and tail[0] in names and chain:
                    hit = [names[tail[0]]]
                if hit:
                    rows.append((rel, node.lineno, hit[0], "chain"))
                    chained.update(id(n) for n in ast.walk(node))
            elif (isinstance(node, ast.Call)
                  and getattr(node.func, "id", getattr(node.func, "attr", None))
                  in ("open", "Path", "read_text", "read_bytes")):
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and arg.value in removed:
                        rows.append((rel, node.lineno, arg.value, "call"))
                        called.add(id(arg))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or id(node) in chained or id(node) in called:
                continue
            if node.value in removed:
                rows.append((rel, node.lineno, node.value, "name"))
            elif isinstance(node.value, str) and node.value in names:
                rows.append((rel, node.lineno, names[node.value], "name"))
        seen = set()
        for row in sorted(rows):
            if row[3] == "name" and (imports_helper or rel in names_only):
                continue
            if row[:3] not in seen:   # an inner `/` of one chain repeats its outer row
                seen.add(row[:3])
                found.append(row)
    return found


def _dotted(rel):
    return rel[:-len(".py")].replace("/", ".")


def _reader_control(tmp_path):
    """Control of `path_readers`; runs first inside RM-01 [text_readers]."""
    removed = ["variety/VarietyWindow.py", "variety_lib/helpers.py"]
    (tmp_path / "tests" / "_harness").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests" / "_harness" / "upstream_text.py").write_text(
        'PATH = "variety/VarietyWindow.py"\n', encoding="utf-8")
    (tmp_path / "tests" / "bad.py").write_text(
        'from pathlib import Path\n'
        'import os\n'
        'A = CLONE / "variety" / "VarietyWindow.py"\n'
        'B = CORE.parent / "VarietyWindow.py"\n'
        'C = os.path.join(ROOT, "variety_lib", "helpers.py")\n'
        'D = open("variety/VarietyWindow.py")\n'
        'E = ("variety_lib/helpers.py",)\n'
        'F = CLONE / "variety" / "Options.py"\n'
        'G = "variety/VarietyWindow.py:290"\n', encoding="utf-8")
    (tmp_path / "scripts" / "through_helper.py").write_text(
        'from tests._harness import upstream_text\n'
        'TEXT = upstream_text.text("variety/VarietyWindow.py")\n'
        'BAD = ROOT / "variety" / "VarietyWindow.py"\n', encoding="utf-8")
    assert path_readers(tmp_path, ("tests", "scripts"), removed) == [
        ("scripts/through_helper.py", 3, "variety/VarietyWindow.py", "chain"),
        ("tests/bad.py", 3, "variety/VarietyWindow.py", "chain"),
        ("tests/bad.py", 4, "variety/VarietyWindow.py", "chain"),
        ("tests/bad.py", 5, "variety_lib/helpers.py", "chain"),
        ("tests/bad.py", 6, "variety/VarietyWindow.py", "call"),
        ("tests/bad.py", 7, "variety_lib/helpers.py", "name"),
    ]


@pytest.mark.parametrize("case", ["gone", "no_importer", "text_readers", "ui_stay", "entry",
                                  "packaging"])
def test_rm01_gtk_removal(case, tmp_path):
    """RM-01 [gone] one row a file of the list: not on disk and not
    tracked by git; the list holds 19 paths; [no_importer] AST over `variety/`,
    `variety_lib/`, `tests/`, `scripts/`: no import of a removed module outside the two
    text fixtures of B-02; [text_readers] `path_readers` over `tests/` and `scripts/`: no
    working-tree name of a removed file outside `tests/_harness/upstream_text.py` and
    `READER_EXCEPTIONS`, and each `NAMES_ONLY` file still names one; [ui_stay] the eight
    `.ui` files exist and `scripts/qt/glade_manifest.py --check` exits 0; [entry]
    `variety/__init__.py` holds no `gtk_main`, `IMPORT_SITE_EXCLUSIONS` is empty and
    `pyproject.toml` names `variety.qt.app:main`; [packaging] no packaging file names a
    removed path or module, and the dependency list holds none of pygobject, pycairo,
    dbus-python (`tests/checks/test_requirements_core.py:22`)."""
    removed = removal_list()
    assert len(removed) == 19 and len(set(removed)) == 19, removed
    if case == "gone":
        rows = [(p, (CLONE / p).exists(), p in tracked(removed)) for p in removed]
        left = [row for row in rows if row[1] or row[2]]
        assert left == [], "(path, on disk, tracked): %s" % left
    elif case == "no_importer":
        files = [p for p in _python_files(CLONE, SCAN_ROOTS)
                 if p.relative_to(CLONE).as_posix() not in IMPORT_FIXTURES]
        hits = scan_files(files, (), tuple(_dotted(p) for p in removed))
        assert hits == [], hits
        for fixture in IMPORT_FIXTURES:
            assert (CLONE / fixture).is_file(), fixture
    elif case == "text_readers":
        _reader_control(tmp_path)
        found = [row for row in path_readers(CLONE, ("tests", "scripts"), removed)
                 if row[0] not in READER_EXCEPTIONS]
        assert found == [], found
        naming = {row[0] for row in path_readers(CLONE, ("tests", "scripts"), removed, {})
                  if row[3] == "name"}
        stale = sorted(set(NAMES_ONLY) - naming)
        assert stale == [], "NAMES_ONLY files that name no removed file: %s" % stale
    elif case == "ui_stay":
        assert sorted(p.name for p in UI.glob("*.ui")) == UI_FILES
        r = subprocess.run([PY, str(CLONE / "scripts" / "qt" / "glade_manifest.py"), "--check"],
                           capture_output=True, text=True, timeout=120, cwd=str(CLONE))
        assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
        assert [p for p in removed if (CLONE / p).exists()] == [], "the list's files exist"
    elif case == "entry":
        from scripts.checks import core_boundary
        text = (CLONE / "variety" / "__init__.py").read_text(encoding="utf-8")
        assert "gtk_main" not in text
        assert core_boundary.IMPORT_SITE_EXCLUSIONS == {}, core_boundary.IMPORT_SITE_EXCLUSIONS
        project = tomllib.loads((CLONE / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        assert project["gui-scripts"]["variety"] == "variety.qt.app:main", project
    else:
        named = []
        for name in PACKAGING:
            path = CLONE / name
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                named += [(name, p) for p in removed if p in text or _dotted(p) in text]
        assert named == [], named
        project = tomllib.loads((CLONE / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        names = [d.split(";")[0].strip().lower() for d in project["dependencies"]]
        bad = [n for n in names if any(n.startswith(f) for f in FORBIDDEN)]
        assert bad == [], bad
