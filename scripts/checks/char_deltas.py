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

r"""Characterization regression gate: every change under tests/characterization/ has a DELTAS row.

Usage: char_deltas.py <tag> [--repo PATH]

Compares `<tag>` with the working tree under `tests/characterization/` of the repo (default:
the clone holding this script). Staged, unstaged and untracked (not ignored) files count, so
the gate runs before the commit. Units:
- each test function or method (`test_*`) in `test_*.py`: AST of the whole `def`,
  decorators and docstring included; id `<file>::<func>` or `<file>::<Class>::<method>`;
- module-level names in those files: assignments and other `def`s and classes (test methods
  removed) as `<file>::<name>`, the import block as `<file>::<imports>`, any other statement
  as `<file>::<module>`;
- every other file by content (CRLF and LF compare equal), id `<file>`.
`_subject.py` is skipped (its rebinding table governs it; a change prints
`subject changed: ...`); `DELTAS.md` and `__pycache__` are skipped.

Every difference needs a row in `tests/characterization/DELTAS.md` whose test-id column
names it (`[param]` suffix ignored). Every row's ids must name a unit present at the tag or
in the tree. Exit 0: all matched (`rows: <n>`, one `matched:` line per difference).
Exit 1: `unmatched: <id> (body|added|deleted|module|file)` or `orphan row: <ID> <id>`.
Exit 2: unknown tag, or `DELTAS.md` missing or not the one 7-column table
(`DELTAS.md:<line>: ...`). Stdlib and git only.
"""

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

CHAR = "tests/characterization"
SUBJECT = "_subject.py"
DELTAS = "DELTAS.md"
HEADER = ["ID", "Test id(s)", "Old invariant", "New invariant", "Reason", "Area",
          "Commit subject"]
TEST_FILE = re.compile(r"(^|/)test_[^/]*\.py$")
ROW_ID = re.compile(r"^DL-\d+$")


class UsageFail(Exception):
    """Exit 2."""


def _git(repo, *args, data=None):
    r = subprocess.run(["git", *args], cwd=str(repo), input=data, capture_output=True,
                       timeout=120)
    return r.returncode, r.stdout, r.stderr


def _skipped(rel):
    return rel in (SUBJECT, DELTAS) or "__pycache__" in rel.split("/")


# ------------------------------------------------------------------ file sets


def _tag_files(repo, tag):
    """{rel: blob id} under CHAR at the tag."""
    rc, out, err = _git(repo, "ls-tree", "-r", "-z", tag, "--", CHAR + "/")
    if rc != 0:
        raise UsageFail("cannot list %s at %s: %s" % (CHAR, tag, err.decode(errors="replace").strip()))
    files = {}
    for entry in out.decode("utf-8").split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        files[path[len(CHAR) + 1:]] = meta.split()[2]
    return files


def _tree_files(repo):
    """{rel: working-tree content} for tracked and untracked files, not ignored."""
    rc, out, err = _git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                        "--", CHAR + "/")
    if rc != 0:
        raise UsageFail("git ls-files failed: %s" % err.decode(errors="replace").strip())
    files = {}
    for p in sorted(set(out.decode("utf-8").split("\0"))):
        if p and (Path(repo) / p).is_file():
            files[p[len(CHAR) + 1:]] = _eol((Path(repo) / p).read_bytes())
    return files


def _eol(data):
    return data.replace(b"\r\n", b"\n")


def _tag_bytes(repo, blob):
    rc, out, _ = _git(repo, "cat-file", "blob", blob)
    return _eol(out) if rc == 0 else b""


# ------------------------------------------------------------------ units


def _is_test(name):
    return name.startswith("test")


def _units(rel, source):
    """{id: (kind, dump)} for a test module; kind `test` or `module`."""
    tree = ast.parse(source)
    units = {}
    imports, other = [], []

    def add(uid, kind, dump):
        if uid in units:
            units[uid] = (kind, units[uid][1] + "\n" + dump)
        else:
            units[uid] = (kind, dump)

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add("%s::%s" % (rel, node.name), "test" if _is_test(node.name) else "module",
                ast.dump(node))
        elif isinstance(node, ast.ClassDef):
            rest = []
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_test(sub.name):
                    add("%s::%s::%s" % (rel, node.name, sub.name), "test", ast.dump(sub))
                else:
                    rest.append(sub)
            shell = ast.ClassDef(name=node.name, bases=node.bases, keywords=node.keywords,
                                 body=rest, decorator_list=node.decorator_list,
                                 type_params=getattr(node, "type_params", []))
            add("%s::%s" % (rel, node.name), "module", ast.dump(shell))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(ast.dump(node))
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = sorted({n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)})
            if names:
                for name in names:
                    add("%s::%s" % (rel, name), "module", ast.dump(node))
            else:
                other.append(ast.dump(node))
        else:
            other.append(ast.dump(node))
    if imports:
        units["%s::<imports>" % rel] = ("module", "\n".join(imports))
    if other:
        units["%s::<module>" % rel] = ("module", "\n".join(other))
    return units


def _file_units(rel, data):
    """Units of one file: AST units for a parsable test module, else the file itself."""
    if TEST_FILE.search(rel):
        try:
            return _units(rel, data)
        except (SyntaxError, ValueError):
            pass
    return None


