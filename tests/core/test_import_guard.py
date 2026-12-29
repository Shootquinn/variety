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

"""IG-01, IG-02: the static import guard over variety/core.

The AG cases below extend the banned list (ctypes, winreg, winrt, msvcrt, _winapi)
and the scanned tree. The scan is static (AST), so a deferred import inside a
function body is found whether or not a gi stub is installed.

A second list, `BANNED_MODULES`, matches whole
modules (`variety.QuoteWriter`, `variety_lib.helpers`, `variety.VarietyWindow`)
in three forms: `import <m>`, `from <m> import ...` and `from <parent> import <leaf>`;
a submodule of a listed module matches too. QW-03 (tests/core/test_imaging.py) is
its known-bad.
"""

import ast
import json
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CORE = CLONE / "variety" / "core"
BANNED = ("gi", "dbus", "cairo", "PySide6", "shiboken6")
BANNED_MODULES = ("variety.QuoteWriter", "variety_lib.helpers", "variety.VarietyWindow")


def _module_hit(name, banned_modules):
    return any(name == m or name.startswith(m + ".") for m in banned_modules)


def scan(root, banned=BANNED, banned_modules=BANNED_MODULES):
    """Return (modules scanned, [(relative path, line, imported name)]). `banned` matches
    roots; `banned_modules` matches whole module names, the `from <parent> import <leaf>`
    leaf included."""
    hits = []
    modules = sorted(Path(root).rglob("*.py"))
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
                leaves = []
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
                leaves = [node.module + "." + a.name for a in node.names]
            else:
                continue
            found = [n for n in names
                     if n.split(".")[0] in banned or _module_hit(n, banned_modules)]
            if not found:
                found = [n for n in leaves if _module_hit(n, banned_modules)]
            for name in found:
                hits.append((path.relative_to(CLONE).as_posix(), node.lineno, name))
    return len(modules), hits


def test_ig01_core_imports_no_toolkit():
    """IG-01: no gi, dbus, cairo, PySide6, shiboken6 import, and no import of a
    `BANNED_MODULES` module, anywhere in variety/core (bodies included)."""
    n, hits = scan(CORE)
    assert n >= 1, "0 modules scanned under %s" % CORE
    assert hits == []


def test_ig02_planted_deferred_import_reported():
    """IG-02 (known-bad): a planted `def f(): import PySide6` is reported by IG-01's checker."""
    if not CORE.is_dir():
        pytest.fail("variety/core missing: nothing to plant into")
    bad = CORE / "_bad_guard.py"
    assert not bad.exists(), "%s left over from an earlier run" % bad
    try:
        bad.write_text("def f():\n    import PySide6\n", encoding="utf-8")
        n, hits = scan(CORE)
    finally:
        bad.unlink(missing_ok=True)
    assert ("variety/core/_bad_guard.py", 2, "PySide6") in hits, hits
    assert not bad.exists()


# ------------------------------------------------------------------ core boundary
# AG-01..AG-05. Checker members:
# - in `scripts/checks/core_boundary.py` (stdlib), imported below inside
#   `try/except ImportError`: `CORE_BOUNDARY` (the core boundary list, one
#   literal of globs; QuoteWriter and helpers excluded by name), `boundary_files()` (absolute
#   paths of the list, sorted), `boundary_modules()` (their dotted names, package `__init__`
#   → package), `KNOWN_IMPORT_FAILURES` ({module: reason});
# - from core_boundary: `TOOLKIT_ROOTS` (gi, dbus, cairo, PySide6, shiboken6),
#   `GTK_MODULES` (variety.VarietyWindow, variety.indicator, variety.ThumbsManager,
#   variety.ThumbsWindow, variety.gtk_main, variety_lib.Builder), `site_excluded(rel, name)`;
# - in this module: `PLATFORM_ROOTS` (ctypes, winreg, winrt, msvcrt, _winapi), `scan_files(paths, banned, banned_modules)` (IG-01's three forms over
#   given files), `sys_platform_findings(paths)` ([(rel path, line, function)] of
#   `sys.platform` comparisons outside the selector and `AG05_EXCLUSIONS`),
#   `stub_findings(root)` ([reason] for a gi stub under `root`: a `tests/_stubs/` directory,
#   a `tests/conftest.py` importing `gi_stub` or calling `gi_stub.install()`).
# Until they exist each case fails naming the missing member.

