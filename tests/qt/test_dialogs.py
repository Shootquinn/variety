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

"""DL-02, DL-03, DL-09, RF-01: the small dialogs (DL-04..DL-08 are in
`tests/qt/test_dialogs_add.py`). The interface is stated in the docstring of
`tests/qt/test_dialogs_open.py`; the builders are in `tests/qt/_dialogs.py`.

Added here:
- DL-02 [fields] reads program name, copyright, comments and website from the properties of
  `variety/data/ui/AboutVarietyDialog.ui:12-17` (the manifest entry of `about_variety_dialog`
  holds its `label` alone) and the license line from the hand row `about_license_label`,
  whose `text` ends with a source note in parentheses that the row cuts off.
- DL-03 [reject_host] runs `variety.qt.app.main` in a `child.py` child on a new profile; a
  `QTimer` of the driver clicks `continue_button`, then the privacy button named in its
  argv. The control clicks `accept_button` and quits after 2 s. A child that meets no dialog
  quits after 20 s.
- DL-09 `blocking_calls(path)`: the calls `QFileDialog.get*`, `QInputDialog.get*`,
  `QColorDialog.getColor`, `QFontDialog.getFont`, a `QMessageBox` static of `STATICS`, and
  any `.exec(` or `.exec_(`; `app.exec()` inside `exec_app` of a file named `app.py` is the
  one allowed site. An `ImportFrom` of `variety.qt._blocking` (or of `._blocking`) is a hit
  too: a test replaces the module's name, so production reads it at the call.
"""

import ast
import logging
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tests.qt import _dialogs
from tests.qt._util import spin, watchdog  # noqa: F401 (fixture)

CLONE = Path(__file__).resolve().parents[2]
CHILD = CLONE / "tests" / "_harness" / "child.py"
ABOUT_UI = CLONE / "variety" / "data" / "ui" / "AboutVarietyDialog.ui"
QT_ROOT = CLONE / "variety" / "qt"
CAPTURE = CLONE / "scripts" / "qt" / "capture_screens.py"
CYCLES = 20
TIMEOUT_S = 90
GETTERS = ("run_modal", "get_existing_directory", "get_open_file_names", "get_color",
           "get_font")
STATICS = ("information", "warning", "critical", "question", "about", "aboutQt")


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _plain(text):
    """The text a label shows: rich text without its tags, plain text unchanged."""
    from PySide6.QtGui import QTextDocument

    if "<" not in text:
        return text
    document = QTextDocument()
    document.setHtml(text)
    return document.toPlainText()


