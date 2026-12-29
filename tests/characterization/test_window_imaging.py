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

"""Imaging builders (I-01..I-09). All INV; DELTAS.md records each change.

Source: variety/VarietyWindow.py :1252-1540. No built command is ever executed:
every test runs with `subprocess` in the VarietyWindow module replaced by a
recorder (autouse `_no_spawn`) and `shutil.which("magick")` patched, so the
`"convert"` fallback (C:\\Windows\\System32\\convert.exe on Windows, the
FAT-to-NTFS converter) is only compared as a string.
"""

import datetime
import os
import re
import time

import pytest

from tests.characterization import _subject

MAGICK = r"C:\vendor\imagemagick\magick.exe"
HEX32 = r"[0-9a-f]{32}"


@pytest.fixture(autouse=True)
def _no_spawn():
    _subject.patch_subprocess()
    _subject.patch_magick(MAGICK)
    _subject.patch_display_size(1920, 1080)


def _target_re(s, stem):
    return re.escape(os.path.join(s.wallpaper_folder, stem + "-")) + HEX32 + r"\.jpg"


# ---------------------------------------------------------------- I-01


def test_i01_no_filters():
    """I-01 (INV): no filters → None."""
    s = _subject.make_engine_subject(filters=[])
    assert s.build_imagemagick_filter_cmd(r"C:\img\pic.jpg", r"C:\out\t.jpg") is None


def test_i01_blank_filter():
    """I-01 (INV): the chosen filter is blank → None."""
    s = _subject.make_engine_subject(filters=["   "])
    assert s.build_imagemagick_filter_cmd(r"C:\img\pic.jpg", r"C:\out\t.jpg") is None


def test_i01_argv():
    """I-01[argv] (INV): [magick, file, -scale, WxH^, *shlex(filter, placeholders replaced), target]."""
    s = _subject.make_engine_subject(
        filters=[" -implode 0.5 -set label %FILENAME% -set comment '%FILEPATH%' "])
    argv = s.build_imagemagick_filter_cmd(r"C:\img\pic.jpg", r"C:\out\t.jpg")
    assert argv == [
        MAGICK, r"C:\img\pic.jpg", "-scale", "1920x1080^",
        "-implode", "0.5", "-set", "label", "pic.jpg", "-set", "comment", r"C:\img\pic.jpg",
        r"C:\out\t.jpg",
    ]


def test_i01_filepath_one_token():
    """I-01[unquoted] (DL-19): %FILEPATH% is substituted inside each token
    after POSIX shlex.split, so an unquoted Windows path is one token, verbatim."""
    s = _subject.make_engine_subject(filters=["-set comment %FILEPATH%"])
    argv = s.build_imagemagick_filter_cmd(r"C:\img\pic.jpg", r"C:\out\t.jpg")
    assert argv == [MAGICK, r"C:\img\pic.jpg", "-scale", "1920x1080^",
                    "-set", "comment", r"C:\img\pic.jpg", r"C:\out\t.jpg"]


# ---------------------------------------------------------------- I-02, I-03

FONTS = {
    "Serif 70": ("Serif:", "70", r"C:\Fonts\serif.ttf"),
    "Sans Bold 30": ("Sans:Bold", "30", r"C:\Fonts\sans-bold.ttf"),
}
CLOCK_TIME = datetime.datetime(2026, 12, 2, 15, 4, 5).timetuple()


def _clock_subject():
    s = _subject.make_engine_subject()
    s.options.clock_enabled = True
    s.options.clock_font = "Serif 70"
    s.options.clock_date_font = "Sans Bold 30"
    _subject.patch_fonts(FONTS)
    _subject.patch_time(time.mktime(CLOCK_TIME))
    return s


def test_i02_clock_disabled():
    """I-02 (INV): clock disabled → None."""
    s = _clock_subject()
    s.options.clock_enabled = False
    assert s.build_imagemagick_clock_cmd(r"C:\img\pic.jpg", r"C:\out\t.jpg") is None


def test_i02_clock_argv():
    """I-02 (INV): offsets (1000x1000 on 1920x1080 → voffset 420), fonts, strftime at the patched time."""
    s = _clock_subject()
    s.options.clock_filter = (
        "-font '%CLOCK_FONT_FILE' -pointsize %CLOCK_FONT_SIZE "
        "-annotate 0x0+[%HOFFSET+58]+[%VOFFSET+10] '%H:%M' "
        "-font '%DATE_FONT_FILE' -pointsize %DATE_FONT_SIZE "
        "-annotate +[%HOFFSET-3]+0 '%A, %B %d'")
    _subject.patch_image_size({r"C:\img\pic.jpg": (1000, 1000)})
    argv = s.build_imagemagick_clock_cmd(r"C:\img\pic.jpg", r"C:\out\t.jpg")
    assert argv == [
        MAGICK, r"C:\img\pic.jpg", "-scale", "1920x1080^",
        "-font", r"C:\Fonts\serif.ttf", "-pointsize", "70",
        "-annotate", "0x0+58+430", "15:04",
        "-font", r"C:\Fonts\sans-bold.ttf", "-pointsize", "30",
        "-annotate", "+-3+0", "Wednesday, December 02",
        r"C:\out\t.jpg",
    ]


