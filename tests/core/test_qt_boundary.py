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
#   line 0 when the owning file holds no call of the name. From `[7.1a2] fix` 2 (S6r; W2-SE1
#   F-1 d, F-9, N-4): a call `QTimer(` outside `scheduler.py`; a call `singleShot(` anywhere;
#   a call `_blocking.run_modal(` or a bare `run_modal(` outside `shell.py`; an attribute
#   read `.shell` on a value named `ui_port`, `_ui_port` or `port` outside `ui_port.py`.
# - `shell_builders(roots)`: over `tests/qt/**` and `scripts/qt/**`, a call `Shell(` outside
#   `_builder.py`; line 0 when no `_builder.py` holds one.
# - `fixed_sizes(root, waived)`: a call of a `SIZE_CALLS` method with a numeric literal anywhere
#   in an argument (`resize(QSize(640, 312))` counts; `resize(w.sizeHint())` does not).
# - `color_literals(root, waived)`: a `QColor(`, `QColor.<maker>(`, `QBrush(` or `QPen(` call
#   with a literal argument; a `GlobalColor` name or a short form of one (`Qt.red`, the 20
#   names of `GLOBAL_COLORS`); a `setStyleSheet` call whose text holds `#` + hex digits,
#   `rgb(`, `rgba(` or a `color` / `background` property whose value does not start with
#   `palette(`; a `setColor` / `setBrush` call with a literal argument (S4 FIX-4, C-7).
# - `waivers(csv)`: the `(file, line, call)` set of `tests/qt/glade_waivers.csv` rows whose
#   `Glade id` reads `variety/qt/<file>:<line>:<call>` (S6r; W2-SE1 F-9); a row waives that
#   call on that line alone. `call` is the method name of a size finding and the first word
#   of a color finding's text (`QColor`, `GlobalColor`, `setStyleSheet`, `setColor`).
# - `waivable(root)`: the `(file, line, call)` set of every size and color finding with no
#   waiver applied (GW-01 [stale] reads it).

WAIVERS = CLONE / "tests" / "qt" / "glade_waivers.csv"
TESTS_QT = CLONE / "tests" / "qt"
SCRIPTS_QT = CLONE / "scripts" / "qt"
OWNER = {"Shell": "app.py", "QSystemTrayIcon": "shell.py", "Tray": "shell.py",
         "ClipboardWatcher": "shell.py", "QTimer": "scheduler.py",
         # TP-7.1d window route: a top-level window class is constructed in `shell.py` only
         "AboutDialog": "shell.py", "WelcomeDialog": "shell.py", "PreferencesDialog": "shell.py",
         "PrivacyNoticeDialog": "shell.py",
         # TP-8.3 `[8.3a3]`: the thumbnail window is built by the `Shell` alone
         "ThumbsWindow": "shell.py",
         # TP-8.3 `[8.3] fix` (review S17r-1; W2-SE1 F-1): the one pool of `variety/qt/**`
         "QThreadPool": "shell.py"}
NOWHERE = {"singleShot"}
PORT_NAMES = {"ui_port", "_ui_port", "port"}
SIZE_CALLS = {"setFixedSize", "setFixedWidth", "setFixedHeight", "setGeometry", "resize",
              "setMinimumSize", "setMaximumSize", "setMinimumWidth", "setMaximumWidth",
              "setMinimumHeight", "setMaximumHeight",
              # `[7.2b2]` (TP-7.2b Check): the column and section sizes of an item view
              "setColumnWidth", "resizeSection", "setDefaultSectionSize"}