# ---- DL-02 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["fields", "tray", "shell_close"])
def test_dl02_about(case, rig, caplog):
    """DL-02 [fields] one label each equal to the `.ui` program name, copyright and
    comments; one label that holds the website as a link; `about_license_label` shows the
    hand row's sentence and links `gpl-3.0.html`; the dialog's buttons are `about_close`
    alone (no License, no Credits); the website label and `about_license_label` do not open
    links themselves (`openExternalLinks()` False), take the keyboard
    (`LinksAccessibleByKeyboard`, a focus policy with `TabFocus`) and `linkActivated` of the
    website label reaches `Platform.open_url` once; with a platform whose
    `open_url` raises `OSError`, `Shell.open_url` raises nothing and logs one WARNING that
    names the address, by a direct call and by `linkActivated`. [tray] a trigger of the
    tray `about` entry shows the one About dialog of `Shell._windows`; a second trigger
    leaves that one dialog (no spy).
    [shell_close] About open, `Shell.close()` → once the deferred deletes have
    run no widget named `about_variety_dialog` is left and `Shell._windows` is empty."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel

    _dialogs.cls_of("about")
    shell = rig.shell

    def named():
        _dialogs.census()  # an About dialog of an earlier rig leaves with its deferred delete
        return [w for w in QApplication.allWidgets()
                if w.objectName() == "about_variety_dialog"]

    if case == "fields":
        import json

        root = ET.parse(ABOUT_UI).getroot().find("object")
        prop = {p.get("name"): p.text for p in root.findall("property")}
        assert prop["program-name"] == "Variety" and prop["website"].startswith("https://")
        hand = {r["id"]: r for r in json.loads(_dialogs.HAND.read_text("utf-8"))["rows"]}
        sentence = hand["about_license_label"]["text"].split(" (gtkaboutdialog")[0]
        assert sentence.startswith("This program comes with absolutely no warranty."), sentence
        shell.show_about()
        dialog = shell._windows["about"]
        labels = dialog.findChildren(QLabel)
        shown = [_plain(label.text()).strip() for label in labels]
        for key in ("program-name", "copyright", "comments"):
            assert shown.count(prop[key]) == 1, (key, prop[key], shown)
        links = [label.text() for label in labels if 'href="%s"' % prop["website"]
                 in label.text()]
        assert len(links) == 1 and prop["website-label"] in _plain(links[0]), links
        license_label = _dialogs.child(dialog, "about_license_label", QLabel)
        assert _plain(license_label.text()).strip() == sentence, license_label.text()
        assert "gpl-3.0.html" in license_label.text(), license_label.text()
        website_label = [label for label in labels
                         if 'href="%s"' % prop["website"] in label.text()][0]
        for label in (website_label, license_label):
            assert label.openExternalLinks() is False, label.text()
            assert (label.textInteractionFlags()
                    & Qt.TextInteractionFlag.LinksAccessibleByKeyboard), label.text()
            assert label.focusPolicy() & Qt.FocusPolicy.TabFocus, label.text()
        assert [c for c in rig.platform.calls if c[0] == "open_url"] == []
        website_label.linkActivated.emit(prop["website"])
        spin(timeout=0.05)
        opened = [c for c in rig.platform.calls if c[0] == "open_url"]
        assert opened == [("open_url", (prop["website"],))], opened

        def refuse(url):
            raise OSError("no application is registered for %s" % url)

        rig.platform.open_url = refuse
        with caplog.at_level(logging.WARNING, logger="variety"):
            caplog.clear()
            shell.open_url(prop["website"])
            website_label.linkActivated.emit(prop["website"])
            spin(timeout=0.05)
            records = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert [r.levelno for r in records] == [logging.WARNING] * 2, records
        assert all(prop["website"] in r.getMessage() and "OSError" in r.getMessage()
                   for r in records), [r.getMessage() for r in records]
        buttons = dialog.findChildren(QAbstractButton)
        assert [b.objectName() for b in buttons] == ["about_close"], buttons
        assert buttons[0].text().replace("&", "") == "Close", buttons[0].text()
        return
    if case == "tray":
        action = shell.tray.actions["about"]
        action.trigger()
        spin(timeout=0.05)
        first = shell._windows["about"]
        assert first.isVisible() and named() == [first], named()
        action.trigger()
        spin(timeout=0.05)
        assert shell._windows["about"] is first, shell._windows
        assert named() == [first] and first.isVisible(), named()
        return
    before = _dialogs.census()
    shell.show_about()
    spin(timeout=0.05)
    assert len(named()) == 1 and list(shell._windows) == ["about"], shell._windows
    shell.close()
    after = _dialogs.census()
    assert named() == [], named()
    assert shell._windows == {}, shell._windows
    assert after[0] <= before[0], (before, after)


# ---- DL-03 ------------------------------------------------------------------------------------

DRIVER = r"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QAbstractButton, QApplication
app = QApplication([sys.argv[0], "-platform", "offscreen"])
SAFETY_MS = 20000
seen = []
def tick():
    for top in QApplication.topLevelWidgets():
        name = top.objectName()
        button = {"welcome_dialog": "continue_button",
                  "PrivacyNoticeDialog": sys.argv[2]}.get(name)
        if button is None or name in seen or not top.isVisible():
            continue
        seen.append(name)
        print("DL03 click", name, button, flush=True)
        if name == "PrivacyNoticeDialog" and button == "accept_button":
            QTimer.singleShot(2000, QApplication.quit)
        top.findChild(QAbstractButton, button).click()
timer = QTimer()
timer.timeout.connect(tick)
timer.start(50)
QTimer.singleShot(SAFETY_MS, QApplication.quit)  # no dialog: the child still ends
import variety.qt.app
variety.qt.app.main(["--profile", sys.argv[1]])
"""


def _host_child(profile, button):
    env = dict(os.environ, VARIETY_PLATFORM="fake", QT_QPA_PLATFORM="offscreen")
    env.pop("VARIETY_TEST_LIFT", None)
    return subprocess.run([sys.executable, str(CHILD), "-c", DRIVER, str(profile), button],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=str(CLONE), env=env, timeout=TIMEOUT_S)


