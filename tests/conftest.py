"""Root test configuration (TP-1.2).

Order matters: the gi/dbus/cairo stub is installed at import time of this
conftest, before pytest imports any upstream test module, and the Qt platform
is set before anything can import PySide6.
"""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from tests._stubs import gi_stub  # noqa: E402

gi_stub.install()

# Rule 8 (TP-2.2b): the guard scheduler is current from session start; a test
# that needs a scheduler sets one through monkeypatch.
from tests._harness import scheduler_guard  # noqa: E402

scheduler_guard.install()

pytest_plugins = ["tests._harness.plugin", "pytester"]
