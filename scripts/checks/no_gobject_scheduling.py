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

"""Scheduling-site check: no GObject, GLib or Gdk main-loop scheduling call in the tree.

Usage: py scripts\\checks\\no_gobject_scheduling.py [paths...]
       py scripts\\checks\\no_gobject_scheduling.py --list-exempt

Reports, by AST, calls `<R>.<a>(` with receiver `R`
in {`GObject`, `GLib`} and `a` in {`timeout_add`, `timeout_add_seconds`,
`idle_add`}; `Gdk.<a>(` with `a` in {`threads_add_idle`, `threads_add_timeout`,
`threads_add_timeout_seconds`}; `Util.add_mainloop_task(`; and the decorator
`@on_gtk` (bare or attribute). The receiver must be the bare name: aliased
imports (`from gi.repository import GLib as G`,
`from gi.repository.GLib import idle_add`) are not matched (a known limit). With no paths it scans the
production tree (`variety/`, `jumble/`, `variety_lib/`), skips the exempt
list, and reports each exempt entry absent from the tree. Prints one
`hit: <path>:<line> <spelling>` per hit, one `exempt_missing: <entry>` per
missing entry, `scanned: <n> files`, then `<n> hits`. Exit 0 only with 0 hits
and 0 missing entries. Stdlib only.
"""

import argparse
import ast
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
PRODUCTION = ("variety", "jumble", "variety_lib")

CALLS = {
    (r, a)
    for r in ("GObject", "GLib")
    for a in ("timeout_add", "timeout_add_seconds", "idle_add")
} | {
    ("Gdk", a)
    for a in ("threads_add_idle", "threads_add_timeout", "threads_add_timeout_seconds")
} | {("Util", "add_mainloop_task")}
DECORATOR = "on_gtk"

# RT-04: the shim definitions. Empty since the four GTK shell files and the GLib adapter
# class left the tree.
EXEMPT_FILES = ()
EXEMPT_DEFS = (
    ("variety/Util.py", "add_mainloop_task"),
    ("variety/Util.py", "on_gtk"),
)
EXEMPT_CLASSES = ()


def _rel(path):
    try:
        return Path(path).resolve().relative_to(CLONE).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _decorator_name(d):
    if isinstance(d, ast.Call):
        d = d.func
    if isinstance(d, ast.Name):
        return d.id
    if isinstance(d, ast.Attribute):
        return d.attr
    return None


def _exempt_spans(tree, rel):
    """Line spans of exempt defs/classes in this file; also the names found."""
    want_defs = {n for p, n in EXEMPT_DEFS if p == rel}
    want_classes = {n for p, n in EXEMPT_CLASSES if p == rel}
    spans, found = [], set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in want_defs:
            spans.append((node.lineno, node.end_lineno))
            found.add(("def", node.name))
        elif isinstance(node, ast.ClassDef) and node.name in want_classes:
            spans.append((node.lineno, node.end_lineno))
            found.add(("class", node.name))
    return spans, found


def scan_file(path, rel, honor_exempt):
    """[(line, spelling)] for one file, and the exempt defs/classes found in it."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
    spans, found = _exempt_spans(tree, rel) if honor_exempt else ([], set())

    def exempt(line):
        return any(a <= line <= b for a, b in spans)

    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                    and (f.value.id, f.attr) in CALLS and not exempt(node.lineno)):
                hits.append((node.lineno, "%s.%s(" % (f.value.id, f.attr)))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for d in node.decorator_list:
                if _decorator_name(d) == DECORATOR and not exempt(d.lineno):
                    hits.append((d.lineno, "@" + DECORATOR))
    return sorted(hits), found


def _files(paths):
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            out.extend(sorted(p.rglob("*.py")))
        elif p.is_file():
            out.append(p)
    return out


def run(paths=None):
    default = not paths
    files = _files([CLONE / d for d in PRODUCTION] if default else paths)
    lines, nhits, nmissing, nscanned = [], 0, 0, 0
    found_all = set()
    for f in files:
        rel = _rel(f)
        if default and rel in EXEMPT_FILES:
            continue
        nscanned += 1
        hits, found = scan_file(f, rel, honor_exempt=default)
        found_all |= {(rel, kind, name) for kind, name in found}
        for line, spelling in hits:
            lines.append("hit: %s:%d %s" % (rel, line, spelling))
            nhits += 1
    if default:
        for p in EXEMPT_FILES:
            if not (CLONE / p).is_file():
                lines.append("exempt_missing: file: %s" % p)
                nmissing += 1
        for kind, entries in (("def", EXEMPT_DEFS), ("class", EXEMPT_CLASSES)):
            for p, name in entries:
                if (p, kind, name) not in found_all:
                    lines.append("exempt_missing: %s: %s::%s" % (kind, p, name))
                    nmissing += 1
    lines.append("scanned: %d files" % nscanned)
    lines.append("%d hits" % nhits)
    return lines, nhits, nmissing


def list_exempt():
    out = ["file: %s" % p for p in EXEMPT_FILES]
    out += ["def: %s::%s" % e for e in EXEMPT_DEFS]
    out += ["class: %s::%s" % e for e in EXEMPT_CLASSES]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--list-exempt", action="store_true")
    a = ap.parse_args(argv)
    if a.list_exempt:
        print("\n".join(list_exempt()))
        return 0
    lines, nhits, nmissing = run(a.paths)
    print("\n".join(lines))
    return 0 if nhits == 0 and nmissing == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