@pytest.mark.timeout(240)
@pytest.mark.parametrize("case", ["welcome_blocks", "privacy_false", "privacy_close",
                                  "reject_host"])
def test_dl03_first_run(case, rig, tmp_path):
    """DL-03 [welcome_blocks] `ui_port.show_welcome()`, called inside a scheduler
    callback as `engine.start` calls it, returns only after the driver has ended the dialog,
    and a callback posted while the dialog was open runs after the call returns (the queue
    is held, `hold_queue=True`). [privacy_false] `internet_enabled` unchecked, accept →
    False. [privacy_close] window close → `PrivacyRejected`. [reject_host] control first:
    the child with `accept_button` → exit 0, both clicks printed, `.firstrun` written; then
    a child with `reject_button` → exit 1, both clicks printed, `variety.log` names
    `PrivacyRejected`, no `.firstrun` (`variety/host.py:188-197`, `:217`)."""
    from PySide6.QtWidgets import QAbstractButton, QCheckBox

    if case == "reject_host":
        results = {}
        for button in ("accept_button", "reject_button"):
            profile = tmp_path / button
            r = _host_child(profile, button)
            results[button] = (r.returncode, r.stdout, r.stderr[-2000:])
            for name, clicked in (("welcome_dialog", "continue_button"),
                                  ("PrivacyNoticeDialog", button)):
                assert "DL03 click %s %s" % (name, clicked) in r.stdout, results[button]
        assert results["accept_button"][0] == 0, results["accept_button"]
        assert (tmp_path / "accept_button" / ".firstrun").is_file()
        assert results["reject_button"][0] == 1, results["reject_button"]
        log = (tmp_path / "reject_button" / "variety.log").read_text("utf-8", "replace")
        assert "PrivacyRejected" in log, log[-2000:]
        assert not (tmp_path / "reject_button" / ".firstrun").exists()
        return
    from variety.qt.shell import PrivacyRejected

    order = []
    if case == "welcome_blocks":
        def act(dialog):
            order.append("dialog")
            rig.scheduler.call_soon(lambda: order.append("posted"))
            spin(timeout=0.1)
            order.append("spun")
            _dialogs.child(dialog, "continue_button", QAbstractButton).click()

        def start():
            rig.port.show_welcome()
            order.append("returned")

        timer = _dialogs.drive("welcome_dialog", act)
        rig.scheduler.call_soon(start)
        assert spin(lambda: "posted" in order, timeout=5), order
        timer.stop()
        assert order == ["dialog", "spun", "returned", "posted"], order
        return

    def act(dialog):
        order.append("dialog")
        if case == "privacy_close":
            dialog.close()
            return
        _dialogs.child(dialog, "internet_enabled", QCheckBox).setChecked(False)
        _dialogs.child(dialog, "accept_button", QAbstractButton).click()

    timer = _dialogs.drive("PrivacyNoticeDialog", act)
    try:
        if case == "privacy_close":
            with pytest.raises(PrivacyRejected):
                rig.port.ask_privacy()
        else:
            assert rig.port.ask_privacy() is False
    finally:
        timer.stop()
    assert order == ["dialog"], order


# ---- DL-09 ------------------------------------------------------------------------------------