import os
import subprocess
import sys

try:
    from scripts.checks.core_boundary import (  # read through _guard
        CORE_BOUNDARY, GTK_MODULES, KNOWN_IMPORT_FAILURES, TOOLKIT_ROOTS, boundary_files,
        boundary_modules, site_excluded)
except ImportError:
    pass

PY = sys.executable

PLATFORM_ROOTS = ("ctypes", "winreg", "winrt", "msvcrt", "_winapi")

# AG-05: the selector is the one place a `sys.platform` comparison belongs; named exclusions
# {(rel path, function): reason}.
AG05_SELECTOR = "variety/platform/__init__.py"
AG05_EXCLUSIONS = {
    ("variety/Util.py", "superuser_exec"):
        "one caller, variety/qt/preferences/customize.py on_fix; raises PlatformUnsupported on"
        " win32; the function stays in Util",
}


def _rel_or_abs(path):
    p = Path(path).resolve()
    try:
        return p.relative_to(CLONE).as_posix()
    except ValueError:
        return p.as_posix()


def _import_hits(tree, banned, banned_modules):
    """IG-01's three forms: `import <m>`, `from <m> import ...`, `from <parent> import <leaf>`."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
            leaves = []
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
            leaves = [node.module + "." + a.name for a in node.names]
        else:
            continue
        found = [n for n in names
                 if n.split(".")[0] in banned or _module_hit(n, banned_modules)]
        if not found:
            found = [n for n in leaves if _module_hit(n, banned_modules)]
        for name in found:
            yield node.lineno, name


def scan_files(paths, banned, banned_modules):
    """[(path relative to the clone, or absolute outside it, line, imported name)] over `paths`."""
    hits = []
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
        hits.extend((_rel_or_abs(path), line, name)
                    for line, name in _import_hits(tree, tuple(banned), tuple(banned_modules)))
    return hits


def _is_sys_platform(node):
    return (isinstance(node, ast.Attribute) and node.attr == "platform"
            and isinstance(node.value, ast.Name) and node.value.id == "sys")


def _platform_comparison(node):
    if isinstance(node, ast.Compare):
        return any(_is_sys_platform(n) for n in [node.left, *node.comparators])
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "startswith" and _is_sys_platform(node.func.value))


def sys_platform_findings(paths):
    """[(rel path, line, enclosing function or "<module>")] of `sys.platform` comparisons
    (a Compare with `sys.platform` on either side, `sys.platform.startswith(...)`) outside
    the selector and `AG05_EXCLUSIONS`."""
    findings = []
    for path in paths:
        rel = _rel_or_abs(path)
        if rel == AG05_SELECTOR:
            continue
        tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))

        def visit(node, func):
            for child in ast.iter_child_nodes(node):
                inner = func
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    inner = child.name
                if _platform_comparison(child) and (rel, inner) not in AG05_EXCLUSIONS:
                    findings.append((rel, child.lineno, inner))
                visit(child, inner)

        visit(tree, "<module>")
    return findings


def stub_findings(root):
    """[reason] for a gi stub under `root`: a `tests/_stubs/` directory; a `tests/conftest.py`
    that imports `gi_stub` or calls `gi_stub.install()` (AST)."""
    root = Path(root)
    found = []
    if (root / "tests" / "_stubs").exists():
        found.append("tests/_stubs/ exists")
    conftest = root / "tests" / "conftest.py"
    if conftest.is_file():
        tree = ast.parse(conftest.read_text(encoding="utf-8"), filename=str(conftest))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
                if any(n.split(".")[-1] == "gi_stub" for n in names):
                    found.append("tests/conftest.py:%d imports gi_stub" % node.lineno)
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr == "install" and isinstance(node.func.value, ast.Name)
                  and node.func.value.id == "gi_stub"):
                found.append("tests/conftest.py:%d calls gi_stub.install()" % node.lineno)
    return found


# AG-01 [boundary-platform] list anchors: files the boundary list must hold.
AG01_ANCHORS = ("variety/Util.py", "variety/Options.py", "variety/platform/fake.py",
                "variety/core/engine.py", "jumble/Jumble.py", "variety_lib/varietyconfig.py",
                "variety/plugins/IQuoteSource.py")
# No absent-file list: the two files it named are in the removal list and
# RM-01 [gone] holds their absence.


def _guard(name):
    g = globals()
    assert name in g, "import guard: %s missing" % name
    return g[name]


def _core_files():
    return sorted(CORE.rglob("*.py"))


def _boundary_outside_core():
    return [p for p in _guard("boundary_files")()
            if CORE not in Path(p).resolve().parents]


@pytest.mark.parametrize("scope", ["core", "boundary-toolkit", "boundary-platform"])
def test_ag01_static_guard(scope):
    """AG-01: [core] variety/core/**: no toolkit or platform root, no GTK module, no
    QuoteWriter / variety_lib.helpers; [boundary-toolkit] the Core-boundary list outside
    variety/core: no toolkit root, no GTK module; [boundary-platform] same list: no
    platform root. `Util.py`'s `from variety.platform import ...` is not banned."""
    scan_files = _guard("scan_files")
    toolkit, platform, gtk = (_guard("TOOLKIT_ROOTS"), _guard("PLATFORM_ROOTS"),
                              _guard("GTK_MODULES"))
    if scope == "core":
        paths = _core_files()
        hits = scan_files(paths, tuple(toolkit) + tuple(platform),
                          tuple(gtk) + ("variety.QuoteWriter", "variety_lib.helpers"))
    elif scope == "boundary-toolkit":
        paths = _boundary_outside_core()
        hits = [h for h in scan_files(paths, toolkit, gtk)
                if not _guard("site_excluded")(h[0], h[2])]  # import-site exclusion
    else:
        paths = _guard("boundary_files")()
        hits = scan_files(paths, platform, ())
        _ag01_list_anchors(paths)
    assert len(paths) >= 1, "0 files in scope %s" % scope
    assert hits == [], hits


def _ag01_list_anchors(paths):
    """Every `CORE_BOUNDARY` entry matches a file; the anchors are in the list and
    no file under `variety/platform/windows/` is; `boundary_modules()` is the dotted form,
    same length."""
    empty = [e for e in _guard("CORE_BOUNDARY") if not list(CLONE.glob(e))]
    assert empty == [], "CORE_BOUNDARY entries matching no file: %s" % empty
    rels = [Path(p).resolve().relative_to(CLONE).as_posix() for p in paths]
    missing = [a for a in AG01_ANCHORS if a not in rels]
    assert missing == [], "boundary_files() lacks %s" % missing
    present = [r for r in rels if r.startswith("variety/platform/windows/")]
    assert present == [], "boundary_files() holds excluded %s" % present
    dotted = []
    for r in rels:
        d = r[:-len(".py")].replace("/", ".")
        dotted.append(d[:-len(".__init__")] if d.endswith(".__init__") else d)
    mods = list(_guard("boundary_modules")())
    assert mods == dotted and len(mods) == len(paths), (mods, dotted)


_AG02_PLANTS = {
    "gi": ("import gi\n", 1, "gi"),
    "winreg": ("import winreg\n", 1, "winreg"),
    "PySide6_deferred": ("def f():\n    import PySide6\n", 2, "PySide6"),
    "VarietyWindow": ("from variety import VarietyWindow\n", 1, "variety.VarietyWindow"),
}


@pytest.mark.parametrize("case", ["gi", "winreg", "PySide6_deferred", "VarietyWindow", "boundary"])
def test_ag02_planted(case, tmp_path):
    """AG-02 (known-bad): `variety/core/_bad.py` with `import gi`, `import winreg`, a
    deferred `import PySide6`, `from variety import VarietyWindow` → each flagged by the
    [core] scope; [boundary] a tmp_path copy of variety/platform/fake.py with `import ctypes`
    appended → flagged by the [boundary-platform] scope."""
    scan_files = _guard("scan_files")
    toolkit, platform, gtk = (_guard("TOOLKIT_ROOTS"), _guard("PLATFORM_ROOTS"),
                              _guard("GTK_MODULES"))
    if case == "boundary":
        fake = CLONE / "variety" / "platform" / "fake.py"
        copy = tmp_path / "fake.py"
        src = fake.read_text(encoding="utf-8")
        copy.write_text(src.rstrip("\n") + "\nimport ctypes\n", encoding="utf-8")
        line = len(copy.read_text(encoding="utf-8").splitlines())
        hits = scan_files([copy], platform, ())
        assert [(h[1], h[2]) for h in hits] == [(line, "ctypes")], hits
        return
    text, line, name = _AG02_PLANTS[case]
    bad = CORE / "_bad.py"
    assert not bad.exists(), "%s left over from an earlier run" % bad
    try:
        bad.write_text(text, encoding="utf-8")
        hits = scan_files(_core_files(), tuple(toolkit) + tuple(platform),
                          tuple(gtk) + ("variety.QuoteWriter", "variety_lib.helpers"))
    finally:
        bad.unlink(missing_ok=True)
    assert ("variety/core/_bad.py", line, name) in hits, hits
    assert not bad.exists()


_AG03_PROBE = r'''
import importlib, json, sys
sys.path.insert(0, sys.argv[1])
for extra in sys.argv[4:]:
    sys.path.insert(0, extra)
mods = json.loads(sys.argv[2])
plant = sys.argv[3]
failed = []
for m in mods:
    try:
        importlib.import_module(m)
    except Exception as e:
        failed.append((m, repr(e)))
if plant:
    importlib.import_module(plant)
roots = ("gi", "dbus", "cairo", "PySide6", "shiboken6", "winrt")
found = sorted({k.split(".")[0] for k in sys.modules if k.split(".")[0] in roots})
out = {"failed": failed, "found": found,
       "windows_backend": "variety.platform.windows" in sys.modules}
if "variety.platform" in sys.modules:
    from variety.platform import get_platform
    out["platform"] = type(get_platform()).__name__
    out["windows_backend"] = "variety.platform.windows" in sys.modules
print(json.dumps(out))
'''


def _ag03_run(modules, plant="", extra_path=()):
    env = dict(os.environ, VARIETY_PLATFORM="fake")
    r = subprocess.run([PY, "-I", "-c", _AG03_PROBE, str(CLONE), json.dumps(modules), plant,
                        *map(str, extra_path)], capture_output=True, text=True, env=env,
                       timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("case", ["core", "planted", "boundary"])
def test_ag03_runtime_guard(case, tmp_path):
    """AG-03: `py -I` subprocess, VARIETY_PLATFORM=fake. [core] every variety/core module
    imports and no gi, dbus, cairo, PySide6, shiboken6, winrt in sys.modules; [planted] a
    `gi` package on sys.path imported with importlib → reported; [boundary] every
    Core-boundary module (QuoteWriter, helpers excluded) → none of those roots, and
    get_platform() → FakePlatform with no variety.platform.windows in sys.modules; the set of
    modules that fail to import equals `KNOWN_IMPORT_FAILURES`, each an ImportError naming
    gettext and locale. The Windows roots are checked statically only (AG-01)."""
    core_modules = sorted("variety.core." + p.relative_to(CORE).with_suffix("").as_posix()
                          .replace("/", ".") for p in _core_files() if p.name != "__init__.py")
    if case == "core":
        out = _ag03_run(core_modules)
        assert out["failed"] == [] and out["found"] == [], out
    elif case == "planted":
        (tmp_path / "gi").mkdir()
        (tmp_path / "gi" / "__init__.py").write_text("", encoding="utf-8")
        out = _ag03_run(core_modules, plant="gi", extra_path=(tmp_path,))
        assert out["found"] == ["gi"], out
    else:
        known = set(_guard("KNOWN_IMPORT_FAILURES"))
        out = _ag03_run(list(_guard("boundary_modules")()))
        failed = {m for m, _ in out["failed"]}
        assert failed == known, ("import failures != KNOWN_IMPORT_FAILURES", out["failed"])
        wrong = [(m, e) for m, e in out["failed"]
                 if not (e.startswith("ImportError") and "gettext" in e and "locale" in e)]
        assert wrong == [], wrong
        assert out["found"] == [], out
        assert out.get("platform") == "FakePlatform" and not out["windows_backend"], out


@pytest.mark.parametrize("case", ["removed", "planted"])
def test_ag04_gi_stub_removed(case, tmp_path):
    """AG-04 (`test_gi_stub_removed`): [removed] no tests/_stubs/, tests/conftest.py imports
    no gi_stub and calls no install() (AST), and the core imports in a `py -I` subprocess
    with no conftest; [planted] the same checker on a tmp_path tree holding
    tests/_stubs/gi_stub.py and a conftest that installs it → both reported."""
    stub_findings = _guard("stub_findings")
    if case == "removed":
        assert stub_findings(CLONE) == []
        r = subprocess.run([PY, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); "
                            "import variety.core.engine, variety.core.commands, "
                            "variety.core.imaging", str(CLONE)],
                           capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, VARIETY_PLATFORM="fake"))
        assert r.returncode == 0, r.stderr
    else:
        (tmp_path / "tests" / "_stubs").mkdir(parents=True)
        (tmp_path / "tests" / "_stubs" / "gi_stub.py").write_text("def install():\n    pass\n",
                                                                  encoding="utf-8")
        (tmp_path / "tests" / "conftest.py").write_text(
            "from tests._stubs import gi_stub\ngi_stub.install()\n", encoding="utf-8")
        assert len(stub_findings(tmp_path)) >= 2, stub_findings(tmp_path)


@pytest.mark.parametrize("case", ["zero", "planted"])
def test_ag05_sys_platform(case, tmp_path):
    """AG-05: [zero] every `sys.platform` comparison in the Core-boundary list lies in
    variety/platform/__init__.py or `AG05_EXCLUSIONS` (`Util.superuser_exec`, whose GTK
    Preferences caller is removed); [planted] a tmp_path module with
    `if sys.platform == "win32": pass` → flagged."""
    findings = _guard("sys_platform_findings")
    if case == "zero":
        assert findings(_guard("boundary_files")()) == []
    else:
        bad = tmp_path / "bad_platform.py"
        bad.write_text('import sys\n\n\ndef f():\n    if sys.platform == "win32":\n        pass\n',
                       encoding="utf-8")
        hits = findings([bad])
        assert [h[1] for h in hits] == [5], hits


# ------------------------------------------------------------------ IG-10
# The import guard over the whole package. Scope: every `.py` under
# `variety/` and `variety_lib/`. Banned at any depth: `gi`, `dbus`, `cairo`. The files of
# `tests/checks/gtk_removal_list.txt` that exist are the scan's one exclusion set; after
# the GTK removal none exists (RM-01 [gone] asserts none).

IG10_ROOTS = ("gi", "dbus", "cairo")
IG10_PACKAGES = ("variety", "variety_lib")
IG10_LIST = CLONE / "tests" / "checks" / "gtk_removal_list.txt"
IG10_LIST_LENGTH = 19
IG10_PROBE = CLONE / "tests" / "core" / "fixtures" / "ig10_import_probe.py"
IG10_CHILD = CLONE / "tests" / "_harness" / "child.py"
# The one import of a list module from a kept file while the list's files exist: the
# deferred import inside `variety.main`, removed with the list's files.
IG10_KEPT_IMPORTERS = {("variety/__init__.py", "variety.gtk_main")}
# Modules [runtime] does not import, each with its reason; [static] scans them.
# `variety/CalibrateDominantColors.py:6-9` is an upstream command-line script with no
# `__main__` test: at import it lists the folder `sys.argv[1]` names.
IG10_RUNTIME_SKIP = {
    "variety.CalibrateDominantColors": "script body at module level; reads sys.argv[1]",
}


def removal_list():
    """The clone-relative posix paths of `tests/checks/gtk_removal_list.txt`, in file order."""
    assert IG10_LIST.is_file(), "tests/checks/gtk_removal_list.txt missing"
    return [line.strip() for line in IG10_LIST.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def package_scope(root=CLONE, excluded=()):
    """Every `.py` under `<root>/variety` and `<root>/variety_lib`, sorted, less the
    root-relative posix paths of `excluded`."""
    root = Path(root)
    found = []
    for package in IG10_PACKAGES:
        found.extend(p for p in (root / package).rglob("*.py")
                     if "__pycache__" not in p.parts
                     and p.relative_to(root).as_posix() not in excluded)
    return sorted(found)


def _dotted(rel):
    name = rel[:-len(".py")].replace("/", ".")
    return name[:-len(".__init__")] if name.endswith(".__init__") else name


@pytest.mark.parametrize("case", ["static", "list", "runtime", "planted"])
def test_ig10_package_guard(case, tmp_path):
    """IG-10. [static] the scan over `variety/**` and `variety_lib/**` less the
    list's existing files: 0 imports of gi, dbus, cairo, bodies included; [list] the list
    holds 19 paths, all of them exist or none does, each existing one holds a banned import,
    imports a list module or has no importer in the package, every banned import of the
    package lies in a list file, and the kept files import a list module at
    `IG10_KEPT_IMPORTERS` alone (at no site once the files are gone); [runtime] a
    `child.py` child imports every module of the scope less `IG10_RUNTIME_SKIP`: no import
    fails and `sys.modules` holds none of the three; [planted] a scratch package with a
    deferred `import gi` in a function body → reported with its line."""
    scan_files = _guard("scan_files")
    if case == "planted":
        (tmp_path / "variety" / "sub").mkdir(parents=True)
        (tmp_path / "variety_lib").mkdir()
        (tmp_path / "variety" / "clean.py").write_text("import os\n", encoding="utf-8")
        bad = tmp_path / "variety" / "sub" / "late.py"
        bad.write_text("def f():\n    import gi\n    return gi\n", encoding="utf-8")
        hits = scan_files(package_scope(tmp_path), IG10_ROOTS, ())
        assert [(Path(h[0]).name, h[1], h[2]) for h in hits] == [("late.py", 2, "gi")], hits
        return
    listed = removal_list()
    existing = [p for p in listed if (CLONE / p).is_file()]
    kept = package_scope(excluded=existing)
    assert len(kept) >= 100, "package scope holds %d files" % len(kept)
    if case == "static":
        assert scan_files(kept, IG10_ROOTS, ()) == []
    elif case == "list":
        assert len(listed) == IG10_LIST_LENGTH and len(set(listed)) == len(listed), listed
        assert len(existing) in (0, len(listed)), sorted(set(listed) - set(existing))
        every = package_scope()
        holders = {h[0] for h in scan_files(every, IG10_ROOTS, ())}
        assert holders <= set(existing), sorted(holders - set(existing))
        modules = tuple(_dotted(p) for p in listed)
        importers = scan_files(every, (), modules)
        imported = {h[2] for h in importers}
        serving = {h[0] for h in importers}
        idle = [p for p in existing
                if p not in holders and p not in serving and _dotted(p) in imported]
        assert idle == [], "list files with no GTK import that a module imports: %s" % idle
        outside = {(h[0], h[2]) for h in importers if h[0] not in listed}
        assert outside == (IG10_KEPT_IMPORTERS if existing else set()), sorted(outside)
    else:
        names = [_dotted(p.relative_to(CLONE).as_posix()) for p in kept]
        missing = sorted(set(IG10_RUNTIME_SKIP) - set(names))
        assert missing == [], "IG10_RUNTIME_SKIP names no module of the scope: %s" % missing
        names = [n for n in names if n not in IG10_RUNTIME_SKIP]
        listing = tmp_path / "modules.json"
        listing.write_text(json.dumps(names), encoding="utf-8")
        r = subprocess.run([PY, str(IG10_CHILD), str(IG10_PROBE), str(listing)],
                           capture_output=True, text=True, timeout=240, cwd=str(CLONE),
                           env=dict(os.environ, VARIETY_PLATFORM="fake"))
        assert r.returncode == 0, r.stderr[-3000:]
        out = json.loads(r.stdout.strip().splitlines()[-1])
        assert out["failed"] == [], out["failed"]
        assert out["found"] == [] and out["imported"] == len(names), out
