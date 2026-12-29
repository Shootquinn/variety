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

"""MD-01..MD-13: image metadata on pyexiv2.

Every case works on a `tmp_path` copy of `tests/test.jpg` (no sidecar unless
the row says so), `tests/test.svg` or `tests/fake_image.jpg`; no tracked file
is opened for write. Imports of `variety.core.metadata` are inside the cases
so a missing module fails each one.

API under test:
`variety.core.metadata.read(path) -> dict` (raises on any failure; `Util`
falls back to the JSON sidecar), `write(path, info) -> bool` (False and an
ERROR log on failure, temp file removed), `get_rating(path)`,
`set_rating(path, rating)`, and `_open(path)`, the one place a file becomes a
`pyexiv2.ImageData` (K-MD1 patches it). `Util.read_metadata`,
`write_metadata`, `get_rating`, `set_rating` keep their upstream signatures
and delegate.
"""

import inspect
import json
import logging
import os
import shutil
import threading
from pathlib import Path

import pytest

from variety.Util import Util

TESTS = Path(__file__).resolve().parents[1]
TEST_JPG = TESTS / "test.jpg"
TEST_SVG = TESTS / "test.svg"
FAKE_JPG = TESTS / "fake_image.jpg"

# The embedded dict of upstream `test_metadata` (TestUtil.py:52-65).
INFO = {
    "sourceURL": "b",
    "imageURL": "d",
    "sourceName": "a",
    "sourceLocation": "c",
    "sourceType": "flickr",
    "author": "автор",
    "authorURL": "url",
    "keywords": ["дума1", "дума2"],
    "headline": "проба1 проба1",
    "description": "проба2 проба2",
    "sfwRating": 50,
    "extraData": {"key1": "val1", "key2": "val2"},
}
# A different dict for round trips. `author` stays "автор": upstream writes
# Xmp.dc.creator only when absent and reads it first (Util.py:494-496, :556-559).
INFO_NEW = {
    "sourceURL": "https://example.invalid/page/новое",
    "imageURL": "https://example.invalid/img.jpg",
    "sourceName": "Источник",
    "sourceLocation": "loc/место",
    "sourceType": "wallhaven",
    "author": "автор",
    "authorURL": "https://example.invalid/автор",
    "keywords": ["ключ1", "key2", "ключ3"],
    "headline": "заголовок",
    "description": "описание текст",
    "sfwRating": 100,
    "extraData": {"ключ": "значение", "n": 1},
}
# For a file with no prior XMP any author round-trips.
INFO_FRESH = dict(INFO_NEW, author="новый автор")
RATING_KEYS = ("Xmp.xmp.Rating", "Exif.Image.Rating", "Exif.Image.RatingPercent")


def _copy(src, dest_dir, name=None):
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / (name or src.name)
    shutil.copyfile(src, dest)
    return str(dest)


def _jpg(tmp_path, sub="img"):
    """A copy of test.jpg without its sidecar; no tracked file is written."""
    return _copy(TEST_JPG, tmp_path / sub)


def _pyexiv2_keys(path, keys):
    """Present rating keys, read straight from the file with pyexiv2 (test-side check)."""
    import pyexiv2
    with open(path, "rb") as f:
        img = pyexiv2.ImageData(f.read())
    try:
        tags = {**img.read_xmp(), **img.read_exif()}
    finally:
        img.close()
    return {k: tags[k] for k in keys if k in tags}


def _pyexiv2_set(path, xmp=None, exif=None, iptc=None, comment=None):
    """Set or delete (value None) tags with pyexiv2; `comment` "" clears COM. Setup for MD-07, MD-11."""
    import pyexiv2
    with open(path, "rb") as f:
        img = pyexiv2.ImageData(f.read())
    try:
        if xmp:
            img.modify_xmp(xmp)
        if exif:
            img.modify_exif(exif)
        if iptc:
            img.modify_iptc(iptc)
        if comment == "":
            img.clear_comment()
        elif comment is not None:
            img.modify_comment(comment)
        data = img.get_bytes()
    finally:
        img.close()
    with open(path, "wb") as f:
        f.write(data)