def test_i03_replace_clock_filter_fonts():
    """I-03 (INV): the four font placeholders replaced from the patched fonts."""
    s = _clock_subject()
    out = s.replace_clock_filter_fonts(
        "a=%CLOCK_FONT_FILE b=%CLOCK_FONT_SIZE c=%DATE_FONT_FILE d=%DATE_FONT_SIZE")
    assert out == r"a=C:\Fonts\serif.ttf b=70 c=C:\Fonts\sans-bold.ttf d=30"


# ---------------------------------------------------------------- I-04


def test_i04_magick_found():
    """I-04 (INV): `which("magick")` finds it → its path."""
    s = _subject.make_engine_subject()
    _subject.patch_magick(r"D:\tools\magick.exe")
    assert s.get_magick_cmd() == r"D:\tools\magick.exe"


def test_i04_magick_absent_no_command():
    """I-04 (DL-17): no magick → `get_magick_cmd()` None; auto-rotate on
    returns its input and runs nothing (upstream returned "convert")."""
    s = _subject.make_engine_subject()
    _subject.patch_magick(None)
    rec = _subject.patch_subprocess(rc=0)
    assert s.get_magick_cmd() is None
    s.options.wallpaper_auto_rotate = True
    assert s.apply_auto_rotate(TO_SET) == TO_SET
    assert rec.calls == []


# ---------------------------------------------------------------- I-05

TO_SET = r"C:\img\pic.jpg"


def _mode_subject(mode_id, modes):
    s = _subject.make_engine_subject()
    s.options.wallpaper_display_mode = mode_id
    called = _subject.set_display_modes(s, modes)
    return s, called


def test_i05_unknown_mode():
    """I-05 (INV): unknown id → (to_set, "os"); no mode fn called."""
    s, called = _mode_subject("nope", [("zoom", {"set_wallpaper_param": "zoom"})])
    rec = _subject.patch_subprocess()
    assert s.apply_display_mode(TO_SET) == (TO_SET, "os")
    assert called == [] and rec.calls == []


def test_i05_static_no_cmd():
    """I-05 (INV): static mode, no cmd → (to_set, set_wallpaper_param); nothing run."""
    s, called = _mode_subject("zoom", [("os", {"set_wallpaper_param": "os"}),
                                       ("zoom", {"set_wallpaper_param": "zoom"})])
    rec = _subject.patch_subprocess()
    assert s.apply_display_mode(TO_SET) == (TO_SET, "zoom")
    assert called == [TO_SET] and rec.calls == []


def test_i05_cmd_rc0():
    """I-05 (INV): cmd, rc 0 → (target, "os"): upstream returns the local `mode`, not the param."""
    s, _called = _mode_subject("fill", [("fill", {"set_wallpaper_param": "zoom",
                                                  "imagemagick_cmd": "-resize '1920x1080^' -extent 1920x1080"})])
    rec = _subject.patch_subprocess(rc=0)
    target, param = s.apply_display_mode(TO_SET)
    assert param == "os"
    assert re.fullmatch(_target_re(s, "wallpaper-zoomed"), target)
    assert rec.calls == [("run", ([MAGICK, TO_SET, "-resize", "1920x1080^", "-extent", "1920x1080", target],),
                          {"check": False})]


def test_i05_magick_failure():
    """I-05 (INV): cmd, rc != 0 → (to_set, "os")."""
    s, _called = _mode_subject("fill", [("fill", {"set_wallpaper_param": "zoom", "imagemagick_cmd": "-resize 10x10"})])
    rec = _subject.patch_subprocess(rc=1)
    assert s.apply_display_mode(TO_SET) == (TO_SET, "os")
    assert [c.name for c in rec.calls] == ["run"]


def test_i05_fixed_image_path():
    """I-05 (INV): fixed_image_path → (fixed path, set_wallpaper_param); nothing run."""
    s, _called = _mode_subject("smart", [("smart", {"set_wallpaper_param": "scaled",
                                                    "imagemagick_cmd": "-resize 10x10",
                                                    "fixed_image_path": r"C:\gen\fixed.jpg"})])
    rec = _subject.patch_subprocess()
    assert s.apply_display_mode(TO_SET) == (r"C:\gen\fixed.jpg", "scaled")
    assert rec.calls == []


