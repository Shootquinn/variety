"""Root test configuration (TP-1.2).

Order matters: the gi/dbus/cairo stub is installed at import time of this
conftest, before pytest imports any upstream test module, and the Qt platform
is set before anything can import PySide6.
"""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from tests._stubs import gi_stub  # noqa: E402

gi_stub.install()

pytest_plugins = ["tests._harness.plugin", "pytester"]
