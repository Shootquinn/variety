"""TA-10 [override], module 2 of 2: the override reads a combo box. `currentIndex` is no
method of `QWidget`, `QAbstractItemModel`, `QAction`, `QLayout` or `QPixmap` themselves (it
comes from the full GUI name set). Never imported."""

from tests.checks.fixtures.qt_thread.override.base import Base


class Sub(Base):
    def __init__(self, box):
        self.box = box

    def check(self):
        return self.box.currentIndex() >= 0  # hit: self.box.currentIndex