def blocking_calls(path):
    """(`<line>: <call>` per blocking call of `path`, the number of allowed `exec` sites)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    allowed = set()
    if path.name == "app.py":
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "exec_app":
                allowed |= {id(n) for n in ast.walk(node) if isinstance(n, ast.Call)}
    hits, passed = [], 0
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (
                node.module == "variety.qt._blocking"
                or (node.level and node.module == "_blocking")):
            hits.append("%d: from %s import %s" % (
                node.lineno, "." * node.level + node.module,
                ", ".join(a.name for a in node.names)))
            continue
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        attr, base = node.func.attr, node.func.value
        owner = base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
        if attr in ("exec", "exec_"):
            if id(node) in allowed:
                passed += 1
                continue
        elif not ((owner in ("QFileDialog", "QInputDialog") and attr.startswith("get"))
                  or (owner, attr) in (("QColorDialog", "getColor"), ("QFontDialog", "getFont"))
                  or (owner == "QMessageBox" and attr in STATICS)):
            continue
        hits.append("%d: %s.%s" % (node.lineno, owner, attr))
    return sorted(hits, key=lambda hit: int(hit.split(":")[0])), passed


def test_dl09_blocking_calls_in_one_module(tmp_path):
    """DL-09: no blocking dialog call outside `variety/qt/_blocking.py`. Controls first: 6
    plants → 6 hits (the sixth an `ImportFrom` of `variety.qt._blocking`; `from variety.qt import _blocking`
    is none); `app.exec()`
    inside `exec_app` is a hit in a file of another name and the one allowed site in
    `app.py`. Then `variety/qt/**` outside `_blocking.py`, and
    `scripts/qt/capture_screens.py`: 0 hits, and `variety/qt/app.py` holds the one allowed
    `exec`. `variety/qt/_blocking.py` binds the five replaceable names."""
    planted = tmp_path / "planted.py"
    planted.write_text("a = QFileDialog.getExistingDirectory(None)\n"
                       "b = QColorDialog.getColor()\n"
                       "c = QFontDialog.getFont()\n"
                       "QMessageBox.information(None, 't', 'm')\n"
                       "code = dialog.exec()\n"
                       "from variety.qt._blocking import get_existing_directory\n"
                       "from variety.qt import _blocking\n", encoding="utf-8")
    assert blocking_calls(planted) == (
        ["1: QFileDialog.getExistingDirectory", "2: QColorDialog.getColor",
         "3: QFontDialog.getFont", "4: QMessageBox.information", "5: dialog.exec",
         "6: from variety.qt._blocking import get_existing_directory"], 0)
    source = "def exec_app(app):\n    return app.exec()\n"
    other, app_py = tmp_path / "other.py", tmp_path / "app.py"
    other.write_text(source, encoding="utf-8")
    app_py.write_text(source, encoding="utf-8")
    assert blocking_calls(other) == (["2: app.exec"], 0)
    assert blocking_calls(app_py) == ([], 1)

    files = sorted(p for p in QT_ROOT.rglob("*.py") if p.name != "_blocking.py")
    found = {str(p.relative_to(CLONE)): blocking_calls(p) for p in files + [CAPTURE]}
    hits = {name: result[0] for name, result in found.items() if result[0]}
    assert hits == {}, hits
    allowed = {name: result[1] for name, result in found.items() if result[1]}
    assert allowed == {os.path.join("variety", "qt", "app.py"): 1}, allowed
    from variety.qt import _blocking

    missing = [name for name in GETTERS if not callable(getattr(_blocking, name, None))]
    assert missing == [], missing


# ---- RF-01 ------------------------------------------------------------------------------------

def _cycle(name, rig):
    """One open and close of `name`."""
    from PySide6.QtWidgets import QAbstractButton

    if name == "about":
        rig.shell.show_about()
        dialog = rig.shell._windows["about"]
        assert spin(dialog.isVisible)
        _dialogs.child(dialog, "about_close", QAbstractButton).click()
        assert spin(lambda: not dialog.isVisible())
        return
    if name in _dialogs.INFO:
        top, button, call = {
            "welcome": ("welcome_dialog", "continue_button", rig.port.show_welcome),
            "privacy": ("PrivacyNoticeDialog", "accept_button", rig.port.ask_privacy)}[name]
        clicked = []

        def act(dialog):
            clicked.append(1)
            _dialogs.child(dialog, button, QAbstractButton).click()

        timer = _dialogs.drive(top, act)
        try:
            call()
        finally:
            timer.stop()
        assert clicked == [1], clicked
        return
    dialog = _dialogs.make(name, rig)
    dialog.show()
    assert spin(dialog.isVisible)
    _dialogs.child(dialog, "btn_cancel", QAbstractButton).click()
    assert spin(lambda: not dialog.isVisible())
    dialog.deleteLater()


@pytest.mark.parametrize("name", list(_dialogs.DIALOGS))
def test_rf01_open_close(name, rig):
    """RF-01 (refresh N times): one open and close, then 19 more;
    `len(QApplication.allWidgets())` and `threading.active_count()` after the 20th equal
    the values after the first, the deferred deletes run before each read."""
    _dialogs.cls_of(name)
    _cycle(name, rig)
    first = _dialogs.census()
    for _ in range(CYCLES - 1):
        _cycle(name, rig)
    last = _dialogs.census()
    assert last == first, (name, first, last)
