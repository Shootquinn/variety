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

"""CD-01..CD-07: `scripts/checks/char_deltas.py` (row rule and format in the
`tests/characterization/DELTAS.md` header).

`py scripts\\checks\\char_deltas.py <tag> [--repo PATH]` compares `<tag>` with the working
tree under `tests/characterization/` (staged, unstaged and untracked count). Units: each
test function or method in `test_*.py` (AST of the whole `def`), module-level names
(`<imports>` for the import block), every other file by content. `_subject.py` is skipped
with a `subject changed:` line; `DELTAS.md` is skipped. Exit 0 all matched (`rows: <n>`,
`matched:` lines); 1 unmatched (`unmatched: <id> (body|added|deleted|module|file)`) or
orphan row (`orphan row: <ID> <test id>`); 2 unknown tag or `DELTAS.md` missing or not the
one 7-column table (`DELTAS.md:<line>` in the message).

CD-02..CD-07 build a throwaway git repo in `tmp_path`: tag `char-tag` over a CHAR tree of
`test_a.py`, `test_b.py`, `fixtures/f.txt`, `_subject.py` and a `DELTAS.md` with the
header and no rows; each case edits the working tree and runs the script with `--repo`.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "char_deltas.py"
REAL_DELTAS = CLONE / "tests" / "characterization" / "DELTAS.md"
TAG = "char-tag"
CHAR = Path("tests") / "characterization"

HEADER = ("| ID | Test id(s) | Old invariant | New invariant | Reason | Area | Commit subject |\n"
          "|---|---|---|---|---|---|---|\n")
HEADER_6 = ("| ID | Test id(s) | Old invariant | New invariant | Reason | Area |\n"
            "|---|---|---|---|---|---|\n")

TEST_A = '''PROFILE_ID_WORK = "work"


def test_x():
    assert 1 + 1 == 2


def test_z():
    assert "a" == "a"
'''

TEST_B = '''import pytest


@pytest.mark.parametrize("n", [1, 2])
def test_b1(n):
    assert n > 0
'''


def _row(ident, test_ids):
    return "| %s | %s | old | new | reason | area | test subject |\n" % (ident, test_ids)


def _git(repo, *args):
    r = subprocess.run(["git", "-c", "user.name=cd", "-c", "user.email=cd@example.invalid",
                        "-c", "core.autocrlf=false", *args],
                       cwd=str(repo), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    char = root / CHAR
    (char / "fixtures").mkdir(parents=True)
    (char / "test_a.py").write_text(TEST_A, encoding="utf-8")
    (char / "test_b.py").write_text(TEST_B, encoding="utf-8")
    (char / "fixtures" / "f.txt").write_text("fixture\n", encoding="utf-8")
    (char / "_subject.py").write_text("SUBJECT = None\n", encoding="utf-8")
    (char / "DELTAS.md").write_text(HEADER, encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "char tree")
    _git(root, "tag", TAG)
    return root


def _file(repo, name):
    return repo / CHAR / name


def _edit(repo, name, old, new):
    p = _file(repo, name)
    text = p.read_text(encoding="utf-8")
    assert old in text, (name, old)
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


def _rows(repo, *rows):
    _file(repo, "DELTAS.md").write_text(HEADER + "".join(rows), encoding="utf-8")


def _run(*args, cwd=CLONE):
    assert CHECKER.is_file(), "checker missing: %s" % CHECKER
    return subprocess.run([sys.executable, str(CHECKER), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", cwd=str(cwd),
                          timeout=120)


def _check(repo, tag=TAG):
    return _run(tag, "--repo", str(repo))


# ---------------------------------------------------------------- CD-01


def test_cd01_real_clone_zero():
    """CD-01 (zero): the clone against characterization-dr2 → exit 0, `rows: <n>` with n the
    row count of the tree's DELTAS.md."""
    r = _run("characterization-dr2")
    assert REAL_DELTAS.is_file(), "DELTAS.md missing: %s" % REAL_DELTAS
    n = sum(1 for ln in REAL_DELTAS.read_text(encoding="utf-8").splitlines()
            if re.match(r"^\|\s*DL-\d+\s*\|", ln))
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "rows: %d" % n in r.stdout.splitlines(), r.stdout


# ---------------------------------------------------------------- CD-02

_BODY = ("test_a.py", "assert 1 + 1 == 2", "assert 1 + 1 == 3")