# ------------------------------------------------------------ read / write


def test_md01_read_embedded(tmp_path):
    """MD-01: a sidecar-free copy of test.jpg reads the 12-key embedded dict; description is a str."""
    jpg = _jpg(tmp_path)
    got = Util.read_metadata(jpg)
    assert got == INFO
    assert type(got["description"]) is str


def test_md02_round_trip(tmp_path):
    """MD-02: write_metadata(copy, info) is True and read returns info."""
    jpg = _jpg(tmp_path)
    assert Util.write_metadata(jpg, INFO_NEW) is True
    assert Util.read_metadata(jpg) == INFO_NEW
    assert sorted(os.listdir(os.path.dirname(jpg))) == ["test.jpg"]


def test_md03_no_variety_namespace(tmp_path):
    """MD-03: a Pillow-made 8×8 JPEG with no XMP takes all 12 fields (needs registerNs)."""
    from PIL import Image
    d = tmp_path / "fresh"
    d.mkdir()
    jpg = str(d / "fresh.jpg")
    Image.new("RGB", (8, 8), (200, 30, 30)).save(jpg, "JPEG")
    assert Util.write_metadata(jpg, INFO_FRESH) is True
    assert Util.read_metadata(jpg) == INFO_FRESH
    assert not os.path.exists(jpg + ".metadata.json")


def test_md04_non_ascii_path(tmp_path):
    """MD-04: the MD-02 round trip under tmp_path/тест/."""
    jpg = _copy(TEST_JPG, tmp_path / "тест")
    assert Util.write_metadata(jpg, INFO_NEW) is True
    assert Util.read_metadata(jpg) == INFO_NEW
    assert not os.path.exists(jpg + ".metadata.json")


@pytest.mark.parametrize("sidecar", [True, False], ids=["with_sidecar", "without"])
def test_md05_fallback_read(tmp_path, sidecar):
    """MD-05: fake_image.jpg copy with a sidecar → the sidecar dict; without → None."""
    fake = _copy(FAKE_JPG, tmp_path / "fake")
    if sidecar:
        with open(fake + ".metadata.json", "w", encoding="utf8") as f:
            json.dump(INFO_NEW, f, ensure_ascii=False)
        assert Util.read_metadata(fake) == INFO_NEW
    else:
        assert Util.read_metadata(fake) is None


def test_md06_fallback_write(tmp_path):
    """MD-06: test.svg copy → write_metadata True, `<copy>.metadata.json` written; read returns it."""
    svg = _copy(TEST_SVG, tmp_path / "svg")
    before = Path(svg).read_bytes()
    assert Util.write_metadata(svg, INFO_NEW) is True
    sidecar = Path(svg + ".metadata.json")
    assert sidecar.is_file()
    assert json.loads(sidecar.read_text(encoding="utf8")) == INFO_NEW
    assert Util.read_metadata(svg) == INFO_NEW
    assert Path(svg).read_bytes() == before


# ------------------------------------------------------------ rating