def test_i05_exception_returns_os_tuple():
    """I-05 (DL-18): an exception in the mode fn → `(to_set, "os")`."""
    s, _called = _mode_subject("bad", [("bad", RuntimeError("mode failed"))])
    assert s.apply_display_mode(TO_SET) == (TO_SET, "os")


# ---------------------------------------------------------------- I-06


def test_i06_auto_rotate_argv():
    """I-06 (INV): auto-rotate on → [magick, f, -auto-orient, target]; target returned."""
    s = _subject.make_engine_subject()
    s.options.wallpaper_auto_rotate = True
    rec = _subject.patch_subprocess(rc=0)
    out = s.apply_auto_rotate(TO_SET)
    assert re.fullmatch(_target_re(s, "wallpaper-auto-rotated"), out)
    assert rec.calls == [("run", ([MAGICK, TO_SET, "-auto-orient", out],), {"check": False})]


def test_i06_auto_rotate_failure():
    """I-06 (INV): rc != 0 → the original path."""
    s = _subject.make_engine_subject()
    s.options.wallpaper_auto_rotate = True
    _subject.patch_subprocess(rc=1)
    assert s.apply_auto_rotate(TO_SET) == TO_SET


# ---------------------------------------------------------------- I-07


def test_i07_clock_only_reuses_post_filter():
    """I-07 (INV): CLOCK_ONLY with a previous filtered image → that image; nothing run."""
    s = _subject.make_engine_subject(filters=["-blur 2"], post_filter_filename=r"C:\prev\filtered.jpg")
    rec = _subject.patch_subprocess()
    assert s.apply_filters(TO_SET, _subject.REFRESH_LEVEL.CLOCK_ONLY) == r"C:\prev\filtered.jpg"
    assert rec.calls == []


def test_i07_all_runs_filter():
    """I-07 (INV): ALL → filter cmd run; target returned and kept as post_filter_filename."""
    s = _subject.make_engine_subject(filters=["-blur 2"], post_filter_filename=r"C:\prev\filtered.jpg")
    rec = _subject.patch_subprocess(rc=0)
    out = s.apply_filters(TO_SET, _subject.REFRESH_LEVEL.ALL)
    assert re.fullmatch(_target_re(s, "wallpaper-filter"), out)
    assert s.post_filter_filename == out
    assert rec.calls == [("run", ([MAGICK, TO_SET, "-scale", "1920x1080^", "-blur", "2", out],),
                          {"check": False})]


# ---------------------------------------------------------------- I-08


def test_i08_copyto_default():
    """I-08 (INV; DL-15): "Default" → the pictures folder
    (`known_folders()["pictures"]`); the `is_home_encrypted` branch is gone.
    """
    s = _subject.make_engine_subject()
    _subject.patch_pictures_folder(r"C:\patched\Pictures")
    assert s.get_actual_copyto_folder("Default") == r"C:\patched\Pictures"


def test_i08_copyto_explicit():
    """I-08 (INV): an explicit folder → os.path.normpath of it."""
    s = _subject.make_engine_subject()
    assert s.get_actual_copyto_folder("C:/a/b/../c/") == r"C:\a\c"


def test_i08_copyto_operation(tmp_path):
    """I-08 (INV): copyto on → copy named variety-copied-wallpaper-<hash><ext> in the folder."""
    s = _subject.make_engine_subject()
    folder = tmp_path / "copyto"
    folder.mkdir()
    src = tmp_path / "src.jpg"
    src.write_bytes(b"not really a jpeg")
    s.options.copyto_enabled = True
    s.options.copyto_folder = str(folder)
    _subject.patch_executable([])
    rec = _subject.patch_subprocess()
    out = s.apply_copyto_operation(str(src))
    assert re.fullmatch(re.escape(str(folder) + os.sep) + "variety-copied-wallpaper-" + HEX32 + r"\.jpg", out)
    assert open(out, "rb").read() == b"not really a jpeg"
    assert rec.calls == []


# ---------------------------------------------------------------- I-09


def test_i09_apply_clock():
    """I-09 (INV): clock on → clock cmd run; target returned."""
    s = _clock_subject()
    s.options.clock_filter = "-annotate +[%HOFFSET+1]+[%VOFFSET+2] '%H:%M'"
    _subject.patch_image_size({TO_SET: (1920, 1080)})
    rec = _subject.patch_subprocess(rc=0)
    out = s.apply_clock(TO_SET)
    assert re.fullmatch(_target_re(s, "wallpaper-clock"), out)
    assert rec.calls == [("run", ([MAGICK, TO_SET, "-scale", "1920x1080^", "-annotate", "+1+2", "15:04", out],),
                          {"check": False})]
