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
