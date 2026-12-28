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

"""Live tests: every item here runs inside
`preserved_desktop_state` through the autouse `desktop_state` fixture, which yields the
captured state. The plugin skips `live_windows` items without --run-live at setup (tryfirst),
before this fixture runs."""

import pytest


@pytest.fixture(autouse=True)
def desktop_state():
    from tests.live._desktop_state import preserved_desktop_state

    with preserved_desktop_state() as captured:
        yield captured