COLOR_SETTERS = {"setColor", "setBrush"}
COLOR_TEXT = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(")
COLOR_PROPERTY = re.compile(r"(?<![\w-])(?:[a-z-]*color|background)\s*:(?!\s*palette\()")
COLOR_MAKERS = {"QColor", "QBrush", "QPen"}
GLOBAL_COLORS = {"color0", "color1", "black", "white", "darkGray", "gray", "lightGray", "red",
                 "green", "blue", "cyan", "magenta", "yellow", "darkRed", "darkGreen", "darkBlue",
                 "darkCyan", "darkMagenta", "darkYellow", "transparent"}
WAIVER_ID = re.compile(r"^variety/qt/(.+\.py):(\d+):(\w+)$")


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
                waived.add((m.group(1), int(m.group(2)), m.group(3)))
    return waived


def _run_modal_call(func):
    """`_blocking.run_modal(` or a bare `run_modal(`; `shell.run_modal(` is the entry."""
    if isinstance(func, ast.Name):
        return func.id == "run_modal"
    return (isinstance(func, ast.Attribute) and func.attr == "run_modal"
            and _named(func.value) == "_blocking")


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
            elif isinstance(node, ast.Call) and _named(node.func) in NOWHERE:
                findings.append((rel, node.lineno, "%s(" % _named(node.func)))
            elif isinstance(node, ast.Call) and _run_modal_call(node.func):
                if rel == "shell.py":
                    owned.add("_blocking.run_modal")
                else:
                    findings.append((rel, node.lineno, "_blocking.run_modal("))
            elif (isinstance(node, ast.Attribute) and node.attr == "shell"
                  and isinstance(node.ctx, ast.Load) and _named(node.value) in PORT_NAMES
                  and rel != "ui_port.py"):
                findings.append((rel, node.lineno, "port.shell"))
    findings += [(OWNER[name], 0, "no %s( call" % name) for name in OWNER if name not in owned]
    if "_blocking.run_modal" not in owned:
        findings.append(("shell.py", 0, "no _blocking.run_modal( call"))
    return sorted(findings)


def shell_builders(roots):
    """`Shell(` calls outside `_builder.py`, `file` as `<root name>/<path>`."""
    findings, owned = [], False
    for root in roots:
        for rel, tree in _trees(root):
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and _named(node.func) == "Shell":
                    if rel == "_builder.py":
                        owned = True
                    else:
                        findings.append(("%s/%s" % (Path(root).name, rel), node.lineno,
                                         "Shell("))
    if not owned:
        findings.append(("_builder.py", 0, "no Shell( call"))
    return sorted(findings)


def calls_of(roots, name):
    """Every call `name(` under `roots`, `file` as `<root name>/<path>` (review S14 FIX-65:
    `PreferencesDialog(` has no call site in `tests/qt/**` or `scripts/qt/**`)."""
    return sorted(("%s/%s" % (Path(root).name, rel), node.lineno, "%s(" % name)
                  for root in roots for rel, tree in _trees(root) for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and _named(node.func) == name)


def fixed_sizes(root, waived=()):
    findings = []
    for rel, tree in _trees(root):
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in SIZE_CALLS
                    and (rel, node.lineno, node.func.attr) not in waived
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
            if text is not None and (rel, node.lineno, text.split()[0]) not in waived:
                findings.append((rel, node.lineno, text))
    return sorted(findings)


APP_NAMES = {"QApplication", "QGuiApplication", "qApp", "app", "_app", "application"}
FONT_OWNER = "shell.py"
FONT_SIZE_CALLS = {"setPointSize", "setPointSizeF", "setPixelSize"}
FONT_TEXT = re.compile(r"(?<![\w-])font(?:-size)?\s*:")


def _application(node):
    """True for a receiver that names the application: one of `APP_NAMES` (a bare name or the
    last attribute of a chain, `self.app`) or a call `<x>.instance()`."""
    if isinstance(node, ast.Call):
        return isinstance(node.func, ast.Attribute) and node.func.attr == "instance"
    return _named(node) in APP_NAMES


def app_font_sites(root):
    """`(file, line)` of every `setFont` call on the application under `root`."""
    return sorted((rel, node.lineno) for rel, tree in _trees(root) for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr == "setFont" and _application(node.func.value))


def _font_literal(node):
    """S10 FIX-3: `"QFont"` for a `QFont(` call whose size is a numeric literal (the second
    positional argument or `pointSize=`); `"setStyleSheet"` for a `setStyleSheet` call with
    a string literal that holds `font-size:` or `font:`; else None."""
    if _named(node.func) == "QFont":
        sizes = node.args[1:2] + [k.value for k in node.keywords if k.arg == "pointSize"]
        return "QFont" if any(_number(a) for a in sizes) else None
    if isinstance(node.func, ast.Attribute) and node.func.attr == "setStyleSheet" and any(
            isinstance(n, ast.Constant) and isinstance(n.value, str)
            and FONT_TEXT.search(n.value) for a in _arguments(node) for n in ast.walk(a)):
        return "setStyleSheet"
    return None


def font_sizes(root, waived=()):
    """`(file, line, call)` of every `setPointSize`, `setPointSizeF` and `setPixelSize` call
    with a numeric literal in its arguments, and of every `_font_literal` call (S10 FIX-3),
    with no waiver row."""
    findings = []
    for rel, tree in _trees(root):
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            text = _font_literal(node)
            if (text is None and isinstance(node.func, ast.Attribute)
                    and node.func.attr in FONT_SIZE_CALLS
                    and any(_number(n) for a in _arguments(node) for n in ast.walk(a))):
                text = node.func.attr
            if text is not None and (rel, node.lineno, text) not in waived:
                findings.append((rel, node.lineno, text))
    return sorted(findings)


def font_findings(root, waived=()):
    """QB-05: an application `setFont` outside `shell.py`, and each `font_sizes` row."""
    return sorted([(rel, line, "QApplication.setFont") for rel, line in app_font_sites(root)
                   if rel != FONT_OWNER] + font_sizes(root, waived))


def waivable(root):
    """`(file, line, call)` of every size, color and font-size finding, no waiver applied."""
    return ({(rel, line, text) for rel, line, text in fixed_sizes(root)}
            | {(rel, line, text.split()[0]) for rel, line, text in color_literals(root)}
            | set(font_sizes(root)))


def _planted_tree(tmp_path, source):
    root = tmp_path / "qt"
    shutil.copytree(QT, root, ignore=shutil.ignore_patterns("__pycache__"))
    (root / "planted.py").write_text(source, encoding="utf-8")
    return root


def test_qb02_one_owner(tmp_path):
    """QB-02: controls first, a planted module with a second `Shell(`, `QSystemTrayIcon(`,
    `Tray(` and `ClipboardWatcher(` → 1 hit each, with its line. Then `variety/qt/**`: `Shell(`
    is called in `app.py` and nowhere else; the other three in `shell.py` and nowhere else.
    `[7.1a2] fix` 2 (S6r; W2-SE1 F-1 d, F-9, N-4), one plant each: `QTimer(` (owner
    `scheduler.py`), `singleShot(` (nowhere), `_blocking.run_modal(` (owner `shell.py`;
    `shell.run_modal(` is no finding), a `.shell` read on a port value (a write is none); a
    `Shell(` in a fixture copy of `tests/qt` beside `_builder.py`. Then `tests/qt/**` and
    `scripts/qt/**`: `Shell(` in `_builder.py` and nowhere else. `[7.2a2] fix` (review S14
    FIX-65; W2-SE2 F-1): `PreferencesDialog(` is called in `variety/qt/shell.py` alone (one
    plant), and in no file of `tests/qt/**` or `scripts/qt/**` (one plant in the fixture
    copy): the builder and the capture script take the dialog from `Shell.preferences()`."""
    root = _planted_tree(tmp_path, "s = Shell(e, u, p, sched, app)\n"
                                   "icon = QtWidgets.QSystemTrayIcon()\n"
                                   "tray = Tray(e, p, sched, icon, s)\n"
                                   "watcher = clipboard.ClipboardWatcher(e, c, sched)\n"
                                   "timer = QTimer()\n"
                                   "QTimer.singleShot(0, f)\n"
                                   "code = _blocking.run_modal(dialog)\n"
                                   "tray = self.ui_port.shell.tray\n"
                                   "code = self.shell.run_modal(dialog)\n"
                                   "ui_port.shell = s\n"
                                   "prefs = PreferencesDialog(s)\n")
    planted = [f for f in owner_findings(root) if f[0] == "planted.py"]
    assert planted == [("planted.py", 1, "Shell("), ("planted.py", 2, "QSystemTrayIcon("),
                       ("planted.py", 3, "Tray("), ("planted.py", 4, "ClipboardWatcher("),
                       ("planted.py", 5, "QTimer("), ("planted.py", 6, "singleShot("),
                       ("planted.py", 7, "_blocking.run_modal("),
                       ("planted.py", 8, "port.shell"),
                       ("planted.py", 11, "PreferencesDialog(")], planted
    # `[8.3] fix` (review S17r-6; W2-SE1 N-6): a second pool in the copy of
    # `thumbs/loader.py` and a `ThumbsWindow(` in a second module, each reported
    loader = root / "thumbs" / "loader.py"
    text = loader.read_text(encoding="utf-8")
    loader.write_text(text + "\npool = QThreadPool()\n", encoding="utf-8")
    (root / "thumbs" / "second.py").write_text("window = ThumbsWindow(s, p, kind, options)\n",
                                               encoding="utf-8")
    planted = [f for f in owner_findings(root) if f[0].startswith("thumbs/")]
    assert planted == [("thumbs/loader.py", text.count("\n") + 2, "QThreadPool("),
                       ("thumbs/second.py", 1, "ThumbsWindow(")], planted
    findings = owner_findings(QT)
    assert findings == [], findings
    fixture = tmp_path / "tests_qt"
    fixture.mkdir()
    shutil.copy(TESTS_QT / "_builder.py", fixture / "_builder.py")
    (fixture / "test_planted.py").write_text("shell = Shell(e, u, p, sched, app)\n"
                                            "prefs = dialog.PreferencesDialog(shell)\n",
                                            encoding="utf-8")
    assert shell_builders([fixture]) == [("tests_qt/test_planted.py", 1, "Shell(")]
    assert calls_of([fixture], "PreferencesDialog") == [
        ("tests_qt/test_planted.py", 2, "PreferencesDialog(")]
    findings = shell_builders([TESTS_QT, SCRIPTS_QT])
    assert findings == [], findings
    findings = calls_of([TESTS_QT, SCRIPTS_QT], "PreferencesDialog")
    assert findings == [], findings


def test_qb03_fixed_sizes(tmp_path):
    """QB-03 (invariant at `f0fece5`): controls first, three planted calls → 3 hits, a call
    sized from `sizeHint()` → none; `[7.1a2] fix` 2 (S6r; W2-SE1 F-9): four planted
    `setMinimumWidth`, `setMaximumWidth`, `setMinimumHeight`, `setMaximumHeight` calls → 4
    more; `[7.2b2]` (TP-7.2b): planted `setColumnWidth`, `resizeSection` and
    `setDefaultSectionSize` calls → 3 more, a `resizeSection` sized from `sizeHint()` with
    a named column → none. A waiver row `variety/qt/<file>:<line>:<call>` for one planted
    call → one hit fewer; a row whose call name differs from the call on its line and a row
    with no call name waive nothing. Then `variety/qt/**` with the waivers of
    `tests/qt/glade_waivers.csv`: 0 hits."""
    root = _planted_tree(tmp_path, "w.setFixedSize(320, 160)\n"
                                   "w.resize(QSize(640, 312))\n"
                                   "w.setMinimumSize(width, 200)\n"
                                   "w.resize(w.sizeHint())\n"
                                   "w.setMinimumWidth(200)\n"
                                   "w.setMaximumWidth(2 * 200)\n"
                                   "w.setMinimumHeight(100)\n"
                                   "w.setMaximumHeight(100)\n"
                                   "w.setMinimumWidth(w.sizeHint().width())\n"
                                   "w.setColumnWidth(COLUMN, 120)\n"
                                   "h.resizeSection(COLUMN, 48)\n"
                                   "h.setDefaultSectionSize(24)\n"
                                   "h.resizeSection(COLUMN, w.sizeHint().width())\n")
    planted = [f for f in fixed_sizes(root) if f[0] == "planted.py"]
    assert planted == [("planted.py", 1, "setFixedSize"), ("planted.py", 2, "resize"),
                       ("planted.py", 3, "setMinimumSize"),
                       ("planted.py", 5, "setMinimumWidth"),
                       ("planted.py", 6, "setMaximumWidth"),
                       ("planted.py", 7, "setMinimumHeight"),
                       ("planted.py", 8, "setMaximumHeight"),
                       ("planted.py", 10, "setColumnWidth"),
                       ("planted.py", 11, "resizeSection"),
                       ("planted.py", 12, "setDefaultSectionSize")], planted
    rows = tmp_path / "waivers.csv"
    rows.write_text("Glade id,reason,NR-4 clause,approver,sub-task\n"
                    "scroll_tip,r,c,a,6.4a\n"
                    "variety/qt/planted.py:2:resize,r,c,a,7.1a\n"
                    "variety/qt/planted.py:1:resize,r,c,a,7.1a\n"
                    "variety/qt/planted.py:3,r,c,a,7.1a\n", encoding="utf-8")
    assert waivers(rows) == {("planted.py", 2, "resize"), ("planted.py", 1, "resize")}
    waived = [f for f in fixed_sizes(root, waivers(rows)) if f[0] == "planted.py"]
    assert [line for _file, line, _text in waived] == [1, 3, 5, 6, 7, 8, 10, 11, 12], waived
    assert ("planted.py", 2, "resize") in waivable(root)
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


def test_qb05_one_font_writer(tmp_path):
    """QB-05 (RED-B; TP-7.1e, one writer): controls first, two plants → 2 hits (a
    `QApplication.setFont` call outside `shell.py`, a `setPointSize` with a numeric literal);
    `app.setFont` through `self.app` and through `QApplication.instance()` → 2 more; a
    widget's `setFont`, a size computed from the base size and a `setPixelSize` with a
    waiver row → none. S10 FIX-3, one plant each: `QFont("Segoe UI", 9)` and
    `QFont(family, pointSize=11)` → `QFont`; a `setStyleSheet` literal with `font-size:` and
    one with `font:` → `setStyleSheet`; `QFont(base)`, `QFont(family, size)` and a
    `font-family:` sheet → none. Then `variety/qt/**` with the waivers of
    `tests/qt/glade_waivers.csv`: 0 hits, and `shell.py` holds every application `setFont`
    call, at least one."""
    two = "QApplication.setFont(font)\nfont.setPointSize(12)\n"
    root = _planted_tree(tmp_path, two)
    planted = [f for f in font_findings(root) if f[0] == "planted.py"]
    assert planted == [("planted.py", 1, "QApplication.setFont"),
                       ("planted.py", 2, "setPointSize")], planted
    (root / "planted.py").write_text(two + "self.app.setFont(font)\n"
                                           "QApplication.instance().setFont(font)\n"
                                           "label.setFont(font)\n"
                                           "font.setPointSizeF(base * factor)\n"
                                           "font.setPixelSize(14)\n"
                                           "a = QFont(\"Segoe UI\", 9)\n"
                                           "b = QtGui.QFont(family, pointSize=11)\n"
                                           "label.setStyleSheet(\"font-size: 12pt\")\n"
                                           "box.setStyleSheet(\"font: bold 10pt Arial\")\n"
                                           "c = QFont(base)\n"
                                           "d = QFont(family, size)\n"
                                           "e.setStyleSheet(\"font-family: Arial\")\n",
                                 encoding="utf-8")
    rows = tmp_path / "waivers.csv"
    rows.write_text("Glade id,reason,NR-4 clause,approver,sub-task\n"
                    "variety/qt/planted.py:7:setPixelSize,r,c,a,7.1e\n", encoding="utf-8")
    planted = [f for f in font_findings(root, waivers(rows)) if f[0] == "planted.py"]
    assert [(line, text) for _file, line, text in planted] == [
        (1, "QApplication.setFont"), (2, "setPointSize"), (3, "QApplication.setFont"),
        (4, "QApplication.setFont"), (8, "QFont"), (9, "QFont"), (10, "setStyleSheet"),
        (11, "setStyleSheet")], planted
    assert ("planted.py", 7, "setPixelSize") in waivable(root)
    findings = font_findings(QT, waivers())
    assert findings == [], findings
    sites = app_font_sites(QT)
    assert sites and {rel for rel, _line in sites} == {FONT_OWNER}, sites


# ---- GP-03, QW-10 (TP-7.2a opening rows; GP-2; W2-SE1 F-3; review S12s FIX-47..FIX-49) ----
# `variety/QuoteWriter.py` and the frozen `variety/VarietyWindow.py` do not change in Step 7
# (Step 6 review S10 ruling 3): `QuoteWriter.write_quote` is the GTK window's seam, calls
# `get_platform()` and leaves with the window at 8.4. GP-03 pins the eight call sites and
# QW-10 pins the seam's one caller.
# ---- GP-03 ----------------------------------------------
# `get_platform_callers(root)`: `(file, enclosing function)` of every call `get_platform(...)`
# (a bare name or the last attribute of a chain) in `<root>/**/*.py` outside `<root>/platform/`,
# sorted, one entry per call; `file` is relative to the parent of `<root>`; a call at module
# level reads `<module>`, one in a method `Class.method`.

VARIETY = CLONE / "variety"
GET_PLATFORM_CALLERS = [
    ("variety/QuoteWriter.py", "QuoteWriter.write_quote"),  # the GTK window's seam, 8.4
    ("variety/Util.py", "Util.get_multimonitor_display_size"),
    ("variety/Util.py", "Util.get_primary_display_size"),
    ("variety/Util.py", "Util.get_xdg_pictures_folder"),
    ("variety/Util.py", "Util.subprocess_kwargs"),
    ("variety/Util.py", "Util.tool_path"),  # `[7.3b]`, TP-7.3 FT-01: the Fortune plugin's tool
    ("variety/VarietyWindow.py", "VarietyWindow.__init__"),  # frozen GTK, leaves at 8.4
    ("variety/host.py", "_run_primary"),
    ("variety/host.py", "run"),
]


def get_platform_callers(root):
    root = Path(root)
    found = []

    def visit(node, rel, stack):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            stack = stack + [node.name]
        if isinstance(node, ast.Call) and _named(node.func) == "get_platform":
            found.append((rel, ".".join(stack) or "<module>"))
        for child in ast.iter_child_nodes(node):
            visit(child, rel, stack)

    for path in sorted(root.rglob("*.py")):
        inside = path.relative_to(root).as_posix()
        if inside.startswith("platform/"):
            continue
        visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)),
              "%s/%s" % (root.name, inside), [])
    return sorted(found)


