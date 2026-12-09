"""The Core-boundary list (Design Notes, "Core boundary"; TP-3.3; SWE S14 C-49, C-50).

Stdlib only. One literal, `CORE_BOUNDARY` (globs relative to the clone root). Read by
tests/core/test_import_guard.py (AG-01, AG-03, AG-05), scripts/checks/no_windows_literals.py
(NL-01) and scripts/checks/check_clean_venv_import.py, which import this module as a sibling.

Excluded by name (`EXCLUDED`): `variety/QuoteWriter.py` (until 6.2) and
`variety_lib/helpers.py` (until the `show_uri` removal).

`KNOWN_IMPORT_FAILURES`: modules on the list that may fail to import, {module: reason};
AG-03 [boundary] and the clean-venv script require exactly this failure set.
"""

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
    "variety/display_modes.py",
    "variety/DominantColors.py",
    "variety/ImageFetcher.py",
    "variety/QuotesEngine.py",
    "variety/plugins/**/*.py",
    "jumble/**/*.py",
    "variety_lib/varietyconfig.py",
)

EXCLUDED = ("variety/QuoteWriter.py", "variety_lib/helpers.py")

_GETTEXT = "D-13-6/7: `from locale import gettext` (POSIX-only); fixed at 5.4"

KNOWN_IMPORT_FAILURES = {
    "variety.plugins.builtin.quotes.CustomUnixCommand": _GETTEXT,
    "variety.plugins.builtin.quotes.FortuneSource": _GETTEXT,
    "variety.plugins.builtin.quotes.UrbanDictionarySource": _GETTEXT,
}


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
