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

r"""GTK binding detector: no GTK, Cairo or D-Bus binding in the requirement lists,
the running interpreter's distributions or the frozen bundle.

Usage: ac10_grep.py [--requirements PATH]... [--venv] [--dist DIR]

- `--requirements PATH`: a requirements file (one requirement a line, `#` comments, option
  lines such as `-r` skipped) or, when the file name is `pyproject.toml`, its
  `project.dependencies`. Each entry's name is compared PEP 503 normalized with the package
  targets `pygobject`, `pycairo`, `dbus-python`.
- `--venv`: every distribution of the running interpreter (`importlib.metadata`; no process
  is started).
- `--dist DIR`: every file under DIR, one hit per file whose relative path holds a path component equal to a path target (`gi`,
  `cairo`, `dbus`, `_gi`, `_dbus_bindings`), a `.py`, `.pyc`, `.pyd` or `.dll` component whose
  text before its first `.` equals one, or a `<name>-<version>.dist-info` folder whose name is
  a package target. Without `--dist`, `DEFAULT_DIST` (`<clone>\dist\Variety\_internal`) is read
  when present (`dist: <path>`); when absent the line is `dist: not present`.

Prints `hit: <source>: <entry>` per hit and `hits: <n>`; exit 1 on any hit, else 0. Modules
inside a PyInstaller archive (`base_library.zip`, the PYZ inside the exe) are not opened.
"""

import argparse
import importlib.metadata
import os
import re
import sys
import tomllib
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
DEFAULT_DIST = CLONE / "dist" / "Variety" / "_internal"
PACKAGE_TARGETS = frozenset({"pygobject", "pycairo", "dbus-python"})
PATH_TARGETS = frozenset({"gi", "cairo", "dbus", "_gi", "_dbus_bindings"})
MODULE_SUFFIXES = (".py", ".pyc", ".pyd", ".dll")
NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def normalize(name):
    """PEP 503 normalized distribution name."""
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_entries(path):
    """The requirement strings of a requirements file or of `pyproject.toml`."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.name == "pyproject.toml":
        return list(tomllib.loads(text).get("project", {}).get("dependencies", []))
    out = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            out.append(line)
    return out


def package_hit(entry):
    m = NAME.match(entry)
    return bool(m) and normalize(m.group(1)) in PACKAGE_TARGETS


def path_hit(relpath):
    """True when a component of `relpath` names a path target (see the module docstring)."""
    for part in re.split(r"[\\/]+", str(relpath)):
        low = part.lower()
        if not low:
            continue
        if low in PATH_TARGETS:
            return True
        if low.endswith(MODULE_SUFFIXES) and low.split(".", 1)[0] in PATH_TARGETS:
            return True
        if low.endswith(".dist-info") and normalize(low[:-len(".dist-info")].split("-", 1)[0]) \
                in PACKAGE_TARGETS:
            return True
    return False


def scan_dist(root):
    """Relative paths (forward slashes) of the files under `root` that `path_hit` reports,
    sorted: one per file."""
    root = Path(root)
    hits = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            rel = (Path(dirpath) / name).relative_to(root).as_posix()
            if path_hit(rel):
                hits.append(rel)
    return sorted(hits)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--requirements", action="append", default=[], metavar="PATH")
    ap.add_argument("--venv", action="store_true")
    ap.add_argument("--dist", metavar="DIR")
    args = ap.parse_args(argv)

    hits = []
    for req in args.requirements:
        entries = requirement_entries(req)
        print("requirements: %s: %d entries" % (req, len(entries)))
        hits += ["%s: %s" % (req, e) for e in entries if package_hit(e)]
    if args.venv:
        dists = list(importlib.metadata.distributions())
        print("venv: %s: %d distributions" % (sys.prefix, len(dists)))
        for d in sorted(dists, key=lambda d: normalize(d.metadata["Name"] or "")):
            name = d.metadata["Name"] or ""
            if normalize(name) in PACKAGE_TARGETS:
                hits.append("venv: %s %s" % (name, d.version))
    dist = Path(args.dist) if args.dist else Path(DEFAULT_DIST)
    if dist.is_dir():
        print("dist: %s" % dist)
        hits += ["dist: %s" % rel for rel in scan_dist(dist)]
    elif args.dist:
        print("dist: not a folder: %s" % dist)
        return 2
    else:
        print("dist: not present")
    for h in hits:
        print("hit: %s" % h)
    print("hits: %d" % len(hits))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
