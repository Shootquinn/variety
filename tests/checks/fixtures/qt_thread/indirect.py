"""TA-10 [indirect]: the worker calls a helper of the same module, and the helper calls a
widget method. The helper's line is the hit. Never imported."""

from PySide6.QtCore import QRunnable


class Job(QRunnable):
    def __init__(self, label):
        super().__init__()
        self.label = label

    def run(self):
        _show(self.label)


def _show(label):
    label.setText("x")  # hit: label.setText
