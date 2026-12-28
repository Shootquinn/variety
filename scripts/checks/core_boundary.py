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

"""The Core-boundary list: modules that must import without a GUI toolkit.

Stdlib only. One literal, `CORE_BOUNDARY` (globs relative to the clone root). Read by
tests/core/test_import_guard.py (AG-01, AG-03, AG-05), scripts/checks/no_windows_literals.py
(NL-01) and scripts/checks/check_clean_venv_import.py, which import this module as a sibling.

Excluded by name (`EXCLUDED`): none (the GTK helpers file is gone from the tree).
`variety/QuoteWriter.py` (Pillow) is on the list through the `variety/host.py` import.

`TOOLKIT_ROOTS` and `GTK_MODULES` (imported by tests/core/test_import_guard.py) are what the
AG-01 toolkit scan bans; the `GTK_MODULES` files are gone and the names stay banned.
`IMPORT_SITE_EXCLUSIONS` {(relative path, imported module): reason} names single import sites
the scan skips, each with its reason; empty since the deferred GTK import of `variety.main`
was removed.

Command line (CB-01): `core_boundary.py [ROOT]` runs the AG-01 toolkit scan over
`boundary_files(ROOT)` (default the clone), prints `<path>:<line>: forbidden import <name>`
per hit, one line per import-site exclusion with its reason, then `checked: <n> files`.
Exit 1 on a hit, 2 on a ROOT that is not a directory, else 0.

`KNOWN_IMPORT_FAILURES`: modules on the list that may fail to import, {module: reason};
AG-03 [boundary] and the clean-venv script require exactly this failure set.
"""

import ast
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]

CORE_BOUNDARY = (
    "variety/core/**/*.py",
    "variety/platform/__init__.py",
    "variety/platform/base.py",
    "variety/platform/fake.py",
    "variety/Options.py",
    "variety/Util.py",
    "variety/profile.py",
    "variety/VarietyOptionParser.py",
    "variety/AttrDict.py",
    "variety/Texts.py",
    "variety/DominantColors.py",
    "variety/ImageFetcher.py",
    "variety/QuotesEngine.py",
    "variety/plugins/**/*.py",
    "jumble/**/*.py",
    "variety_lib/varietyconfig.py",
    "variety/__init__.py",
    "variety/host.py",
    "variety/headless.py",
    "variety/QuoteWriter.py",
)

EXCLUDED = ()

TOOLKIT_ROOTS = ("gi", "dbus", "cairo", "PySide6", "shiboken6")
GTK_MODULES = ("variety.VarietyWindow", "variety.indicator", "variety.ThumbsManager",
               "variety.ThumbsWindow", "variety.gtk_main", "variety_lib.Builder")

IMPORT_SITE_EXCLUSIONS = {}

# Empty: the three quote plugins import `gettext` from the standard `gettext` module.
KNOWN_IMPORT_FAILURES = {}


def boundary_files(root=CLONE):
    """Absolute paths of the Core-boundary list under `root`, sorted, `EXCLUDED` left out."""
    root = Path(root)
    found = set()
    for pattern in CORE_BOUNDARY:
        found.update(p for p in root.glob(pattern) if p.is_file())
    return sorted(p for p in found if p.relative_to(root).as_posix() not in EXCLUDED)


def module_name(path, root=CLONE):
    """Dotted module name of `path` under `root`; a package `__init__` gives the package."""
    parts = list(Path(path).relative_to(root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def boundary_modules(root=CLONE):
    """Dotted names of `boundary_files(root)`, same order and length."""
    return [module_name(p, root) for p in boundary_files(root)]


def site_excluded(rel, name):
    """True when the import of `name` in `rel` (clone-relative, posix) is a named exclusion."""
    return (rel, name) in IMPORT_SITE_EXCLUSIONS


def _module_hit(name, modules):
    return any(name == m or name.startswith(m + ".") for m in modules)


def toolkit_hits(path, rel):
    """[(line, name)] of toolkit-root or GTK-module imports in one file (AG-01's three forms:
    `import <m>`, `from <m> import ...`, `from <parent> import <leaf>`), bodies included."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names, leaves = [a.name for a in node.names], []
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names, leaves = [node.module], [node.module + "." + a.name for a in node.names]
        else:
            continue
        found = [n for n in names
                 if n.split(".")[0] in TOOLKIT_ROOTS or _module_hit(n, GTK_MODULES)]
        if not found:
            found = [n for n in leaves if _module_hit(n, GTK_MODULES)]
        hits.extend((node.lineno, n) for n in found)
    return hits


def main(argv):
    root = Path(argv[0]).resolve() if argv else CLONE
    if not root.is_dir():
        print("not a directory: %s" % root, file=sys.stderr)
        return 2
    files = boundary_files(root)
    bad = 0
    for path in files:
        rel = path.relative_to(root).as_posix()
        for line, name in toolkit_hits(path, rel):
            if site_excluded(rel, name):
                print("excluded: %s:%d: %s (%s)" % (rel, line, name,
                                                    IMPORT_SITE_EXCLUSIONS[(rel, name)]))
            else:
                print("%s:%d: forbidden import %s" % (rel, line, name))
                bad += 1
    print("checked: %d files" % len(files))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
