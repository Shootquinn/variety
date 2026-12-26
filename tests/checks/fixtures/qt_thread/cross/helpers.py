"""TA-10 [indirect], Discovery (v) and (iii) through imports: the helpers `cross/job.py`
calls from its worker. Each marked line is a hit. Never imported."""


def touch(label):
    label.setText("x")  # hit: label.setText


def mark(label):
    label.setText("y")  # hit: label.setText


class Loader:
    def __init__(self, label):
        self.label = label

    def work(self):
        self.label.setText("z")  # hit: self.label.setText