def test_gp03_get_platform_callers(tmp_path):
    """GP-03 (INV with control, ruled S12s FIX-48: eight sites, `QuoteWriter.write_quote`
    among them until 8.4). Control
    first, a fixture tree: a call in a function, one in a method, one at module level and
    one through an attribute chain are named; a call under `platform/` and a name that is
    not called are not. Then `variety/**` outside `variety/platform/`: the callers equal
    the eight sites of TP-7.2a and, from `[7.3b]`, `Util.tool_path` (TP-7.3 FT-01: a plugin
    reaches the platform through `Util`, as `Util.subprocess_kwargs` does), by file and
    enclosing function."""
    root = tmp_path / "variety"
    (root / "platform").mkdir(parents=True)
    (root / "platform" / "inner.py").write_text("p = get_platform()\n", encoding="utf-8")
    (root / "planted.py").write_text(
        "from variety.platform import get_platform\n"
        "top = get_platform()\n"
        "\n"
        "\n"
        "def f():\n"
        "    return get_platform().known_folders()\n"
        "\n"
        "\n"
        "class C:\n"
        "    def m(self):\n"
        "        factory = get_platform\n"
        "        return variety.platform.get_platform()\n", encoding="utf-8")
    assert get_platform_callers(root) == [("variety/planted.py", "<module>"),
                                          ("variety/planted.py", "C.m"),
                                          ("variety/planted.py", "f")]
    callers = get_platform_callers(VARIETY)
    assert callers == GET_PLATFORM_CALLERS, sorted(set(callers) ^ set(GET_PLATFORM_CALLERS))


