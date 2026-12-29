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

"""AL-01..AL-09: allocation CSV, protocols and the measured outside surface agree.

`tests/core/method_allocation.csv` columns: kind, method, survey_class,
destination, subtask, note.
- kind `method`: one row per VarietyWindow method at 07dab4c, one per half for
  a mixed method (`method` repeats).
- kind `facade`: one row per name in the measured outside surface (AL-08
  scanner, five access paths, 62 names) plus one per engine attribute read by
  a method that moves to Qt (3). Destination `EngineFacade.<name>`, or an
  exclusion (`qt/<module>`, `deleted: <reason>`, ...) whose `note` gives the
  reason.

Scripts: `scripts/checks/allocation_complete.py <csv>` (AL-01..AL-04) and
`scripts/checks/facade_surface.py --csv <csv> [--facade <path>]` (AL-08, AL-09).
"""

import csv
import importlib
import re
import subprocess
import sys
import typing
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CSV = CLONE / "tests" / "core" / "method_allocation.csv"
ALLOC = CLONE / "scripts" / "checks" / "allocation_complete.py"
SURFACE = CLONE / "scripts" / "checks" / "facade_surface.py"
FACADE = CLONE / "variety" / "core" / "facade.py"
FIELDS = ["kind", "method", "survey_class", "destination", "subtask", "note"]

# Methods with no obvious home in the split (engine, Qt or deleted); each needs a named row.
HOMELESS = (
    "start", "register_clipboard", "update_indicator", "server_options_thread", "first_run",
    "perform_upgrade", "show_welcome_dialog", "show_privacy_dialog", "on_quit",
    "quote_copy_to_clipboard", "quote_save_to_favorites", "google_quote_text",
    "google_quote_author", "google_image_search", "create_desktop_entry", "edit_prefs_file",
    "move_or_copy_file", "show_hide_history", "show_hide_downloads",
    "show_hide_wallpaper_selector", "load_history", "delete_files_of_source", "on_start_slideshow",
)


def _run(script, *args):
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)], cwd=str(CLONE),
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def _rows(path=CSV):
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        assert r.fieldnames == FIELDS, r.fieldnames
        return list(r)


def _write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return path


def _members(module, name):
    return set(typing.get_protocol_members(getattr(importlib.import_module(module), name)))


def _dest_members(rows, prefix):
    return {r["destination"][len(prefix):] for r in rows if r["destination"].startswith(prefix)}


# ------------------------------------------------------------------ AL-01..AL-04


def test_al01_csv_complete():
    """AL-01 (zero): every VarietyWindow method at 07dab4c has a row; exit 0, 0 missing."""
    r = _run(ALLOC, CSV)
    assert r.returncode == 0, r.stdout + r.stderr
    assert re.search(r"^136 methods at 07dab4c\b", r.stdout, re.M), r.stdout
    assert re.search(r"^0 missing\b", r.stdout, re.M), r.stdout


def test_al02_dropped_row_reported(tmp_path):
    """AL-02 (known-bad): one method's row dropped -> that method named, exit != 0."""
    rows = _rows()
    counts = {}
    for row in rows:
        if row["kind"] == "method":
            counts[row["method"]] = counts.get(row["method"], 0) + 1
    victim = next(m for m, n in counts.items() if n == 1)
    bad = _write(tmp_path / "dropped.csv",
                 [r for r in rows if not (r["kind"] == "method" and r["method"] == victim)])
    r = _run(ALLOC, bad)
    assert r.returncode != 0, r.stdout
    assert re.search(r"^missing: %s$" % re.escape(victim), r.stdout, re.M), r.stdout
    assert re.search(r"^1 missing\b", r.stdout, re.M), r.stdout


def test_al03_stale_row_reported(tmp_path):
    """AL-03: a row for a method absent at 07dab4c is reported."""
    rows = _rows()
    ghost = dict(rows[0], kind="method", method="ghost_method_al03", destination="core/engine",
                 subtask="3.1a", note="")
    r = _run(ALLOC, _write(tmp_path / "stale.csv", rows + [ghost]))
    assert r.returncode != 0, r.stdout
    assert re.search(r"^stale: ghost_method_al03$", r.stdout, re.M), r.stdout


def test_al04_invalid_destination_and_subtask_reported(tmp_path):
    """AL-04: an invalid destination and an invalid moving sub-task are each reported."""
    rows = _rows()
    i = next(k for k, r in enumerate(rows) if r["kind"] == "method")
    j = next(k for k, r in enumerate(rows) if r["kind"] == "method" and k != i)
    rows[i] = dict(rows[i], destination="core/nowhere")
    rows[j] = dict(rows[j], subtask="11.9")
    r = _run(ALLOC, _write(tmp_path / "invalid.csv", rows))
    assert r.returncode != 0, r.stdout
    assert re.search(r"^invalid destination: %s .*core/nowhere" % re.escape(rows[i]["method"]),
                     r.stdout, re.M), r.stdout
    assert re.search(r"^invalid subtask: %s .*11\.9" % re.escape(rows[j]["method"]),
                     r.stdout, re.M), r.stdout


