"""QB-01: the Qt shell boundary (TP-6.3a; S16r F-1 d, F-3 Qt half, F-6; W2-SE1 F-1, F-3, F-6).

AST only, no PySide6 import (CORE by the R-3 marker ruling). `scan(root)` walks
`<root>/**/*.py` and returns `(findings, members_read)`:
1. an attribute read, or a `getattr` with a constant name, on a value named `engine`, `_engine`,
   `facade`, `_facade` or `e` (a bare name or the last attribute of a chain, `self._facade.x`)
   whose name is no member of `typing.get_protocol_members(EngineFacade)`;
2. a name, import or call of `get_platform`; a call `Util.<delegate>()` of a `Util` platform
   delegate (`UTIL_DELEGATES`, `tests/core/test_engine_state.py`);
3. an `assert` statement (`python -O` removes it; the thread check raises from an `if`).
Each finding is `(file, line, text)`. `members_read` is the set of facade members read.
"""

import ast
import csv
import re
import shutil
import typing
from pathlib import Path

import pytest

from tests.core.test_engine_state import UTIL_DELEGATES
from variety.core.facade import EngineFacade

CLONE = Path(__file__).resolve().parents[2]
QT = CLONE / "variety" / "qt"
ENGINE_NAMES = {"engine", "_engine", "facade", "_facade", "e"}
MEMBERS = set(typing.get_protocol_members(EngineFacade))
MIN_MEMBERS_READ = 25


def _named(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def scan(root):
    findings, read = [], set()
    for path in sorted(Path(root).rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                if _named(node.value) in ENGINE_NAMES and isinstance(node.ctx, ast.Load):
                    if node.attr in MEMBERS:
                        read.add(node.attr)
                    else:
                        findings.append((rel, node.lineno, "engine.%s" % node.attr))
                if node.attr == "get_platform":
                    findings.append((rel, node.lineno, "get_platform"))
            elif isinstance(node, ast.Name) and node.id == "get_platform":
                findings.append((rel, node.lineno, "get_platform"))
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for a in node.names:
                    if a.name.split(".")[-1] == "get_platform":
                        findings.append((rel, node.lineno, "import get_platform"))
            elif isinstance(node, ast.Assert):
                findings.append((rel, node.lineno, "assert"))
            if isinstance(node, ast.Call):
                f, a = node.func, node.args
                if (isinstance(f, ast.Name) and f.id == "getattr" and len(a) >= 2
                        and _named(a[0]) in ENGINE_NAMES and isinstance(a[1], ast.Constant)):
                    if a[1].value in MEMBERS:
                        read.add(a[1].value)
                    else:
                        findings.append((rel, node.lineno, "getattr(engine, %r)" % a[1].value))
                elif (isinstance(f, ast.Attribute) and _named(f.value) == "Util"
                      and f.attr in UTIL_DELEGATES):
                    findings.append((rel, node.lineno, "Util.%s()" % f.attr))
    return findings, read


PLANTS = {
    "engine_read": ("def f(engine):\n    return engine.platform\n", (2, "engine.platform")),
    "get_platform": ("from variety.platform import get_platform\n", (1, "import get_platform")),
    "assert": ("def f(x):\n    assert x\n", (2, "assert")),
}


@pytest.mark.parametrize("case", ["zero", "engine_read", "get_platform", "assert"])
def test_qb01_qt_boundary(case, tmp_path):
    """QB-01 [zero] `variety/qt/**`: 0 findings and at least 25 distinct facade members read (a
    renamed parameter that blinds the scanner fails); [engine_read], [get_platform], [assert]
    a copy of the tree with one planted module → that finding, with its file and line."""
    if case == "zero":
        findings, read = scan(QT)
        assert findings == [], findings
        assert len(read) >= MIN_MEMBERS_READ, sorted(read)
        return
    root = tmp_path / "qt"
    shutil.copytree(QT, root, ignore=shutil.ignore_patterns("__pycache__"))
    source, (line, text) = PLANTS[case]
    (root / "planted.py").write_text(source, encoding="utf-8")
    findings, _read = scan(root)
    assert ("planted.py", line, text) in findings, findings


# ---- QB-02..QB-04 (TP-7.1a; QO-1; standard part E "Fixed sizes"; Manager §4a C4) --------------
# Interface this suite fixes (DECLARED, red stage S3). Each scan walks `<root>/**/*.py` and
# returns sorted `(file, line, text)` findings, `file` relative to `<root>`:
# - `owner_findings(root)`: a call `Shell(` outside `app.py`; a call `QSystemTrayIcon(`, `Tray(`
#   or `ClipboardWatcher(` outside `shell.py` (a bare name or the last attribute of a chain);
#   line 0 when the owning file holds no call of the name.
# - `fixed_sizes(root, waived)`: a call of a `SIZE_CALLS` method with a numeric literal anywhere
#   in an argument (`resize(QSize(640, 312))` counts; `resize(w.sizeHint())` does not).
# - `color_literals(root, waived)`: a `QColor(`, `QColor.<maker>(`, `QBrush(` or `QPen(` call
#   with a literal argument; a `GlobalColor` name or a short form of one (`Qt.red`, the 20
#   names of `GLOBAL_COLORS`); a `setStyleSheet` call whose text holds `#` + hex digits,
#   `rgb(`, `rgba(` or a `color` / `background` property whose value does not start with
#   `palette(`; a `setColor` / `setBrush` call with a literal argument (S4 FIX-4, C-7).
# - `waivers(csv)`: the `(file, line)` set of `tests/qt/glade_waivers.csv` rows whose `Glade id`
#   reads `variety/qt/<file>:<line>`; a waived finding is dropped.

WAIVERS = CLONE / "tests" / "qt" / "glade_waivers.csv"
OWNER = {"Shell": "app.py", "QSystemTrayIcon": "shell.py", "Tray": "shell.py",
         "ClipboardWatcher": "shell.py"}
SIZE_CALLS = {"setFixedSize", "setFixedWidth", "setFixedHeight", "setGeometry", "resize",
              "setMinimumSize", "setMaximumSize"}
COLOR_SETTERS = {"setColor", "setBrush"}
COLOR_TEXT = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(")
COLOR_PROPERTY = re.compile(r"(?<![\w-])(?:[a-z-]*color|background)\s*:(?!\s*palette\()")
COLOR_MAKERS = {"QColor", "QBrush", "QPen"}
GLOBAL_COLORS = {"color0", "color1", "black", "white", "darkGray", "gray", "lightGray", "red",
                 "green", "blue", "cyan", "magenta", "yellow", "darkRed", "darkGreen", "darkBlue",
                 "darkCyan", "darkMagenta", "darkYellow", "transparent"}
WAIVER_ID = re.compile(r"^variety/qt/(.+\.py):(\d+)$")


def _trees(root):
    for path in sorted(Path(root).rglob("*.py")):
        yield (path.relative_to(root).as_posix(),
               ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))


def _arguments(call):
    return list(call.args) + [k.value for k in call.keywords]


def _number(node):
    return (isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool))


def _literal(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)) \
        and not isinstance(node.value, bool)


