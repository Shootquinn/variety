"""TA-10 [indirect], Discovery (iii): the worker calls `self.loader.work()`, the method of
a class of the same module, and that method calls a widget method. The method's line is the
hit. Never imported."""

from PySide6.QtCore import QRunnable


class Loader:
    def __init__(self, label):
        self.label = label

    def work(self):
        self.label.setText("x")  # hit: self.label.setText


class Job(QRunnable):
    def __init__(self, loader):
        super().__init__()
        self.loader = loader

    def run(self):
        self.loader.work()
