"""Qt suite configuration (TP-6.3a; Manager §4 item 15; marker ruling R-3).

- Every item under tests/qt/ carries the `qt` marker, applied here by directory (the
  `tests/characterization/conftest.py` pattern); CORE (`-m "not qt ..."`) never runs them.
- `qapp` (session, autouse): one `QApplication` with `-platform offscreen`. `QT_QPA_PLATFORM`
  is already `offscreen` (`tests/conftest.py`); the session fails unless
  `QGuiApplication.platformName() == "offscreen"`. No test here uses a native platform.
"""

import os
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def pytest_collection_modifyitems(config, items):
    # Conftest hooks see the whole session; mark only this directory's items.
    for item in items:
        if HERE in Path(item.path).resolve().parents:
            item.add_marker(pytest.mark.qt)


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """The session's QApplication on the offscreen platform."""
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        pytest.exit("tests/qt: QT_QPA_PLATFORM is %r, expected 'offscreen'"
                    % os.environ.get("QT_QPA_PLATFORM"), returncode=3)
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(["variety-tests", "-platform", "offscreen"])
    if QGuiApplication.platformName() != "offscreen":
        pytest.exit("tests/qt: Qt platform is %r, expected 'offscreen'"
                    % QGuiApplication.platformName(), returncode=3)
    yield app


# ---- teardown (TP-8.1 HT-01; phase 3 plan harness rule 22) ------------------------------------
WIDGET_LINE = "qt widgets alive at session end: %d"


def pytest_addoption(parser):
    parser.addoption("--qt-widget-count", default=None, metavar="FILE",
                     help="write the count of live QWidgets at session end to FILE")


@pytest.fixture(autouse=True)
def qt_teardown(request, qapp):
    """After each node: close each `Shell` the builder recorded, then close and delete every
    top-level widget the node left. A module with `QT_TEARDOWN = False` is left alone."""
    import sys

    yield
    builder = sys.modules.get("tests.qt._builder")
    shells = builder.SHELLS if builder is not None else []
    if getattr(request.module, "QT_TEARDOWN", True) is False:
        del shells[:]
        return
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    for shell in list(shells):
        shell.close()
    del shells[:]
    for widget in QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def pytest_sessionfinish(session):
    import sys

    widgets = sys.modules.get("PySide6.QtWidgets")
    if widgets is None or widgets.QApplication.instance() is None:
        return
    count = len(widgets.QApplication.allWidgets())
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.ensure_newline()
        reporter.write_line(WIDGET_LINE % count)
    target = session.config.getoption("--qt-widget-count", default=None)
    if target:
        Path(target).write_text("%d\n" % count, encoding="utf-8")
