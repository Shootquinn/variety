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

r"""SN-01..SN-03, FL-01, FL-02: file-name sanitizer and path length.

- `Util.sanitize_filename`: upstream character filter, then trailing `.` and space stripped
  (empty → `_`), then `_` prefixed when `ntpath.isreserved` is True.
- `Util.fit_filename(folder, name, reserve=0)`: folder longer than 248 (`MAX_PATH` − 12) →
  ValueError; `len(join(folder, name)) > 259 − reserve` → stem cut to fit, extension kept.
  Wired at `ImageFetcher.fetch` and `Downloader._local_filepath` with `reserve=8`: both paths
  are first written as `<path>.partial`. `Util.find_unique_name(filename,
  max_len=259)` keeps `<stem>_<i><ext>` within `max_len`. `LongPathsEnabled` is 0, so no
  `\\?\` prefix.
"""

import io
import os

import pytest
from PIL import Image

from variety.Util import Util

MAX_PATH_LEN = 259
MAX_DIR_LEN = 248
PARTIAL_LEN = MAX_PATH_LEN - Util.PARTIAL_RESERVE  # 237 = 259 - 22

# SN-01: upstream `Util.sanitize_filename` output at `characterization-dr2` (`Util.py:296-298`),
# computed from the tag's body.
SN01 = [
    ("wallhaven-dgeqoj.jpg", "wallhaven-dgeqoj.jpg"),
    ("photo-1500530855697-b586d89ba3ee.jpg", "photo-1500530855697-b586d89ba3ee.jpg"),
    ("IMG_0001.JPG", "IMG_0001.JPG"),
    ("My Picture (1).png", "My Picture (1).png"),
    ("bing_20261214_en-US.jpg", "bing_20261214_en-US.jpg"),
    ("a+b@c!d.jpeg", "a+b@c!d.jpeg"),
    ("Été à Paris.jpg", "_t_ _ Paris.jpg"),
    ("日本の風景.png", "_____.png"),
    ("Ünïcödé name.webp", "_n_c_d_ name.webp"),
    ("x,y.z.tiff", "x,y.z.tiff"),
    ("plain", "plain"),
    ("file.with.many.dots.jpg", "file.with.many.dots.jpg"),
    ("space in name .jpg", "space in name .jpg"),
    ("tab\tname.jpg", "tab_name.jpg"),
    ("slash_a_b.jpg", "slash_a_b.jpg"),
    ("quote'name.jpg", "quote_name.jpg"),
    ("percent%20name.jpg", "percent_20name.jpg"),
    ("emoji\U0001f600.png", "emoji_.png"),
    ("COMET.jpg", "COMET.jpg"),
    ("conference.png", "conference.png"),
]

SN02 = {
    "con": ("CON", "_CON"),
    "nul_multi": ("NUL.tar.gz", "_NUL.tar.gz"),
    "com1": ("com1.jpg", "_com1.jpg"),
    "lpt9": ("LPT9.png", "_LPT9.png"),
    "nul_txt": ("nul.txt", "_nul.txt"),
}

SN03 = {"dot": ("a.", "a"), "space": ("a ", "a")}


def test_sn01_ordinary_names_unchanged():
    """SN-01 (zero): 20 ordinary names → the upstream output."""
    got = [(name, Util.sanitize_filename(name)) for name in dict(SN01)]
    assert got == SN01


@pytest.mark.parametrize("case", sorted(SN02))
def test_sn02_reserved_stems(case):
    """SN-02: a reserved device stem (`ntpath.isreserved`) gets a `_` prefix."""
    name, want = SN02[case]
    assert Util.sanitize_filename(name) == want


@pytest.mark.parametrize("case", sorted(SN03))
def test_sn03_trailing_dot_space(case):
    """SN-03: trailing `.` and space stripped."""
    name, want = SN03[case]
    assert Util.sanitize_filename(name) == want


def _folder(tmp_path, total):
    """A folder path string under `tmp_path` of exactly `total` characters (not created)."""
    base = str(tmp_path)
    pad = total - len(base) - 1
    assert pad > 0, (base, total)
    return os.path.join(base, "d" * pad)


