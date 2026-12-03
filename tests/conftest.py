"""Root test configuration (TP-1.2).

Order matters: the gi/dbus/cairo stub is installed at import time of this
conftest, before pytest imports any upstream test module, and the Qt platform
is set before anything can import PySide6.
"""

import os

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
# TP-2.3: tests run on FakePlatform. setdefault, so a run started with another
# value keeps it and the platform session check below fires (PS-07).
os.environ.setdefault("VARIETY_PLATFORM", "fake")

from tests._stubs import gi_stub  # noqa: E402

gi_stub.install()

# Rule 8 (TP-2.2b): the guard scheduler is current from session start; a test
# that needs a scheduler sets one through monkeypatch.
from tests._harness import scheduler_guard  # noqa: E402

scheduler_guard.install()

pytest_plugins = ["tests._harness.plugin", "pytester"]


@pytest.fixture(autouse=True)
def _platform_session_check(request, tmp_path):
    """TP-2.3: every item except `live_windows` runs on FakePlatform, reset to this test's tmp_path."""
    if request.node.get_closest_marker("live_windows") is not None:
        yield
        return
    from variety.platform import get_platform
    from variety.platform.fake import FakePlatform
    p = get_platform()
    if type(p) is not FakePlatform:
        pytest.fail("platform session check: get_platform() is %s, expected FakePlatform"
                    " (VARIETY_PLATFORM=%r; only live_windows items may run another backend)"
                    % (type(p).__name__, os.environ.get("VARIETY_PLATFORM")), pytrace=False)
    p.reset(tmp_path / "platform")
    yield
