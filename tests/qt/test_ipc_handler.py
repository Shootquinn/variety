"""N1-01: the IPC handler thread on `QtScheduler` (TP-6.3a a1; W2-SE1 N-1; Threading rule;
`variety/host.py` `make_ipc_handler`)."""

import threading

from tests.qt._util import spin


class _FakeEngine:
    def __init__(self, scheduler):
        self.scheduler = scheduler
        self.dispatched = []

    def query(self, argv):
        return ""

    def dispatch(self, argv, initial_run):
        self.dispatched.append((list(argv), threading.get_ident()))


def test_n101_handler_posts_to_gui_thread():
    """N1-01: handler called from a `threading.Thread` with `["--next"]` returns before
    dispatch runs; `engine.dispatch` then runs once on the GUI thread."""
    from variety import host
    from variety.qt.scheduler import QtScheduler

    s = QtScheduler()
    s.start()
    try:
        engine = _FakeEngine(s)
        handler = host.make_ipc_handler(engine)
        seen = {}

        def body():
            seen["reply"] = handler(["--next"])
            seen["at_return"] = list(engine.dispatched)

        t = threading.Thread(target=body)
        t.start()
        t.join(5)
        assert seen.get("reply") == "" and seen.get("at_return") == [], seen
        assert spin(lambda: engine.dispatched), "dispatch did not run within 2 s"
        assert engine.dispatched == [(["--next"], threading.get_ident())], engine.dispatched
    finally:
        s.stop(1)
