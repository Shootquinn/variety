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

"""Util helpers (24 cases). All INV; DELTAS.md records each change."""

import os
import re

import pytest

from tests.characterization import _subject
from variety.Util import Util

# ------------------------------------------------------------------ U-01 (3)


@pytest.mark.parametrize(
    "image, expected",
    [
        pytest.param((2000, 1000), (120, 0), id="wider"),
        pytest.param((1000, 1000), (0, 420), id="taller"),
        pytest.param((3840, 2160), (0, 0), id="equal"),
    ],
)
def test_u01_compute_trimmed_offsets(image, expected):
    assert Util.compute_trimmed_offsets(image, (1920, 1080)) == expected


# ------------------------------------------------------------------ U-02 (2)


@pytest.mark.parametrize(
    "image, expected",
    [
        pytest.param((1000, 1000), (1920, 1920), id="taller"),
        pytest.param((4000, 1000), (4320, 1080), id="wider"),
    ],
)
def test_u02_get_scaled_size(image, expected):
    _subject.patch_display_size(1920, 1080)
    _subject.patch_image_size(image)
    assert Util.get_scaled_size("C:/img/any.jpg") == expected


# ------------------------------------------------------------------ U-03 (4)

LISTED = [".jpg", ".JPG", ".jpeg", ".JPEG", ".jxl", ".png", ".PNG", ".tiff", ".svg", ".bmp"]


def test_u03_is_image_listed_extensions():
    _subject.patch_pixbuf_formats(set())
    names = ["C:/img/a" + ext for ext in LISTED]
    still_gif = str(_subject.TESTS / "not-animated.gif")  # .gif opens the file (is_animated_gif)
    assert {n: Util.is_image(n) for n in names + [still_gif]} == {n: True for n in names + [still_gif]}


def test_u03_is_image_unlisted_extensions():
    _subject.patch_pixbuf_formats(set())
    names = ["C:/img/a.txt", "C:/img/a.jpe", "C:/img/a.ico", "C:/img/a.heic", "C:/img/noext"]
    assert {n: Util.is_image(n) for n in names} == {n: False for n in names}


def test_u03_is_image_webp_avif_without_formats():
    _subject.patch_pixbuf_formats(set())
    assert (Util.is_image("C:/img/a.webp"), Util.is_image("C:/img/a.AVIF")) == (False, False)


def test_u03_is_image_webp_avif_with_formats():
    _subject.patch_pixbuf_formats({"webp", "avif"})
    assert (Util.is_image("C:/img/a.webp"), Util.is_image("C:/img/a.AVIF")) == (True, True)


# ------------------------------------------------------------------ U-04 (2)


def test_u04_get_local_name_long_name_trimmed():
    name = "a" * 195 + "b" * 100 + ".png"
    assert Util.get_local_name("http://example.com/x/" + name) == "a" * 190 + "b" * 6 + ".png"


def test_u04_get_local_name_no_ensure_image():
    assert Util.get_local_name("http://example.com/x/file.txt", ensure_image=False) == "file.txt"
    assert Util.get_local_name("http://example.com/x/file.txt") == "file.txt.jpg"


# ------------------------------------------------------------------ U-05 (2)


def test_u05_find_unique_name_first(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"x")
    assert Util.find_unique_name(str(tmp_path / "a.jpg")) == str(tmp_path / "a_1.jpg")


def test_u05_find_unique_name_second(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"x")
    (tmp_path / "a_1.jpg").write_bytes(b"x")
    assert Util.find_unique_name(str(tmp_path / "a.jpg")) == str(tmp_path / "a_2.jpg")


# ------------------------------------------------------------------ U-06 (3)


def test_u06_list_files_files_filtered(tmp_path):
    keep = tmp_path / "keep.jpg"
    skip = tmp_path / "skip.png"
    keep.write_bytes(b"x")
    skip.write_bytes(b"x")
    missing = tmp_path / "missing.jpg"
    result = list(
        Util.list_files(files=[str(keep), str(skip), str(missing)], filter_func=lambda f: f.endswith(".jpg"))
    )
    assert result == [str(keep)]


def test_u06_list_files_folder_walk_not_randomized(tmp_path):
    root = tmp_path / "pics"
    (root / "sub").mkdir(parents=True)
    for rel in ("a.jpg", "b.jpg", "sub/c.jpg"):
        (root / rel).write_bytes(b"x")
    result = list(Util.list_files(folders=[str(root)], randomize=False))
    assert result == [
        os.path.join(str(root), "a.jpg"),
        os.path.join(str(root), "b.jpg"),
        os.path.join(str(root), "sub", "c.jpg"),
    ]


def test_u06_list_files_max_files_cap(tmp_path):
    root = tmp_path / "pics"
    root.mkdir()
    for i in range(5):
        (root / ("f%d.jpg" % i)).write_bytes(b"x")
    result = list(Util.list_files(folders=[str(root)], max_files=2, randomize=False))
    assert result == [os.path.join(str(root), "f0.jpg"), os.path.join(str(root), "f1.jpg")]


# ------------------------------------------------------------------ U-07 (3)


def test_u07_collapseuser_home_prefix():
    _subject.set_home("C:/Users/charuser")
    assert Util.collapseuser("C:/Users/charuser/.config/variety") == "~/.config/variety"


def test_u07_collapseuser_non_home_unchanged():
    _subject.set_home("C:/Users/charuser")
    assert Util.collapseuser("D:/other/charuser/x") == "D:/other/charuser/x"


def test_u07_collapseuser_backslash_home():
    """INV (DL-7; formerly `..._raises`): a native home is
    escaped and matched with its separator kept."""
    _subject.set_home("C:\\Users\\charuser")
    assert Util.collapseuser("C:\\Users\\charuser\\.config\\variety") == "~\\.config\\variety"


# ------------------------------------------------------------------ U-08 (1)


def test_u08_folderpath_windows():
    assert Util.folderpath("C:\\a\\b") == "c:\\a\\b\\"  # DL-13


# ------------------------------------------------------------------ U-09 (2)


def test_u09_file_in_case_sensitive():
    """INV (DL-12): normcase; NTFS paths are case-insensitive."""
    assert (Util.file_in("C:\\a\\b.txt", "C:\\a"), Util.file_in("C:\\A\\b.txt", "C:\\a")) == (True, True)


def test_u09_same_file_paths_slashes():
    assert Util.same_file_paths("C:/a/b/c.jpg", "C:\\a\\b\\c.jpg") is True


# ------------------------------------------------------------------ U-10 (1)


def test_u10_copy_with_replace(tmp_path):
    src = tmp_path / "src.txt"
    dst = tmp_path / "dst.txt"
    src.write_text("hello NAME at PLACE, NAME\n", encoding="utf8")
    Util.copy_with_replace(str(src), str(dst), {"NAME": "x", "PLACE": "y"})
    assert dst.read_text(encoding="utf8") == "hello x at y, x\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dst.txt", "src.txt"]


# ------------------------------------------------------------------ U-11 (1)


def test_u11_safe_unlink_missing(tmp_path):
    Util.safe_unlink(str(tmp_path / "missing.jpg"))
    assert not (tmp_path / "missing.jpg").exists()
