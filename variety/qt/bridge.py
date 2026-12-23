"""Worker → UI signal bridge (TP-6.3b SB-01; DR-17 groundwork; Threading rule).

`UiBridge()` is built on the GUI thread: a `QObject` with one `Signal(object)` connected to its
own slot by `QueuedConnection`. `post(fn, *args)` from any thread emits `(fn, args)`; Qt delivers
each emission to the GUI thread's event loop in emission order, where `fn(*args)` runs. A raising
callback is logged and the next post still runs.
"""

import logging

from PySide6.QtCore import QObject, Qt, Signal, Slot

logger = logging.getLogger("variety")


class UiBridge(QObject):
    _posted = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._posted.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def post(self, fn, *args):
        self._posted.emit((fn, args))

    @Slot(object)
    def _run(self, item):
        fn, args = item
        try:
            fn(*args)
        except Exception:
            logger.exception("UiBridge: posted call %r raised", fn)