# ---- QW-10 ----
WRITE_QUOTE_FILES = ["variety/QuoteWriter.py", "variety/VarietyWindow.py"]


def write_quote_files(roots):
    """The files under `roots` whose AST holds the name `write_quote` (a function
    definition, an attribute, a bare name or an imported name), as `<root name>/<path>`,
    sorted."""
    found = set()
    for root in (Path(r) for r in roots):
        for path in sorted(root.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names = [getattr(node, "name", None), getattr(node, "attr", None),
                         getattr(node, "id", None)]
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [a.name for a in node.names] + [a.asname for a in node.names]
                if "write_quote" in names:
                    found.add("%s/%s" % (root.name, path.relative_to(root).as_posix()))
    return sorted(found)


def test_qw10_write_quote_one_caller(tmp_path):
    """QW-10 (INV with control, ruled S12s FIX-49; `variety/QuoteWriter.py:247-250`, `:253`;
    `variety/VarietyWindow.py:290`; `variety/host.py:164`). Control first, a fixture tree:
    the definition and the window's reference are named, and a third file that calls
    `QuoteWriter.write_quote` is named too. Then `variety/**` and `scripts/**`: the name
    is in `variety/QuoteWriter.py` and `variety/VarietyWindow.py` alone, and the one
    `quote_renderer` keyword of `variety/host.py` is a call of
    `QuoteWriter.make_renderer`."""
    for folder in ("variety", "scripts"):
        (tmp_path / folder).mkdir()
    (tmp_path / "variety" / "QuoteWriter.py").write_text(
        "class QuoteWriter:\n    @staticmethod\n    def write_quote(q):\n        return q\n",
        encoding="utf-8")
    (tmp_path / "variety" / "VarietyWindow.py").write_text(
        "engine = Engine(quote_renderer=QuoteWriter.write_quote)\n", encoding="utf-8")
    (tmp_path / "variety" / "other.py").write_text(
        "text = 'write_quote'  # a string is no reference\n", encoding="utf-8")
    roots = [tmp_path / "variety", tmp_path / "scripts"]
    assert write_quote_files(roots) == WRITE_QUOTE_FILES
    (tmp_path / "scripts" / "tool.py").write_text(
        "from variety.QuoteWriter import QuoteWriter\nQuoteWriter.write_quote('q')\n",
        encoding="utf-8")
    assert write_quote_files(roots) == ["scripts/tool.py"] + WRITE_QUOTE_FILES
    assert write_quote_files([VARIETY, CLONE / "scripts"]) == WRITE_QUOTE_FILES
    host = ast.parse((VARIETY / "host.py").read_text(encoding="utf-8"))
    renderers = [ast.unparse(keyword.value) for node in ast.walk(host)
                 if isinstance(node, ast.Call) for keyword in node.keywords
                 if keyword.arg == "quote_renderer"]
    assert renderers == ["QuoteWriter.make_renderer(platform)"], renderers


# ---- QB-06 (TP-8.1, `[8.1a]`; CAP-1; W2-SE2 F-4) ------------------------------------------------
# `capability_readers(root)`: `(file, enclosing function)` of every call `capabilities(...)`
# (a bare name or the last attribute of a chain) in `<root>/**/*.py`, sorted, one entry per
# call; `file` is `variety/qt/<path under root>`. From `[8.3] fix 2` (review S17r-8; W2-SE1
# F-4): the root is `variety/qt` and the one reader is `Shell.__init__`, which holds the
# value as `Shell.caps`.

CAPABILITY_READERS = [("variety/qt/shell.py", "Shell.__init__")]


def capability_readers(root):
    root = Path(root)
    found = []

    def visit(node, rel, stack):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            stack = stack + [node.name]
        if isinstance(node, ast.Call) and _named(node.func) == "capabilities":
            found.append((rel, ".".join(stack) or "<module>"))
        for child in ast.iter_child_nodes(node):
            visit(child, rel, stack)

    for path in sorted(root.rglob("*.py")):
        visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)),
              "variety/qt/" + path.relative_to(root).as_posix(), [])
    return sorted(found)