@pytest.mark.parametrize("case", ["sequence", "clear", "range", "precedence"])
def test_md07_rating(tmp_path, case):
    """MD-07: upstream sequence; None clears the 3 keys; −10 → ValueError; Xmp > Exif > Percent // 25 + 1, int."""
    jpg = _jpg(tmp_path)
    if case == "sequence":
        assert Util.get_rating(jpg) is None
        for rating in (None, 4, -1, 0, None):
            Util.set_rating(jpg, rating)
            got = Util.get_rating(jpg)
            assert got == rating and (rating is None or type(got) is int), (rating, got)
    elif case == "clear":
        Util.set_rating(jpg, 4)
        assert set(_pyexiv2_keys(jpg, RATING_KEYS)) == set(RATING_KEYS)
        Util.set_rating(jpg, None)
        assert _pyexiv2_keys(jpg, RATING_KEYS) == {}
    elif case == "range":
        before = Path(jpg).read_bytes()
        with pytest.raises(ValueError):
            Util.set_rating(jpg, -10)
        assert Path(jpg).read_bytes() == before
    else:
        _pyexiv2_set(jpg, xmp={"Xmp.xmp.Rating": "2"},
                     exif={"Exif.Image.Rating": "4", "Exif.Image.RatingPercent": "50"})
        steps = []
        steps.append(Util.get_rating(jpg))
        _pyexiv2_set(jpg, xmp={"Xmp.xmp.Rating": None})
        steps.append(Util.get_rating(jpg))
        _pyexiv2_set(jpg, exif={"Exif.Image.Rating": None})
        steps.append(Util.get_rating(jpg))
        assert steps == [2, 4, 3]
        assert all(type(s) is int for s in steps), steps


# ------------------------------------------------------------ API, threads, open target


def test_md08_delegate_signatures():
    """MD-08 (invariant): the 4 metadata functions keep their upstream signatures."""
    got = {n: str(inspect.signature(getattr(Util, n)))
           for n in ("read_metadata", "write_metadata", "get_rating", "set_rating")}
    assert got == {
        "read_metadata": "(filename)",
        "write_metadata": "(filename, info)",
        "get_rating": "(filename)",
        "set_rating": "(filename, rating)",
    }


def test_md09_concurrent_reads(tmp_path):
    """MD-09: 8 threads × 20 reads of one copy → identical dicts, no exception."""
    jpg = _jpg(tmp_path)
    barrier = threading.Barrier(8)
    results, errors = [], []

    def worker():
        try:
            barrier.wait(timeout=30)
            for _ in range(20):
                results.append(Util.read_metadata(jpg))
        except BaseException as e:  # noqa: B036 - the harness violation must be seen here
            errors.append(repr(e))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    assert errors == []
    assert len(results) == 160
    assert all(r == INFO for r in results)


@pytest.mark.parametrize("layer", ["core", "util"])
def test_md10_open_target(tmp_path, caplog, layer):
    """MD-10: target held open: [core] write False, logged, target unchanged, no other file;
    [util] upstream fallback: True and the sidecar in tmp_path."""
    jpg = _jpg(tmp_path)
    before = Path(jpg).read_bytes()
    caplog.set_level(logging.ERROR)
    with open(jpg, "rb"):
        if layer == "core":
            from variety.core import metadata
            assert metadata.write(jpg, INFO_NEW) is False
            assert any(r.levelno >= logging.ERROR for r in caplog.records), caplog.records
        else:
            assert Util.write_metadata(jpg, INFO_NEW) is True
    assert Path(jpg).read_bytes() == before
    names = sorted(os.listdir(os.path.dirname(jpg)))
    if layer == "core":
        assert names == ["test.jpg"]
    else:
        assert names == ["test.jpg", "test.jpg.metadata.json"]
        with open(jpg + ".metadata.json", encoding="utf8") as f:
            assert json.load(f) == INFO_NEW


# ------------------------------------------------------------ description read order