# ------------------------------------------------------------------ AL-05..AL-07


def test_al05_uiport_rows_match_protocol():
    """AL-05: the UIPort.<m> destinations == the members of UIPort."""
    assert _dest_members(_rows(), "UIPort.") == _members("variety.core.ui_port", "UIPort")


def test_al06_facade_rows_match_protocol():
    """AL-06: the EngineFacade.<m> destinations == the members of EngineFacade."""
    assert _dest_members(_rows(), "EngineFacade.") == _members("variety.core.facade", "EngineFacade")


def test_al07_named_rows():
    """AL-07: the rows of `HOMELESS` and the named methods exist with the required
    destinations."""
    rows = [r for r in _rows() if r["kind"] == "method"]
    by = {}
    for r in rows:
        by.setdefault(r["method"], []).append(r)
    problems = []
    for m in ("register_clipboard", "quote_copy_to_clipboard"):
        if not any(r["subtask"] == "6.3" for r in by.get(m, [])):
            problems.append("%s: no row with subtask 6.3" % m)
    if not any(r["destination"] == "UIPort.alert" for r in by.get("move_or_copy_file", [])):
        problems.append("move_or_copy_file: no UIPort.alert row (:2068)")
    if not any(r["destination"] in ("UIPort.alert", "UIPort.confirm")
               for r in by.get("edit_prefs_file", [])):
        problems.append("edit_prefs_file: no UIPort.alert/confirm row (:2446)")
    for m in HOMELESS:
        if not by.get(m) or any(not r["destination"].strip() for r in by[m]):
            problems.append("%s: no row or an empty destination" % m)
    assert problems == []


# ------------------------------------------------------------------ AL-08, AL-09


def test_al08_facade_covers_outside_surface():
    """AL-08 (zero): each of the 62 measured names maps to an EngineFacade member or an exclusion row."""
    r = _run(SURFACE, "--csv", CSV)
    out = r.stdout
    assert r.returncode == 0, out + r.stderr
    expected = {
        "QuotesEngine.py": 5, "PreferencesVarietyDialog.py": 16, "ThumbsManager.py": 13,
        "ThumbsWindow.py": 0, "parent union": 30, "indicator.py": 33, "plugins": 5,
        "ThumbsManager.py main_window": 2, "__init__.py": 3, "union": 62, "unmapped": 0,
    }
    for label, n in expected.items():
        assert re.search(r"^%s: %d$" % (re.escape(label), n), out, re.M), "%s != %d\n%s" % (label, n, out)


def _union():
    """The scanner's union, in its printed (sorted) order."""
    r = _run(SURFACE)
    assert r.returncode == 0, r.stdout + r.stderr
    return re.findall(r"^  (\w+)  \[", r.stdout, re.M)


def _facade_ast_members(path):
    import ast
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EngineFacade")
    names = {n.name for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    names |= {n.target.id for n in cls.body
              if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
    return names


def _strip_member(src, name):
    """Delete the EngineFacade class-body statement(s) that define `name`."""
    import ast
    tree = ast.parse(src)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EngineFacade")
    lines = src.splitlines(keepends=True)
    spans = []
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            start = min([d.lineno for d in node.decorator_list] + [node.lineno])
            spans.append((start, node.end_lineno))
        elif isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == name:
            spans.append((node.lineno, node.end_lineno))
    for a, b in sorted(spans, reverse=True):
        del lines[a - 1:b]
    return "".join(lines)


def test_al09_removed_name_reported(tmp_path):
    """AL-09 (known-bad): a union name removed from both facade and exclusions is reported by name."""
    if not FACADE.is_file():
        pytest.fail("variety/core/facade.py missing")
    rows = _rows()
    # The victim comes from the scanner's union: a CSV facade row outside the union
    # (the Qt-side reads) would not be reported. First union name that is an EngineFacade
    # member with a facade row, so both removals bite.
    union = _union()
    members = _facade_ast_members(FACADE)
    have = {r["method"] for r in rows if r["kind"] == "facade"}
    victim = next((n for n in union if n in members and n in have), None)
    assert victim, "no union name is both an EngineFacade member and a facade row"
    csv_bad = _write(tmp_path / "facade_dropped.csv",
                     [r for r in rows if not (r["kind"] == "facade" and r["method"] == victim)])
    facade_bad = tmp_path / "facade.py"
    facade_bad.write_text(_strip_member(FACADE.read_text(encoding="utf-8"), victim), encoding="utf-8")
    r = _run(SURFACE, "--csv", csv_bad, "--facade", facade_bad)
    assert r.returncode != 0, r.stdout
    assert re.search(r"^unmapped name: %s$" % re.escape(victim), r.stdout, re.M), r.stdout
    assert re.search(r"^unmapped: 1$", r.stdout, re.M), r.stdout
