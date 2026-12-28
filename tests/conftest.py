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

"""Root test configuration.

Order matters: the Qt platform is set before anything can import PySide6.
"""

import os

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
# Tests run on FakePlatform. setdefault, so a run started with another
# value keeps it and the platform session check below fires (PS-07).
os.environ.setdefault("VARIETY_PLATFORM", "fake")

# The guard scheduler is current from session start; a test
# that needs a scheduler sets one through monkeypatch.
from tests._harness import scheduler_guard  # noqa: E402

scheduler_guard.install()

pytest_plugins = ["tests._harness.plugin", "pytester"]


@pytest.fixture(autouse=True)
def _platform_session_check(request, tmp_path):
    """Every item except `live_windows` runs on FakePlatform, reset to this test's tmp_path."""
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