def test_md11_description_read_order(tmp_path):
    """MD-11: first non-empty of COM, ImageDescription, UserComment, (XPComment), Caption,
    Xmp.dc.description; each deletion exposes the next target."""
    jpg = _jpg(tmp_path)
    _pyexiv2_set(jpg, comment="",
                 exif={"Exif.Image.ImageDescription": "d1", "Exif.Photo.UserComment": "d2"},
                 iptc={"Iptc.Application2.Caption": "d4"},
                 xmp={"Xmp.dc.description": "d5"})
    steps = [Util.read_metadata(jpg)["description"]]
    _pyexiv2_set(jpg, exif={"Exif.Image.ImageDescription": None})
    steps.append(Util.read_metadata(jpg)["description"])
    _pyexiv2_set(jpg, exif={"Exif.Photo.UserComment": None})
    steps.append(Util.read_metadata(jpg)["description"])
    _pyexiv2_set(jpg, iptc={"Iptc.Application2.Caption": None})
    steps.append(Util.read_metadata(jpg)["description"])
    _pyexiv2_set(jpg, comment="c0")
    steps.append(Util.read_metadata(jpg)["description"])
    assert steps == ["d1", "d2", "d4", "d5", "c0"]
    assert all(type(s) is str for s in steps), steps


# ------------------------------------------------------------ description None vs "" on write

DESC = "проба2 проба2"
_DESC_TAGS = ("Exif.Image.ImageDescription", "Exif.Photo.UserComment",
              "Iptc.Application2.Caption", "Xmp.dc.description")


def _description_targets(path):
    """COM text and the four tag targets present, read straight from the file with pyexiv2."""
    import pyexiv2
    with open(path, "rb") as f:
        img = pyexiv2.ImageData(f.read())
    try:
        com = img.read_comment()
        tags = {**img.read_exif(), **img.read_iptc(), **img.read_xmp()}
    finally:
        img.close()
    return com, {k: tags[k] for k in _DESC_TAGS if k in tags}


@pytest.mark.parametrize("case", ["none", "empty"])
def test_md12_description_none_vs_empty(tmp_path, case):
    """MD-12: `description: None` clears COM only (GExiv2 `clear_comment`); `""` deletes the five targets."""
    jpg = _jpg(tmp_path)
    assert Util.write_metadata(jpg, {"description": None if case == "none" else ""}) is True
    assert not os.path.exists(jpg + ".metadata.json")
    com, tags = _description_targets(jpg)
    assert com == ""
    if case == "none":
        assert tags.get("Exif.Image.ImageDescription") == DESC, tags
        assert tags.get("Exif.Photo.UserComment") == DESC, tags
        assert tags.get("Iptc.Application2.Caption") == DESC, tags
        assert tags.get("Xmp.dc.description") == {'lang="x-default"': DESC}, tags
        assert Util.read_metadata(jpg)["description"] == DESC
    else:
        assert tags == {}, tags
        assert Util.read_metadata(jpg)["description"] is None


# ------------------------------------------------------------ held target: bounded replace retry


@pytest.mark.parametrize("case", ["released", "held"])
def test_md13_replace_retry(tmp_path, monkeypatch, case):
    """MD-13: a target held open by another handle. [released]: the hold ends after the
    first replace, `set_rating` returns after 2 replace calls; [held]: the hold stays, `PermissionError`
    after `_REPLACE_TRIES` calls, file bytes unchanged, no temp file left."""
    from variety.core import metadata
    jpg = _jpg(tmp_path)
    before = Path(jpg).read_bytes()
    real = os.replace
    calls = []
    h = open(jpg, "rb")
    try:
        if case == "held":
            tries = metadata._REPLACE_TRIES
            monkeypatch.setattr(metadata, "_REPLACE_WAIT", 0.01)

        def spy(src, dst):
            calls.append(dst)
            try:
                return real(src, dst)
            finally:
                if case == "released" and len(calls) == 1:
                    h.close()

        monkeypatch.setattr(metadata.os, "replace", spy)
        if case == "released":
            metadata.set_rating(jpg, 3)
            assert len(calls) == 2, calls
        else:
            with pytest.raises(PermissionError):
                metadata.set_rating(jpg, 3)
            assert len(calls) == tries, calls
            assert Path(jpg).read_bytes() == before
    finally:
        h.close()
        monkeypatch.undo()
    if case == "released":
        assert metadata.get_rating(jpg) == 3
    assert sorted(os.listdir(os.path.dirname(jpg))) == ["test.jpg"]