@pytest.mark.parametrize("case", ["fits", "long", "dir", "unique"])
def test_fl01_fit_filename(case, tmp_path):
    """FL-01: [fits] a short name unchanged; [long] a 300-character join → 259, extension
    kept; [dir] a 249-character folder → ValueError; [unique] `find_unique_name` on an
    existing fitted path stays ≤ 259."""
    if case == "fits":
        assert Util.fit_filename(str(tmp_path), "a.jpg") == "a.jpg"
    elif case == "long":
        folder = _folder(tmp_path, 150)
        name = "n" * (300 - 151 - 4) + ".jpg"
        assert len(os.path.join(folder, name)) == 300
        got = Util.fit_filename(folder, name)
        assert len(os.path.join(folder, got)) == MAX_PATH_LEN and got.endswith(".jpg"), got
    elif case == "dir":
        with pytest.raises(ValueError):
            Util.fit_filename(_folder(tmp_path, MAX_DIR_LEN + 1), "a.jpg")
    else:
        folder = str(tmp_path / "u")
        os.makedirs(folder)
        name = Util.fit_filename(folder, "n" * 300 + ".jpg")
        path = os.path.join(folder, name)
        open(path, "wb").close()
        unique = Util.find_unique_name(path)
        assert unique != path and len(unique) <= MAX_PATH_LEN, (len(unique), unique)


def _jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (400, 400), (90, 120, 150)).save(buf, "JPEG")
    return buf.getvalue()


class _Response:
    def __init__(self, url, body):
        self.url, self.body = url, body
        self.headers = {"content-type": "image/jpeg"}

    def iter_content(self, size):
        for i in range(0, len(self.body), size):
            yield self.body[i:i + size]


def _valid(name):
    return all(c.isascii() and (c.isalnum() or c in " ,.!-+@()_") for c in name)


@pytest.mark.parametrize("case", ["fetcher", "fetcher_dup", "downloader"])
def test_fl02_wiring(case, tmp_path, monkeypatch):
    """FL-02: a URL whose last segment is 400 characters: [fetcher] `ImageFetcher.fetch` into a
    150-character folder → written file exists, path ≤ 237 (259 − `PARTIAL_RESERVE` 22), sanitized;
    [fetcher_dup] a file without metadata already at the fitted name → the
    `find_unique_name` branch, a new file, path ≤ 237; [downloader]
    `Downloader._local_filepath` with that folder as `target_folder` → ≤ 237, sanitized."""
    folder = _folder(tmp_path, 150)
    os.makedirs(folder)
    url = "https://example.invalid/" + "é" * 100 + "x" * 296 + ".jpg"
    if case.startswith("fetcher"):
        from variety.ImageFetcher import ImageFetcher

        body = _jpeg()
        monkeypatch.setattr(Util, "request", lambda u, *a, **k: _Response(url, body))
        existing = None
        if case == "fetcher_dup":
            name = Util.fit_filename(folder, Util.get_local_name(url),
                                     reserve=Util.PARTIAL_RESERVE)
            existing = os.path.join(folder, name)
            with open(existing, "wb") as f:
                f.write(b"not an image")
        got = ImageFetcher.fetch(url, folder, verbose=False)
        assert got is not None and os.path.isfile(got), got
        # metadata written next to the .partial survives the fit
        assert (Util.read_metadata(got) or {}).get("imageURL") == url, got
        if existing:
            assert got != existing and got.endswith("_1.jpg"), got
            assert open(existing, "rb").read() == b"not an image", got
    else:
        from variety.plugins.downloaders.Downloader import Downloader

        class _D(Downloader):
            def download_one(self):
                return None

        d = _D(source=None)
        d.target_folder = folder
        got = d._local_filepath(url=url)
    assert len(got) <= PARTIAL_LEN and os.path.dirname(got) == folder, (len(got), got)
    assert _valid(os.path.basename(got)), got
