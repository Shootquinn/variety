"""TA-10 [known_bad] (TP-8.4; the gameplan's known-bad): a `QRunnable` whose `run` calls a
widget method. Read as text by `scripts/checks/qt_thread_audit.py`; never imported. The line
that must be reported ends with a hit mark (`tests/checks/test_qt_thread_audit.py`)."""

from PySide6.QtCore import QRunnable


class Job(QRunnable):
    def __init__(self, label):
        super().__init__()
        self.label = label

    def run(self):
        self.label.setText("x")  # hit: self.label.setText