def waivers(path=WAIVERS):
    waived = set()
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            m = WAIVER_ID.match((row.get("Glade id") or "").strip())
            if m:
                waived.add((m.group(1), int(m.group(2))))
    return waived


def owner_findings(root):
    findings, owned = [], set()
    for rel, tree in _trees(root):
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _named(node.func) in OWNER:
                name = _named(node.func)
                if rel == OWNER[name]:
                    owned.add(name)
                else:
                    findings.append((rel, node.lineno, "%s(" % name))
    findings += [(OWNER[name], 0, "no %s( call" % name) for name in OWNER if name not in owned]
    return sorted(findings)


def fixed_sizes(root, waived=()):
    findings = []
    for rel, tree in _trees(root):
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in SIZE_CALLS and (rel, node.lineno) not in waived
                    and any(_number(n) for a in _arguments(node) for n in ast.walk(a))):
                findings.append((rel, node.lineno, node.func.attr))
    return sorted(findings)


def color_literals(root, waived=()):
    findings = []
    for rel, tree in _trees(root):
        for node in ast.walk(tree):
            text = None
            if isinstance(node, ast.Attribute) and node.attr == "GlobalColor":
                text = "GlobalColor"
            elif (isinstance(node, ast.Attribute) and node.attr in GLOBAL_COLORS
                  and _named(node.value) == "Qt"):
                text = "GlobalColor"
            elif isinstance(node, ast.Name) and node.id == "GlobalColor":
                text = "GlobalColor"
            elif isinstance(node, ast.Call):
                f, args = node.func, _arguments(node)
                maker = isinstance(f, ast.Attribute) and _named(f.value) == "QColor"
                if (_named(f) in COLOR_MAKERS or maker) and any(_literal(a) for a in args):
                    text = "%s literal" % ("QColor" if maker else _named(f))
                elif isinstance(f, ast.Attribute) and f.attr == "setStyleSheet" and any(
                        isinstance(n, ast.Constant) and isinstance(n.value, str)
                        and (COLOR_TEXT.search(n.value) or COLOR_PROPERTY.search(n.value))
                        for a in args for n in ast.walk(a)):
                    text = "setStyleSheet color"
                elif (isinstance(f, ast.Attribute) and f.attr in COLOR_SETTERS
                      and any(_literal(a) for a in args)):
                    text = "%s literal" % f.attr
            if text is not None and (rel, node.lineno) not in waived:
                findings.append((rel, node.lineno, text))
    return sorted(findings)


