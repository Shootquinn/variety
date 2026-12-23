"""SB-01: worker → UI signal bridge (TP-6.3b; DR-17 groundwork; Threading rule).

Interface this suite fixes (DECLARED, red stage S11): `variety.qt.bridge.UiBridge()` is built on
the GUI thread (a `QObject` with one queued `Signal(object)`); `post(fn, *args)` from any thread
runs `fn(*args)` on the GUI thread, in post order.
"""

import threading

import pytest

from tests.qt._util import spin

N_ORDER = 100


@pytest.fixture
def bridge():
    from variety.qt.bridge import UiBridge

    return UiBridge()


def test_sb01_thread(bridge):
    """SB-01 [thread]: `post(f)` from a worker → `f` runs with the GUI thread ident."""
    ran = []
    t = threading.Thread(target=lambda: bridge.post(lambda: ran.append(threading.get_ident())))
    t.start()
    t.join(5)
    assert spin(lambda: ran), "posted call did not run within 2 s"
    assert ran == [threading.get_ident()], ran


def test_sb01_order(bridge):
    """SB-01 [order]: 100 posts from one worker run in post order."""
    ran = []

    def worker():
        for i in range(N_ORDER):
            bridge.post(ran.append, i)

    t = threading.Thread(target=worker)
    t.start()
    t.join(5)
    assert spin(lambda: len(ran) == N_ORDER), len(ran)
    assert ran == list(range(N_ORDER)), ran
