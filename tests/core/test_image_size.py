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

"""IS-01..IS-06: image size, format gate and thumbnails on Pillow.

Reads only: `tests/test.jpg`, `tests/fake_image.jpg`, `tests/test.svg`; any
file a case needs is written under `tmp_path`.

API: `Util.get_size`,
`Util.is_image`, `Util.get_thumbnail_data` keep their upstream signatures;
`variety.Util._IMAGE_FORMATS` is the Pillow-derived set of optional formats
(`"webp"` when `PIL.features.check("webp")`, `"avif"` when
`features.check("avif")`) that replaces `_PIXBUF_SUPPORTED_FORMATS`.
"""

import io
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
TEST_JPG = str(TESTS / "test.jpg")
TEST_SVG = str(TESTS / "test.svg")
FAKE_JPG = str(TESTS / "fake_image.jpg")


def _util():
    from variety.Util import Util
    return Util


def test_is01_get_size():
    """IS-01: `get_size(test.jpg)` == (32, 32)."""
    assert _util().get_size(TEST_JPG) == (32, 32)


def test_is02_get_size_non_image():
    """IS-02: `get_size(fake_image.jpg)` raises."""
    with pytest.raises(Exception):
        _util().get_size(FAKE_JPG)


@pytest.mark.parametrize("path, expected", [(TEST_JPG, True), (FAKE_JPG, False)],
                         ids=["test_jpg", "fake_image"])
def test_is03_is_image_check_contents(path, expected):
    """IS-03: `is_image(check_contents=True)`: test.jpg True; fake_image.jpg False."""
    assert _util().is_image(path, check_contents=True) is expected


@pytest.mark.parametrize("case", ["accepted", "formats_emptied"])
def test_is04_format_gate(monkeypatch, case):
    """IS-04: `.webp`, `.avif` accepted on this Pillow; with `_IMAGE_FORMATS` emptied both rejected."""
    import variety.Util as util_module
    if case == "formats_emptied":
        monkeypatch.setattr(util_module, "_IMAGE_FORMATS", set())
        want = False
    else:
        assert {"webp", "avif"} <= set(util_module._IMAGE_FORMATS)
        want = True
    Util = util_module.Util
    assert Util.is_image("C:/pics/x.webp") is want
    assert Util.is_image("C:/pics/x.avif") is want


def test_is05_svg_and_jxl(tmp_path):
    """IS-05: SVG and JXL are not Pillow formats: get_size(svg) raises; extension path still accepts .svg."""
    Util = _util()
    with pytest.raises(Exception):
        Util.get_size(TEST_SVG)
    assert Util.is_image("C:/pics/x.svg") is True
    assert Util.is_image(TEST_SVG, check_contents=True) is False
    jxl = tmp_path / "x.jxl"
    jxl.write_bytes(b"\xff\x0a" + b"\x00" * 62)  # JXL naked codestream signature
    assert Util.is_image(str(jxl), check_contents=True) is False


def test_is06_thumbnail_data():
    """IS-06: `get_thumbnail_data(test.jpg, 16, 16)` → JPEG bytes that decode to ≤ 16×16."""
    from PIL import Image
    data = _util().get_thumbnail_data(TEST_JPG, 16, 16)
    assert isinstance(data, (bytes, bytearray)) and data[:2] == b"\xff\xd8"
    with Image.open(io.BytesIO(data)) as im:
        assert im.format == "JPEG"
        assert im.size[0] <= 16 and im.size[1] <= 16, im.size