def _planted_tree(tmp_path, source):
    root = tmp_path / "qt"
    shutil.copytree(QT, root, ignore=shutil.ignore_patterns("__pycache__"))
    (root / "planted.py").write_text(source, encoding="utf-8")
    return root


def test_qb02_one_owner(tmp_path):
    """QB-02: controls first, a planted module with a second `Shell(`, `QSystemTrayIcon(`,
    `Tray(` and `ClipboardWatcher(` → 1 hit each, with its line. Then `variety/qt/**`: `Shell(`
    is called in `app.py` and nowhere else; the other three in `shell.py` and nowhere else."""
    root = _planted_tree(tmp_path, "s = Shell(e, u, p, sched, app)\n"
                                   "icon = QtWidgets.QSystemTrayIcon()\n"
                                   "tray = Tray(e, u, p)\n"
                                   "watcher = clipboard.ClipboardWatcher(e, c, sched)\n")
    planted = [f for f in owner_findings(root) if f[0] == "planted.py"]
    assert planted == [("planted.py", 1, "Shell("), ("planted.py", 2, "QSystemTrayIcon("),
                       ("planted.py", 3, "Tray("), ("planted.py", 4, "ClipboardWatcher(")]
    findings = owner_findings(QT)
    assert findings == [], findings


def test_qb03_fixed_sizes(tmp_path):
    """QB-03 (invariant at `f0fece5`): controls first, three planted calls → 3 hits, a call
    sized from `sizeHint()` → none, and a waiver row for one planted line → 2 hits. Then
    `variety/qt/**` with the waivers of `tests/qt/glade_waivers.csv`: 0 hits."""
    root = _planted_tree(tmp_path, "w.setFixedSize(320, 160)\n"
                                   "w.resize(QSize(640, 312))\n"
                                   "w.setMinimumSize(width, 200)\n"
                                   "w.resize(w.sizeHint())\n")
    planted = [f for f in fixed_sizes(root) if f[0] == "planted.py"]
    assert planted == [("planted.py", 1, "setFixedSize"), ("planted.py", 2, "resize"),
                       ("planted.py", 3, "setMinimumSize")]
    rows = tmp_path / "waivers.csv"
    rows.write_text("Glade id,reason,NR-4 clause,approver,sub-task\n"
                    "scroll_tip,r,c,a,6.4a\n"
                    "variety/qt/planted.py:2,r,c,a,7.1a\n", encoding="utf-8")
    assert waivers(rows) == {("planted.py", 2)}
    waived = [f for f in fixed_sizes(root, waivers(rows)) if f[0] == "planted.py"]
    assert [line for _file, line, _text in waived] == [1, 3], waived
    findings = fixed_sizes(QT, waivers())
    assert findings == [], findings


def test_qb04_color_literals(tmp_path):
    """QB-04 (invariant at the red stage): controls first, seven plants → 7 hits (a `QColor`
    literal, a `Qt.GlobalColor` member, a style sheet with `#` + hex digits and `rgb(`, a
    `QPalette.setColor` literal; S4 FIX-4: the short form `Qt.red`, a `QBrush` literal, a
    style sheet with a named color); a `QColor` built from option values, a style sheet with
    no color and one with `color: palette(text)` → none. Then `variety/qt/**` with the
    waivers: 0 hits."""
    root = _planted_tree(tmp_path, "a = QColor('#202020')\n"
                                   "b = Qt.GlobalColor.red\n"
                                   "w.setStyleSheet('color: #fff; background: rgb(1, 2, 3)')\n"
                                   "palette.setColor(QPalette.ColorRole.Window, 0x202020)\n"
                                   "e = Qt.red\n"
                                   "brush = QBrush('red')\n"
                                   "w.setStyleSheet('border-color: red')\n"
                                   "c = QColor(*options.quotes_text_color)\n"
                                   "d = QColor(options.quotes_bg_color)\n"
                                   "w.setStyleSheet('font-weight: bold')\n"
                                   "w.setStyleSheet('color: palette(text)')\n")
    planted = [f for f in color_literals(root) if f[0] == "planted.py"]
    assert planted == [("planted.py", 1, "QColor literal"), ("planted.py", 2, "GlobalColor"),
                       ("planted.py", 3, "setStyleSheet color"),
                       ("planted.py", 4, "setColor literal"), ("planted.py", 5, "GlobalColor"),
                       ("planted.py", 6, "QBrush literal"),
                       ("planted.py", 7, "setStyleSheet color")], planted
    findings = color_literals(QT, waivers())
    assert findings == [], findings
