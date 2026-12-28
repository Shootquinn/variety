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

"""DD-01..DD-04: `Util` display sizes delegate to `Platform.display_geometry()`.

Geometry is set on the session FakePlatform (`get_platform().set_geometry`),
which the per-test fixture resets. `DisplayGeometry` is in physical pixels;
`hidpi_scaled=False` divides the primary size by the scale (upstream: logical
× scale = physical, `Util.py:638-650`).
"""

import inspect

from variety.platform import DisplayGeometry, get_platform


def _set(primary, virtual, scale):
    get_platform().set_geometry(DisplayGeometry(primary=primary, virtual=virtual, scale=scale))


def test_dd01_primary_physical():
    """DD-01: primary 2560×1440 at scale 1.5 → `get_primary_display_size()` == (2560, 1440)."""
    from variety.Util import Util
    _set((2560, 1440), (2560, 1440), 1.5)
    assert Util.get_primary_display_size() == (2560, 1440)


def test_dd02_primary_unscaled():
    """DD-02: primary 2560×1440 at scale 2.0, `hidpi_scaled=False` → (1280, 720)."""
    from variety.Util import Util
    _set((2560, 1440), (2560, 1440), 2.0)
    assert Util.get_primary_display_size(hidpi_scaled=False) == (1280, 720)


def test_dd03_virtual():
    """DD-03: virtual 4480×1440 → `get_multimonitor_display_size()` == (4480, 1440)."""
    from variety.Util import Util
    _set((2560, 1440), (4480, 1440), 1.0)
    assert Util.get_multimonitor_display_size() == (4480, 1440)


def test_dd04_signatures():
    """DD-04 (INV; known-bad `step2_4b.diff` hunk 4): both signatures as upstream."""
    from variety.Util import Util
    assert str(inspect.signature(Util.get_primary_display_size)) == "(hidpi_scaled=True)"
    assert str(inspect.signature(Util.get_multimonitor_display_size)) == "()"
