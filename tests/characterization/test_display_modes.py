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

"""Display-mode plugins (16 cases). All INV.

Display patched to 1920x1080 (total 1920x1080 unless stated). The modes come
from the three builtin display-mode plugins through `_subject.display_modes()`.
"""

import pytest

from tests.characterization import _subject

IMAGE = "C:/img/wall.jpg"

BLUR_1920 = (
    r"-write mpr:src +delete "
    r"\( mpr:src -resize 1920x1080^ -gravity center -extent 1920x1080 -scale 10% -blur 0x3 -resize 1000% \) "
    r"\( mpr:src -resize 1920x1080 -background none -gravity center -extent 1920x1080 \) "
    r"-composite"
)
TILE_1920 = "-write mpr:x -delete -1 -size 1920x1080 tile:mpr:x "

# id -> (set_wallpaper_param, imagemagick_cmd) for a 1920x1080 image on a 1920x1080 display
EXPECTED = [
    ("os", ("os", None)),
    ("smart", ("zoom", None)),
    ("zoom", ("zoom", "-scale 1920x1080^ ")),
    ("fill-with-black", ("zoom", "-resize 1920x1080 -size 1920x1080 xc:black +swap -gravity center -composite")),
    ("fill-with-blur", ("zoom", BLUR_1920)),
    ("gnome-centered", ("centered", None)),
    ("gnome-scaled", ("scaled", None)),
    ("gnome-stretched", ("stretched", None)),
    ("gnome-zoom", ("zoom", None)),
    ("gnome-spanned", ("spanned", None)),
    ("gnome-wallpaper", ("wallpaper", None)),
]


def _run(mode_id, image=IMAGE):
    [mode] = [m for m in _subject.display_modes() if m.id == mode_id]
    data = mode.fn(image)
    return data.set_wallpaper_param, data.imagemagick_cmd


# ------------------------------------------------------------------ D-01 (11)


@pytest.mark.parametrize("mode_id, expected", EXPECTED, ids=[e[0] for e in EXPECTED])
def test_d01_mode_fn(mode_id, expected):
    _subject.patch_display_size(1920, 1080)
    _subject.patch_image_size({IMAGE: (1920, 1080)})
    assert _run(mode_id) == expected


# ------------------------------------------------------------------ D-02 (4)


def test_d02_smart_tiny_image_tiles():
    _subject.patch_display_size(1920, 1080)
    _subject.patch_image_size({IMAGE: (100, 100)})
    assert _run("smart") == ("zoom", TILE_1920)


def test_d02_smart_spanned():
    _subject.patch_display_size(1920, 1080, total=(3840, 1080))
    _subject.patch_image_size({IMAGE: (3840, 1080)})
    assert _run("smart") == ("spanned", None)


def test_d02_smart_far_ratio_blur():
    _subject.patch_display_size(1920, 1080)
    _subject.patch_image_size({IMAGE: (1080, 1920)})
    assert _run("smart") == ("zoom", BLUR_1920)


def test_d02_smart_get_size_error_zoom():
    _subject.patch_display_size(1920, 1080)
    _subject.patch_image_size({IMAGE: OSError("cannot identify image")})
    assert _run("smart") == ("zoom", None)


# ------------------------------------------------------------------ D-03 (1)


def test_d03_mode_order():
    assert [m.id for m in _subject.display_modes()] == [e[0] for e in EXPECTED]
