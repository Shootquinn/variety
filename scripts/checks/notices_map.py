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

r"""Notices map: every binary of the bundle mapped to a component, a license and notice files;
the third-party notices file written from the map (NTC-01).

Usage: notices_map.py --list FILE --map CSV --bundle DIR --out FILE

- `--list`: the freeze-output list (`freeze_output.py --list`): one line per `*.dll` and `*.pyd`
  under `_internal`, `<path>\t<size>\t<sha256>`. Each path is mapped as `_internal/<path>`.
  Every `*.exe`, `*.dll`, `*.pyd` under `--bundle` outside `_internal` (the two exes,
  `imagemagick\`) is mapped too, by its path relative to the bundle.
- `--map`: CSV, header `pattern,component,license,notices,source`. `pattern` is an
  `fnmatch.fnmatchcase` pattern over the forward-slash path (`*` crosses `/`); the first row in
  file order whose pattern matches a path takes it. `notices` is a `;` list: `bundle:<rel>` is a
  file under `--bundle`, any other entry a file relative to the map's folder. Rows that match
  no binary are allowed (pure-Python pins inside the PYZ, data files).
- Failure lines `unmapped: <path>`, `row conflict: <component>: <field>` (rows of one
  component must agree in `license`, `notices` and `source`) and
  `notice missing: <component>: <entry>`; exit 1 and `--out` is not written.
- Exit 0: `--out` written in UTF-8. One section per component, in first-row order (rows that
  share a component share its section), opened by `=== <component> ===`, then the license
  expression, the binaries mapped to it, and the text of each notice file. A notice file
  already written in an earlier section is named there by reference. The section of each
  component that starts with `Qt` holds `FC27_STATEMENT`. Last, `=== Source code ===`:
  `SOURCE_TEXT`, the line `Source archives: <RELEASE_URL>`, then one line
  `<component>: <source>` per component whose license expression holds `GPL` (LGPL
  included) or `MPL`, in map order.
"""

import argparse
import csv
import fnmatch
import sys
from pathlib import Path

HEADER = ["pattern", "component", "license", "notices", "source"]
SUFFIXES = (".exe", ".dll", ".pyd")
SHARED = ("license", "notices", "source")
FC27_STATEMENT = (
    "The Qt libraries in this program (the Qt6*.dll files and the Qt plugins under "
    "_internal\\PySide6) are separate, unmodified files as The Qt Company publishes them in "
    "PySide6_Essentials 6.12.1, loaded at run time. You may replace them with a compatible "
    "version you build or obtain yourself, under the terms of the GNU Lesser General Public "
    "License version 3.")
SOURCE_TEXT = (
    "Each component above that is licensed under the GNU General Public License (GPL) or the "
    "GNU Lesser General Public License (LGPL) is offered with its Corresponding Source. The "
    "Corresponding Source of each one is available for copying at no charge from the locations "
    "below, for as long as this release is offered. Each file named as a \"release asset\" is "
    "attached to the GitHub release that offers this installer, at the \"Source archives\" "
    "address. The ImageMagick line also names the source archives of all its delegate "
    "libraries and of its Windows build tools. The exiv2 and lxml lines also name the source "
    "archives of the libraries built into them. The certifi and httplib2 certificate "
    "lines name where to obtain the source of the components under the Mozilla Public License "
    "2.0.")
RELEASE_URL = "https://github.com/Shootquinn/variety/releases/tag/phase4-gate"