def test_qb06_one_capability_read(tmp_path):
    """QB-06 (invariant with control at `[8.1a]`; red at `[8.3] fix`, review S17r-8).
    Control first, a copy of `variety/qt/` with a scratch page module under `preferences/`
    that calls `dialog.shell.platform.capabilities()` and a function added to the copy of
    `tray.py` that calls `self.platform.capabilities()`: the list holds both sites and
    differs from the pin; a `caps` attribute read and the name `capabilities` in a string
    are no call. Then `variety/qt/**`: the call sites equal `CAPABILITY_READERS`, the one
    read at `Shell.__init__`; `Tray._build` and `PreferencesDialog.__init__` read
    `shell.caps`."""
    root = tmp_path / "qt"
    shutil.copytree(QT, root, ignore=shutil.ignore_patterns("__pycache__"))
    assert capability_readers(root) == CAPABILITY_READERS
    (root / "preferences" / "scratch.py").write_text(
        "TEXT = 'capabilities()'\n"
        "\n"
        "\n"
        "def build(dialog, page):\n"
        "    held = dialog.caps.slideshow\n"
        "    return dialog.shell.platform.capabilities().slideshow and held\n",
        encoding="utf-8")
    tray = root / "tray.py"
    tray.write_text(tray.read_text(encoding="utf-8")
                    + "\n\ndef planted(self):\n"
                      "    return self.platform.capabilities().slideshow\n", encoding="utf-8")
    planted = capability_readers(root)
    assert planted == sorted(CAPABILITY_READERS + [
        ("variety/qt/preferences/scratch.py", "build"), ("variety/qt/tray.py", "planted")])
    assert planted != CAPABILITY_READERS
    assert capability_readers(QT) == CAPABILITY_READERS
