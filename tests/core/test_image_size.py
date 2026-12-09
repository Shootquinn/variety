"""IS-01..IS-06: image size, format gate and thumbnails on Pillow (TP-2.4b).

Reads only: `tests/test.jpg`, `tests/fake_image.jpg`, `tests/test.svg`; any
file a case needs is written under `tmp_path`.

Declared API (2.4b red stage; frozen at the suite review): `Util.get_size`,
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
    """IS-05 (O-8): SVG and JXL are not Pillow formats: get_size(svg) raises; extension path still accepts .svg."""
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
