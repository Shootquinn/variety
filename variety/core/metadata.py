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

"""Image metadata on pyexiv2 (replaces GExiv2 `VarietyMetadata`).

API: `read(path) -> dict` raises on any backend failure; `write(path, info) -> bool`
never raises (False, ERROR log, temp file removed); `get_rating(path)` and
`set_rating(path, rating)` raise on backend failure; `_open(path)` is the one
bytes -> `pyexiv2.ImageData` point; `COMMENT_READ_ORDER` is the description
read order (GExiv2 `gexiv2_metadata_get_comment`). The JSON sidecar fallback
stays in `variety.Util`.

Files are read as bytes (`pyexiv2.Image(path)` fails on a non-ASCII directory)
and written back through a temp file in the same directory and `os.replace`.
The replace is tried up to `_REPLACE_TRIES` times, `_REPLACE_WAIT` seconds apart, on
`PermissionError` only: a sync client or the indexer holds a
just-written file in a OneDrive folder for a moment, and `os.replace` onto a held
target raises winerror 5. The last error is re-raised.

`read`, `write`, `get_rating` and `set_rating` run under one module `threading.RLock`:
IPC requests reach the engine from the server
thread while the scheduler and worker threads also touch metadata.
"""

import functools
import json
import logging
import os
import shutil
import tempfile
import threading
import time

import pyexiv2

logger = logging.getLogger("variety")

VARIETY_NS = "https://launchpad.net/variety/"
pyexiv2.registerNs(VARIETY_NS, "variety")

COMMENT = "COM"  # the JPEG comment segment
# First non-empty wins (GExiv2 get_comment order).
COMMENT_READ_ORDER = (
    COMMENT,
    "Exif.Image.ImageDescription",
    "Exif.Photo.UserComment",
    "Exif.Image.XPComment",
    "Iptc.Application2.Caption",
    "Xmp.dc.description",
    "Xmp.acdsee.notes",
)
# GExiv2 set_comment targets less XPComment (ImageDescription precedes it on read).
_COMMENT_EXIF = ("Exif.Image.ImageDescription", "Exif.Photo.UserComment")
_COMMENT_IPTC = ("Iptc.Application2.Caption",)
_COMMENT_XMP = ("Xmp.dc.description",)

_STRING_KEYS = (
    "sourceName",
    "sourceLocation",
    "sourceURL",
    "sourceType",
    "imageURL",
    "author",
    "authorURL",
    "noOriginPage",
)
_RATING_KEYS = ("Xmp.xmp.Rating", "Exif.Image.Rating", "Exif.Image.RatingPercent")
_REPLACE_TRIES = 10
_REPLACE_WAIT = 0.1  # seconds between replace tries


_lock = threading.RLock()


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with _lock:
            return fn(*args, **kwargs)
    return wrapper


def _open(path):
    """The file's bytes as a `pyexiv2.ImageData`; the caller closes it."""
    with open(path, "rb") as f:
        return pyexiv2.ImageData(f.read())


def _section(reader):
    """One metadata section; a section that fails to decode reads as empty
    (upstream read each tag under its own `except`)."""
    try:
        return reader()
    except Exception:
        logger.debug("metadata section unreadable", exc_info=True)
        return {}


def _tags(img):
    tags = {}
    tags.update(_section(img.read_exif))
    tags.update(_section(img.read_iptc))
    tags.update(_section(img.read_xmp))
    try:
        tags[COMMENT] = img.read_comment()
    except Exception:
        logger.debug("JPEG comment unreadable", exc_info=True)
    return tags


def _first(value):
    return value[0] if isinstance(value, list) else value


def _text(value):
    """Unwrap a LangAlt dict to its x-default text; first item of a list."""
    if isinstance(value, dict):
        return value.get('lang="x-default"', next(iter(value.values()), None))
    return _first(value)


def _comment(tags):
    for key in COMMENT_READ_ORDER:
        value = _text(tags.get(key))
        if value:
            return value
    return None


