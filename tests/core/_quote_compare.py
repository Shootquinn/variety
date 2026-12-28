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

"""Pixel metric for the quote renderer.

`fraction(a, b)`: `ImageChops.difference` on RGB; a pixel counts when its largest channel
delta is over `THRESHOLD` (32); the result is counted / total. `CONTROLS` holds the measured
QW-04 control fractions against [short]. `TOLERANCE` is frozen as the literal
min(0.005, min(CONTROLS) / 2) = 0.004206 / 2.
"""

from PIL import Image, ImageChops

THRESHOLD = 32
TOLERANCE = 0.002103  # frozen: min(0.005, CONTROLS['color'] / 2)
# QW-04 fractions of 1920 x 1080 = 2,073,600 px (measured; counted pixels in comments)
CONTROLS = {
    "color": 0.004206211419753086,  # 8,722
    "shift3": 0.007768132716049383,  # 16,108
    "wrap_narrower": 0.03901572145061728,  # 80,903
    "font": 0.03716724537037037,  # 77,070
}


def _rgb(img):
    if not isinstance(img, Image.Image):
        with Image.open(img) as im:
            return im.convert("RGB")
    return img.convert("RGB")


def counted(a, b):
    """Pixels whose largest channel delta exceeds THRESHOLD; sizes must match."""
    a, b = _rgb(a), _rgb(b)
    assert a.size == b.size, (a.size, b.size)
    r, g, bl = ImageChops.difference(a, b).split()
    peak = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    return peak.point(lambda v: 255 if v > THRESHOLD else 0).histogram()[255]


def fraction(a, b):
    """counted(a, b) / pixel count."""
    a = _rgb(a)
    return counted(a, b) / float(a.size[0] * a.size[1])