def read_map(path):
    """The map rows as dicts with the five header keys."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != HEADER:
            raise ValueError("map header %s, expected %s" % (reader.fieldnames, HEADER))
        return [dict(row) for row in reader]


def list_paths(list_file):
    """Field 0 of each non-empty line of the freeze-output list, prefixed `_internal/`."""
    out = []
    for line in Path(list_file).read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append("_internal/" + line.split("\t")[0].replace("\\", "/"))
    return out


def bundle_paths(bundle):
    """Every `*.exe`, `*.dll`, `*.pyd` under `bundle` outside `_internal`, relative, sorted."""
    bundle = Path(bundle)
    out = []
    for p in bundle.rglob("*"):
        rel = p.relative_to(bundle)
        if p.is_file() and p.suffix.lower() in SUFFIXES and rel.parts[0] != "_internal":
            out.append(rel.as_posix())
    return sorted(out)


def map_binaries(paths, rows):
    """(dict path → first matching row, [unmapped path])."""
    mapping, unmapped = {}, []
    for path in paths:
        row = next((r for r in rows if fnmatch.fnmatchcase(path, r["pattern"])), None)
        if row is None:
            unmapped.append(path)
        else:
            mapping[path] = row
    return mapping, unmapped


def _entries(row):
    return [e.strip() for e in row["notices"].split(";") if e.strip()]


def _resolve(entry, bundle, mapdir):
    if entry.startswith("bundle:"):
        return Path(bundle) / entry[len("bundle:"):]
    return Path(mapdir) / entry


def _components(rows):
    """[(component, first row)] in first-row order."""
    seen = {}
    for row in rows:
        seen.setdefault(row["component"], row)
    return list(seen.items())


def row_conflicts(rows):
    """`row conflict: <component>: <field>` for each field of `SHARED` in which a later row of
    a component differs from its first row."""
    first, out = {}, []
    for row in rows:
        base = first.setdefault(row["component"], row)
        for field in SHARED:
            line = "row conflict: %s: %s" % (row["component"], field)
            if row[field] != base[field] and line not in out:
                out.append(line)
    return out


def render(rows, mapping, bundle, mapdir):
    by_comp = {}
    for path, row in mapping.items():
        by_comp.setdefault(row["component"], []).append(path)
    out, written = [], {}
    out.append("Third-party notices for Variety for Windows")
    out.append("")
    out.append("Each section names a component of this program, its license, the binary files "
               "(EXE, DLL, PYD) of this program it covers (a component carried as Python modules "
               "or data files names none), and the license and notice texts its terms require.")
    out.append("")
    for comp, row in _components(rows):
        out.append("=== %s ===" % comp)
        out.append("License: %s" % row["license"])
        out.append("Source: %s" % row["source"])
        files = sorted(by_comp.get(comp, []))
        if files:
            out.append("Files: %s" % ", ".join(files))
        if comp.startswith("Qt"):
            out.append("")
            out.append(FC27_STATEMENT)
        for entry in _entries(row):
            key = str(_resolve(entry, bundle, mapdir).resolve()).lower()
            out.append("")
            if key in written:
                out.append("--- %s: text in section %s above ---" % (entry, written[key]))
                continue
            written[key] = comp
            out.append("--- %s ---" % entry)
            out.append(_resolve(entry, bundle, mapdir).read_text(encoding="utf-8",
                                                                 errors="replace").rstrip())
        out.append("")
    out.append("=== Source code ===")
    out.append(SOURCE_TEXT)
    out.append("")
    out.append("Source archives: %s" % RELEASE_URL)
    out.append("")
    for comp, row in _components(rows):
        if "GPL" in row["license"] or "MPL" in row["license"]:
            out.append("%s: %s" % (comp, row["source"]))
    out.append("")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    rows = read_map(args.map)
    mapdir = Path(args.map).resolve().parent
    paths = list_paths(args.list) + bundle_paths(args.bundle)
    mapping, unmapped = map_binaries(paths, rows)
    failures = ["unmapped: %s" % p for p in unmapped] + row_conflicts(rows)
    for comp, row in _components(rows):
        for entry in _entries(row):
            if not _resolve(entry, args.bundle, mapdir).is_file():
                failures.append("notice missing: %s: %s" % (comp, entry))
    for line in failures:
        print(line)
    if failures:
        print("failures: %d" % len(failures))
        return 1
    text = render(rows, mapping, args.bundle, mapdir)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print("mapped %d; unmapped 0; components %d; out %s" % (len(mapping), len(_components(rows)),
                                                            out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
