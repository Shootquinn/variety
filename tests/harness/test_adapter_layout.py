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

"""AD-01..AD-04: mechanical checks of the adapter layout.

Lives under tests/harness/, outside CHAR's frozen pathspec: it tests the
adapter, which is meant to change. The checker is
`scripts/checks/adapter_layout.py <file>`; it prints one line per problem
(`marker: <line> <text>`, `suffix: <line> <name>`,
`dup_name: <name> (lines <a>, <b>)`, `dup_body: <a> = <b>`), then `<n> problems`; exit 0 only with 0 problems.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SUBJECT = CLONE / "tests" / "characterization" / "_subject.py"
CHECKER = CLONE / "scripts" / "checks" / "adapter_layout.py"


def _run(path):
    r = subprocess.run([sys.executable, str(CHECKER), str(path)], cwd=str(CLONE),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60)
    assert re.search(r"^\d+ problems$", r.stdout, re.M), \
        "checker did not run (exit %d):\n%s%s" % (r.returncode, r.stdout, r.stderr)
    return r


def _lines(r, rule):
    return [ln for ln in r.stdout.splitlines() if ln.startswith(rule + ":")]


def test_ad01_no_section_markers():
    """AD-01: 0 lines matching `^# === 1\\.` and 0 NAME tokens ending _13/_14a/_14b in _subject.py."""
    r = _run(SUBJECT)
    assert _lines(r, "marker") + _lines(r, "suffix") == []


def test_ad02_one_definition_per_name():
    """AD-02: module-level def/class/assignment/import names are unique (AST; AugAssign not counted)."""
    r = _run(SUBJECT)
    assert _lines(r, "dup_name") == []


def test_ad03_no_duplicate_bodies():
    """AD-03: no two module-level functions have equal `ast.dump` bodies (leading docstring excluded)."""
    r = _run(SUBJECT)
    assert _lines(r, "dup_body") == []


def _function_source(src, name):
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    lines = src.splitlines(keepends=True)
    return "".join(lines[fn.lineno - 1:fn.end_lineno])


def _plant(kind, src):
    if kind == "marker":
        return src + "\n\n# === 1.3 ===\n", "marker", r"^marker: \d+ # === 1\.3 ===$"
    if kind == "suffix":
        return src + "\n\n_x_14b = 1\n", "suffix", r"^suffix: \d+ _x_14b$"
    if kind == "dup_name":
        body = _function_source(src, "sync_timers")
        return src + "\n\n" + body, "dup_name", r"^dup_name: sync_timers \(lines \d+, \d+\)$"
    body = _function_source(src, "_path_key").replace("def _path_key(", "def _x2(", 1)
    return src + "\n\n" + body, "dup_body", r"^dup_body: _path_key = _x2$"


@pytest.mark.parametrize("kind", ["marker", "suffix", "dup_name", "dup_body"])
def test_ad04_checker_reports_planted_copy(kind, tmp_path):
    """AD-04 (known-bad): a planted marker / suffixed name / duplicate name / duplicate body is reported by rule and name."""
    src, rule, pattern = _plant(kind, SUBJECT.read_text(encoding="utf-8"))
    bad = tmp_path / ("_subject_%s.py" % kind)
    bad.write_text(src, encoding="utf-8")
    r = _run(bad)
    assert r.returncode != 0, r.stdout
    assert re.search(pattern, r.stdout, re.M), r.stdout
    base = {ln for ln in _run(SUBJECT).stdout.splitlines() if ln.startswith(rule + ":")}
    new = [ln for ln in _lines(r, rule) if ln not in base]
    assert len(new) == 1, new