@pytest.mark.parametrize("case", ["clean", "body_no_row", "body_row", "decorator"])
def test_cd02_body_change(repo, case):
    """CD-02: [clean] → 0; [body_no_row] an expected value edited → 1 naming it (body);
    [body_row] the same edit with a row whose test id carries a [param] suffix → 0;
    [decorator] test_b.py's parametrize list [1, 2] → [1, 3], no row → 1 naming test_b1
    (body). The CHAR count stays the same under that edit, so only the AST compare of the
    whole `def`, decorators included, catches it."""
    if case == "clean":
        r = _check(repo)
        assert r.returncode == 0, (r.stdout, r.stderr)
        assert "rows: 0" in r.stdout.splitlines(), r.stdout
        return
    if case == "decorator":
        _edit(repo, "test_b.py", '[1, 2]', '[1, 3]')
        r = _check(repo)
        assert r.returncode == 1, (r.stdout, r.stderr)
        assert "unmatched: test_b.py::test_b1 (body)" in r.stdout.splitlines(), r.stdout
        return
    _edit(repo, *_BODY)
    if case == "body_no_row":
        r = _check(repo)
        assert r.returncode == 1, (r.stdout, r.stderr)
        assert "unmatched: test_a.py::test_x (body)" in r.stdout.splitlines(), r.stdout
    else:
        _rows(repo, _row("DL-1", "`test_a.py::test_x[case1]`"))
        r = _check(repo)
        assert r.returncode == 0, (r.stdout, r.stderr)
        assert "rows: 1" in r.stdout.splitlines(), r.stdout


# ---------------------------------------------------------------- CD-03


@pytest.mark.parametrize("case", ["added", "deleted"])
def test_cd03_added_or_deleted(repo, case):
    """CD-03: [added] a new test_y with no row → 1 (added); [deleted] test_x removed with
    no row → 1 (deleted)."""
    if case == "added":
        p = _file(repo, "test_a.py")
        p.write_text(p.read_text(encoding="utf-8") + "\n\ndef test_y():\n    assert True\n",
                     encoding="utf-8")
        want = "unmatched: test_a.py::test_y (added)"
    else:
        _edit(repo, "test_a.py", "def test_x():\n    assert 1 + 1 == 2\n\n\n", "")
        want = "unmatched: test_a.py::test_x (deleted)"
    r = _check(repo)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert want in r.stdout.splitlines(), r.stdout


# ---------------------------------------------------------------- CD-04


@pytest.mark.parametrize("case", ["module_name", "support_file"])
def test_cd04_non_test_difference(repo, case):
    """CD-04: [module_name] module constant edited → 1 (module); [support_file] a file
    under fixtures/ edited → 1 (file)."""
    if case == "module_name":
        _edit(repo, "test_a.py", 'PROFILE_ID_WORK = "work"', 'PROFILE_ID_WORK = "home"')
        want = "unmatched: test_a.py::PROFILE_ID_WORK (module)"
    else:
        _file(repo, "fixtures/f.txt").write_text("fixture changed\n", encoding="utf-8")
        want = "unmatched: fixtures/f.txt (file)"
    r = _check(repo)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert want in r.stdout.splitlines(), r.stdout


# ---------------------------------------------------------------- CD-05


def test_cd05_exclusions(repo):
    """CD-05: `_subject.py` and `DELTAS.md` edited, nothing else → 0 and the `subject changed:`
    line."""
    _file(repo, "_subject.py").write_text("SUBJECT = 1\n", encoding="utf-8")
    _file(repo, "DELTAS.md").write_text("# CHAR deltas\n\n" + HEADER, encoding="utf-8")
    r = _check(repo)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert ("subject changed: tests/characterization/_subject.py changed since %s" % TAG
            in r.stdout.splitlines()), r.stdout


# ---------------------------------------------------------------- CD-06


def test_cd06_orphan_row(repo):
    """CD-06: a row naming a test present neither at the tag nor in the tree → 1."""
    _rows(repo, _row("DL-1", "`test_a.py::test_missing`"))
    r = _check(repo)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "orphan row: DL-1 test_a.py::test_missing" in r.stdout.splitlines(), r.stdout


# ---------------------------------------------------------------- CD-07


def test_cd07_usage_errors(repo):
    """CD-07: a 6-column DELTAS.md header → 2 naming DELTAS.md:1; tag no-such-tag → 2."""
    _file(repo, "DELTAS.md").write_text(HEADER_6, encoding="utf-8")
    r = _check(repo)
    assert r.returncode == 2, (r.stdout, r.stderr)
    assert "DELTAS.md:1" in r.stdout + r.stderr, (r.stdout, r.stderr)
    _file(repo, "DELTAS.md").write_text(HEADER, encoding="utf-8")
    r = _check(repo, tag="no-such-tag")
    assert r.returncode == 2, (r.stdout, r.stderr)