def _replace(tmp, path):
    """`os.replace(tmp, path)`, retried on `PermissionError` (a held target); the last error is re-raised."""
    for attempt in range(_REPLACE_TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == _REPLACE_TRIES - 1:
                raise
            time.sleep(_REPLACE_WAIT)


def _save(path, img):
    """Write `img` back to `path` atomically; on any failure the temp file is removed."""
    data = img.get_bytes()
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=os.path.basename(path) + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        shutil.copymode(path, tmp)
        _replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


@_locked
def read(path):
    """The Variety info dict embedded in `path`; raises if the file cannot be read."""
    img = _open(path)
    try:
        tags = _tags(img)
    finally:
        img.close()

    info = {}
    for k in _STRING_KEYS:
        if "Xmp.variety." + k in tags:
            info[k] = tags["Xmp.variety." + k]
    try:
        info["sfwRating"] = int(tags["Xmp.variety.sfwRating"])
    except Exception:
        pass
    try:
        info["author"] = tags["Xmp.dc.creator"][0]
    except Exception:
        pass
    try:
        info["headline"] = _first(tags["Iptc.Application2.Headline"])
    except Exception:
        pass
    info["description"] = _comment(tags)
    try:
        info["extraData"] = json.loads(tags["Xmp.variety.extraData"])
    except Exception:
        pass
    if "Iptc.Application2.Keywords" in tags:
        info["keywords"] = tags["Iptc.Application2.Keywords"]
    elif "Xmp.dc.subject" in tags:
        info["keywords"] = tags["Xmp.dc.subject"]
    return info


@_locked
def write(path, info):
    """Embed `info` in `path`. True on success; False, logged, file unchanged on failure."""
    try:
        img = _open(path)
        try:
            present = _section(img.read_xmp)
            xmp, iptc, exif = {}, {}, {}
            comment, clear_com = None, False
            for k, v in sorted(info.items()):
                if k == "author" and "Xmp.dc.creator" not in present:
                    xmp["Xmp.dc.creator"] = [v]
                if k == "headline":
                    iptc["Iptc.Application2.Headline"] = v
                elif k == "description":
                    comment = v  # None: COM only (GExiv2 clear_comment); "": the five
                    clear_com = True
                elif k == "keywords":
                    if not isinstance(v, (list, tuple)):
                        v = [v]
                    iptc["Iptc.Application2.Keywords"] = list(v)
                    xmp["Xmp.dc.subject"] = list(v)
                elif k == "sfwRating":
                    xmp["Xmp.variety." + k] = str(int(v))
                elif k == "extraData":
                    xmp["Xmp.variety." + k] = json.dumps(v, sort_keys=True)
                else:
                    if not isinstance(v, str):  # GExiv2 set_tag_string took str only
                        raise TypeError("%s: expected str, got %s" % (k, type(v).__name__))
                    xmp["Xmp.variety." + k] = v
            if comment is not None:
                value = comment or None  # "" deletes the five targets; None leaves them
                exif.update(dict.fromkeys(_COMMENT_EXIF, value))
                iptc.update(dict.fromkeys(_COMMENT_IPTC, value))
                xmp.update(dict.fromkeys(_COMMENT_XMP, value))
            if xmp:
                img.modify_xmp(xmp)
            if iptc:
                img.modify_iptc(iptc)
            if exif:
                img.modify_exif(exif)
            if comment:
                img.modify_comment(comment)
            elif clear_com:
                img.clear_comment()
            _save(path, img)
        finally:
            img.close()
        return True
    except Exception:
        logger.exception("Could not write metadata into %s", path)
        return False


@_locked
def get_rating(path):
    """Rating -1..5 from Xmp.xmp.Rating > Exif.Image.Rating > RatingPercent // 25 + 1, or None."""
    img = _open(path)
    try:
        tags = {**_section(img.read_xmp), **_section(img.read_exif)}
    finally:
        img.close()
    rating = None
    if "Xmp.xmp.Rating" in tags:
        rating = int(tags["Xmp.xmp.Rating"])
    elif "Exif.Image.Rating" in tags:
        rating = int(tags["Exif.Image.Rating"])
    elif "Exif.Image.RatingPercent" in tags:
        rating = int(tags["Exif.Image.RatingPercent"]) // 25 + 1
    if rating is not None:
        rating = max(-1, min(5, rating))
    return rating


@_locked
def set_rating(path, rating):
    """Set the rating (-1..5) or clear it (None); raises ValueError before any file open."""
    if rating is not None and (rating < -1 or rating > 5):
        raise ValueError("Rating should be between -1 and 5, or None")
    img = _open(path)
    try:
        present = {**_section(img.read_xmp), **_section(img.read_exif)}
        if rating is None:
            xmp = {"Xmp.xmp.Rating": None} if "Xmp.xmp.Rating" in present else {}
            exif = {k: None for k in _RATING_KEYS[1:] if k in present}
        else:
            xmp = {"Xmp.xmp.Rating": str(rating)}
            exif = {"Exif.Image.Rating": str(max(0, rating))}
            if rating >= 1:
                exif["Exif.Image.RatingPercent"] = str((rating - 1) * 25)
            elif "Exif.Image.RatingPercent" in present:
                exif["Exif.Image.RatingPercent"] = None
        if xmp:
            img.modify_xmp(xmp)
        if exif:
            img.modify_exif(exif)
        _save(path, img)
    finally:
        img.close()
