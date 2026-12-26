"""TA-10 [indirect], Discovery (v) and (iii) through imports (review S23 F8-74, S23r F8-75):
the worker calls `touch`, bound by `from .helpers import touch`; `helpers.mark`, bound by
`from . import helpers`; and `self.loader.work()`, the method of a class bound by
`from .helpers import Loader`. The three live in `helpers.py`, and each calls a widget
method there. This file holds no hit. Never imported."""

from PySide6.QtCore import QRunnable

from . import helpers
from .helpers import Loader, touch


class Job(QRunnable):
    def __init__(self, label):
        super().__init__()
        self.label = label
        self.loader = Loader(label)

    def run(self):
        touch(self.label)
        helpers.mark(self.label)
        self.loader.work()
