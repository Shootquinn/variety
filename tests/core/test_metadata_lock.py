"""ML-01: one module lock around the pyexiv2 entry points of `variety/core/metadata.py`
(TP-5.1c, `[5.1c2]`; W2-SE2 N-3; pyexiv2 thread safety UNVERIFIED, so the lock removes the
question).

`metadata._open` (the one bytes → `pyexiv2.ImageData` point) is replaced by a recorder that
tracks concurrent entries, sleeps 50 ms and raises; 4 threads call `read`, `write`,
`get_rating`, `set_rating` once each. With the lock the maximum concurrency is 1; without it
the four calls overlap.
"""

import threading
import time


def test_ml01_metadata_lock(monkeypatch, tmp_path):
    """ML-01 (RED-B: no lock → max concurrency 4): max concurrent `_open` entries is 1."""
    from variety.core import metadata

    state = {"now": 0, "max": 0}
    guard = threading.Lock()

    def recorder(path):
        with guard:
            state["now"] += 1
            state["max"] = max(state["max"], state["now"])
        time.sleep(0.05)
        with guard:
            state["now"] -= 1
        raise RuntimeError("ml01: no image")

    monkeypatch.setattr(metadata, "_open", recorder)
    path = str(tmp_path / "a.jpg")
    calls = [lambda: metadata.read(path), lambda: metadata.write(path, {"author": "x"}),
             lambda: metadata.get_rating(path), lambda: metadata.set_rating(path, 3)]
    barrier = threading.Barrier(len(calls))

    def run(fn):
        barrier.wait()
        try:
            fn()
        except Exception:
            pass

    threads = [threading.Thread(target=run, args=(fn,)) for fn in calls]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert state["max"] == 1, state
