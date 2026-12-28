### BEGIN LICENSE
# Copyright (c) 2026, Variety for Windows contributors
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License version 3, as published
# by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranties of
# MERCHANTABILITY, SATISFACTORY QUALITY, or FITNESS FOR A PARTICULAR
# PURPOSE.  See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program.  If not, see <http://www.gnu.org/licenses/>.
### END LICENSE

"""ML-01: one module lock around the pyexiv2 entry points of `variety/core/metadata.py`
(pyexiv2 thread safety is undocumented, so the lock removes the question).

`metadata._open` (the one bytes → `pyexiv2.ImageData` point) is replaced by a recorder that
tracks concurrent entries, sleeps 50 ms and raises; 4 threads call `read`, `write`,
`get_rating`, `set_rating` once each. With the lock the maximum concurrency is 1; without it
the four calls overlap.
"""

import threading
import time


def test_ml01_metadata_lock(monkeypatch, tmp_path):
    """ML-01: max concurrent `_open` entries is 1 (4 without the lock)."""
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