def differences(repo, tag):
    """[(id, kind)] sorted; kind in body, added, deleted, module, file. Also the unit ids."""
    at_tag = {rel: _tag_bytes(repo, blob) for rel, blob in _tag_files(repo, tag).items()}
    in_tree = _tree_files(repo)
    diffs, known = [], set()
    rebind = at_tag.get(SUBJECT) != in_tree.get(SUBJECT)
    for rel in sorted(set(at_tag) | set(in_tree)):
        if _skipped(rel):
            continue
        known.add(rel)
        old_blob, new_blob = at_tag.get(rel), in_tree.get(rel)
        old_u = _file_units(rel, old_blob) if old_blob is not None else None
        new_u = _file_units(rel, new_blob) if new_blob is not None else None
        if old_u is not None:
            known.update(old_u)
        if new_u is not None:
            known.update(new_u)
        if old_blob == new_blob:
            continue
        if TEST_FILE.search(rel) and (old_u is not None or old_blob is None) \
                and (new_u is not None or new_blob is None):
            old_u, new_u = old_u or {}, new_u or {}
            for uid in sorted(set(old_u) | set(new_u)):
                o, n = old_u.get(uid), new_u.get(uid)
                if o == n:
                    continue
                kind = (o or n)[0]
                if kind == "module":
                    diffs.append((uid, "module"))
                elif o is None:
                    diffs.append((uid, "added"))
                elif n is None:
                    diffs.append((uid, "deleted"))
                else:
                    diffs.append((uid, "body"))
        else:
            diffs.append((rel, "file"))
    return diffs, known, rebind


# ------------------------------------------------------------------ DELTAS.md


def _cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _ids(cell):
    ticked = re.findall(r"`([^`]+)`", cell)
    raw = ticked if ticked else [p for p in re.split(r",(?![^\[]*\])", cell)]
    out = []
    for item in raw:
        item = item.strip()
        if item and item.lower() != "none":
            out.append(item)
    return out


def _strip_param(test_id):
    return re.sub(r"\[[^\]]*\]$", "", test_id)


def read_rows(path):
    """[(row ID, [test ids], line)] from the one 7-column table."""
    if not path.is_file():
        raise UsageFail("DELTAS.md missing: %s" % path)
    lines = path.read_text(encoding="utf-8").splitlines()
    rows, state = [], "before"
    for n, line in enumerate(lines, 1):
        is_row = line.strip().startswith("|")
        if state == "before":
            if not is_row:
                continue
            if _cells(line) != HEADER:
                raise UsageFail("DELTAS.md:%d: header is not the 7-column table %s"
                                % (n, " | ".join(HEADER)))
            state = "sep"
        elif state == "sep":
            cells = _cells(line)
            if not is_row or len(cells) != 7 or not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                raise UsageFail("DELTAS.md:%d: separator row missing or not 7 columns" % n)
            state = "rows"
        elif state == "rows":
            if not is_row:
                state = "after"
                continue
            cells = _cells(line)
            if len(cells) != 7:
                raise UsageFail("DELTAS.md:%d: row has %d columns, want 7" % (n, len(cells)))
            if not ROW_ID.match(cells[0]):
                raise UsageFail("DELTAS.md:%d: row ID %r is not DL-<n>" % (n, cells[0]))
            rows.append((cells[0], _ids(cells[1]), n))
        elif is_row:
            raise UsageFail("DELTAS.md:%d: a second table; DELTAS.md holds one" % n)
    if state in ("before", "sep"):
        raise UsageFail("DELTAS.md:%d: no 7-column table" % (len(lines) or 1))
    return rows


# ------------------------------------------------------------------ main


def main(argv):
    ap = argparse.ArgumentParser(prog="char_deltas.py")
    ap.add_argument("tag")
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parents[2]))
    a = ap.parse_args(argv)
    repo = Path(a.repo)
    try:
        rc, _, _ = _git(repo, "rev-parse", "--verify", "--quiet", a.tag + "^{commit}")
        if rc != 0:
            raise UsageFail("unknown tag: %s" % a.tag)
        rows = read_rows(repo / CHAR / DELTAS)
        diffs, known, rebind = differences(repo, a.tag)
    except UsageFail as e:
        print("char_deltas: %s" % e, file=sys.stderr)
        return 2
    by_id = {}
    for row_id, ids, _ in rows:
        for test_id in ids:
            by_id.setdefault(_strip_param(test_id), []).append(row_id)
    if rebind:
        print("subject changed: %s/%s changed since %s" % (CHAR, SUBJECT, a.tag))
    bad = 0
    for uid, kind in diffs:
        owners = by_id.get(uid)
        if owners:
            print("matched: %s (%s) %s" % (uid, kind, ", ".join(owners)))
        else:
            print("unmatched: %s (%s)" % (uid, kind))
            bad += 1
    for row_id, ids, _ in rows:
        for test_id in ids:
            if _strip_param(test_id) not in known:
                print("orphan row: %s %s" % (row_id, test_id))
                bad += 1
    print("rows: %d" % len(rows))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
