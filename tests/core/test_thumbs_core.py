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

"""TG-01, TO-01, TA-01: the thumbnail core tables (upstream
`variety/ThumbsWindow.py:53-60`, `:277-302`, `:381-404`; `variety/ThumbsManager.py:33-59`,
`:326-329`, `:348-349`, `:400-440`; `variety/VarietyWindow.py:212-228`;
`variety/data/config/ui.conf:2-8`).

Interface this suite fixes: `variety.core.thumbs`, no toolkit import.
- `POSITIONS` = `("bottom", "top", "left", "right")`; `SIZES` = 60 .. 300 in steps of 30;
  `UNLIMITED` = `"Unlimited"`; `LIMITS` = 10, 50, 100, 200, 500, 1000, 2000, `UNLIMITED`.
- `strip_rect(area, position, breadth, total, bar=0)` → `(x, y, width, height)`. `area` is the
  work area `(x, y, width, height)`, `bar` the extent of the scroll bar along the strip,
  `position` a name of `POSITIONS`, `breadth` the `thumbs_size` value, `total` the sum
  of the thumbnail sizes along the strip. A vertical strip is
  `int(breadth * area width / area height)` wide.
- `hover_step(value, lower, upper, page, total, current, previous)` → `(value, speed)`; a call
  that moves nothing returns `(value, previous)`.
- `menu_origin(x, y, height)` → `(x, y)`.
- `limited(files, limit)` → a list.
- `ThumbsOptions` with `position` (a name of `POSITIONS`), `breadth`, `limit`;
  `load_options(config_folder)` → `ThumbsOptions` and writes `ui.conf` back;
  `save_options(config_folder, options)`. Records go to the `variety` logger.
- `add_action(kind, at_front, showing_kind, files, folders, file)` → `"front"`, `"reload"`,
  `"add"` or None.
"""

import importlib
import logging

import pytest

AREA_A = (0, 0, 1920, 1032)  # a primary display with a 48 px taskbar
AREA_B = (1920, -52, 1920, 1080)  # a second display right of and above the first
BREADTH = 120
SHORT, LONG = 600, 5000
BAR = 12  # a scroll bar's extent across the strip

# position -> area -> (rectangle at total 600, rectangle at total 5000), written out from
# `ThumbsWindow.py:277-302` (`_calc_position`, `update_size`) and `:53-60` (a vertical
# strip is int(120 * 1920 / 1032) = 223 wide on A and int(120 * 1920 / 1080) = 213 on B)
RECTS = {
    "bottom": {AREA_A: ((660, 912, 600, 120), (0, 912, 1920, 120)),
               AREA_B: ((2580, 908, 600, 120), (1920, 908, 1920, 120))},
    "top": {AREA_A: ((660, 0, 600, 120), (0, 0, 1920, 120)),
            AREA_B: ((2580, -52, 600, 120), (1920, -52, 1920, 120))},
    "left": {AREA_A: ((0, 216, 223, 600), (0, 0, 223, 1032)),
             AREA_B: ((1920, 188, 213, 600), (1920, -52, 213, 1080))},
    "right": {AREA_A: ((1697, 216, 223, 600), (1697, 0, 223, 1032)),
              AREA_B: ((3627, 188, 213, 600), (3627, -52, 213, 1080))},
}

# (value, lower, upper, page, total, current, previous) -> (value, speed), by hand from
# `ThumbsWindow.py:381-404` with total 1000: the left limit is 200, the right limit 800
HOVER = [
    ((2000, 0, 5000, 1000, 1000, 500, 3.0), (2000, 3.0)),  # middle three fifths: no move
    ((2000, 0, 5000, 1000, 1000, 0, 100), (1970.0, 30.0)),  # left end: 30 * 200^3 / 200^3
    ((2000, 0, 5000, 1000, 1000, 100, 100), (1996.25, 3.75)),  # 30 * 100^3 / 200^3
    ((2000, 0, 5000, 1000, 1000, 0, 0), (1999.9, 0.1)),  # the ramp: previous + 0.1
    ((400, 0, 5000, 1000, 1000, 0, 100), (385.0, 15.0)),  # damping: 30 * 400 / 800
    ((0, 0, 5000, 1000, 1000, 0, 7.0), (0, 7.0)),  # at the lower bound: no move
    ((2000, 0, 5000, 1000, 1000, 1000, 100), (2030.0, 30.0)),  # right end
    ((3600, 0, 5000, 1000, 1000, 1000, 100), (3615.0, 15.0)),  # damping: 30 * 400 / 800
]
HOVER_UPPER = ((4000, 0, 5000, 1000, 1000, 1000, 100), (4000.0, 0.0))  # upper - page: speed 0


def _thumbs():
    return importlib.import_module("variety.core.thumbs")


@pytest.mark.parametrize("case", ["bottom", "top", "left", "right", "hover", "menu_origin",
                                  "limit"])
def test_tg01_geometry_and_steps(case):
    """TG-01. [bottom], [top], [left], [right]: `strip_rect` on the two areas at
    breadth 120 and totals 600 and 5000 gives the rectangles of `RECTS`; a total equal to
    the area's length fills it. [hover] the eight points of `HOVER` and the point at
    `upper - page`. [menu_origin] above the pointer when `y - height >= 40`, else at it.
    [limit] 250 files: limit 200 → the first 200; `Unlimited` → 250; the input list is
    not changed."""
    thumbs = _thumbs()
    if case in RECTS:
        assert tuple(thumbs.POSITIONS) == ("bottom", "top", "left", "right")
        for area, (short, long) in RECTS[case].items():
            assert tuple(thumbs.strip_rect(area, case, BREADTH, SHORT)) == short, area
            assert tuple(thumbs.strip_rect(area, case, BREADTH, LONG)) == long, area
            length = area[2] if case in ("bottom", "top") else area[3]
            assert tuple(thumbs.strip_rect(area, case, BREADTH, length)) == long, area
            # `bar` is the extent of the scroll bar along the
            # strip. Below the area's length it adds nothing; past it the strip is `bar`
            # wider across and stays flush with its screen edge.
            assert tuple(thumbs.strip_rect(area, case, BREADTH, SHORT, bar=BAR)) == short, area
            assert tuple(thumbs.strip_rect(area, case, BREADTH, length, bar=BAR)) == long, area
            x, y, width, height = long
            grown = {"bottom": (x, y - BAR, width, height + BAR),
                     "top": (x, y, width, height + BAR),
                     "left": (x, y, width + BAR, height),
                     "right": (x - BAR, y, width + BAR, height)}[case]
            assert tuple(thumbs.strip_rect(area, case, BREADTH, LONG, bar=BAR)) == grown, area
            # the extent across is at most the area's extent on that axis
            limit = area[3] if case in ("bottom", "top") else area[2]
            wide = thumbs.strip_rect(area, case, BREADTH, LONG, bar=10 * limit)
            assert (wide[3] if case in ("bottom", "top") else wide[2]) == limit, (area, wide)
            assert (wide[0], wide[1]) == (area[0], area[1]), (area, wide)
        assert tuple(thumbs.strip_rect(AREA_A, "bottom", BREADTH, LONG, bar=BAR)) == (
            0, 900, 1920, 132)
        with pytest.raises((KeyError, ValueError)):
            thumbs.strip_rect(AREA_A, "diagonal", BREADTH, SHORT)
        return
    if case == "hover":
        for args, want in HOVER + [HOVER_UPPER]:
            got = thumbs.hover_step(*args)
            assert tuple(got) == pytest.approx(want), (args, got)
        return
    if case == "menu_origin":
        assert tuple(thumbs.menu_origin(500, 300, 200)) == (500, 100)
        assert tuple(thumbs.menu_origin(500, 240, 200)) == (500, 40)
        assert tuple(thumbs.menu_origin(500, 230, 200)) == (500, 230)
        return
    files = ["f%03d.jpg" % i for i in range(250)]
    assert thumbs.limited(files, 200) == files[:200]
    assert thumbs.limited(files, thumbs.UNLIMITED) == files
    assert thumbs.limited(files[:5], 10) == files[:5]
    assert len(files) == 250
    assert list(thumbs.SIZES) == [60, 90, 120, 150, 180, 210, 240, 270, 300]
    assert list(thumbs.LIMITS) == [10, 50, 100, 200, 500, 1000, 2000, "Unlimited"]


def _conf(folder):
    from configobj import ConfigObj

    return ConfigObj(str(folder / "ui.conf"))


def _values(options):
    return options.position, options.breadth, options.limit


@pytest.mark.parametrize("case", ["defaults", "roundtrip", "bad", "keeps"])
def test_to01_ui_conf(case, tmp_path, caplog):
    """TO-01. [defaults] no file → bottom, 120, 200, and the file then holds the
    three keys with those values. [roundtrip] top, 180, 50 saved and loaded equal; the
    limit `Unlimited` the same. [bad] `thumbs_position = diagonal`, `thumbs_size = x`,
    `thumbs_limit = many`, one at a time → that key's default, the two others kept, one
    record at WARNING or above. [keeps] a fourth key of the file is there after a save
    and after a load."""
    thumbs = _thumbs()
    if case == "defaults":
        options = thumbs.load_options(str(tmp_path))
        assert _values(options) == ("bottom", 120, 200)
        conf = _conf(tmp_path)
        assert (conf["thumbs_position"], conf["thumbs_size"], conf["thumbs_limit"]) == (
            "bottom", "120", "200"), dict(conf)
        return
    if case == "roundtrip":
        for position, breadth, limit in (("top", 180, 50), ("left", 60, thumbs.UNLIMITED)):
            options = thumbs.ThumbsOptions()
            options.position, options.breadth, options.limit = position, breadth, limit
            thumbs.save_options(str(tmp_path), options)
            assert _values(thumbs.load_options(str(tmp_path))) == (position, breadth, limit)
        assert _conf(tmp_path)["thumbs_limit"] == "Unlimited"
        return
    if case == "keeps":
        (tmp_path / "ui.conf").write_text(
            "thumbs_position = right\nthumbs_size = 90\nthumbs_limit = 10\nother_key = kept\n",
            encoding="utf-8")
        options = thumbs.load_options(str(tmp_path))
        assert _values(options) == ("right", 90, 10)
        assert _conf(tmp_path)["other_key"] == "kept"
        options.breadth = 150
        thumbs.save_options(str(tmp_path), options)
        conf = _conf(tmp_path)
        assert (conf["other_key"], conf["thumbs_size"]) == ("kept", "150"), dict(conf)
        return
    good = {"thumbs_position": "top", "thumbs_size": "180", "thumbs_limit": "50"}
    bad = {"thumbs_position": "diagonal", "thumbs_size": "x", "thumbs_limit": "many"}
    want = {"thumbs_position": ("bottom", 180, 50), "thumbs_size": ("top", 120, 50),
            "thumbs_limit": ("top", 180, 200)}
    for key in good:
        text = dict(good, **{key: bad[key]})
        (tmp_path / "ui.conf").write_text(
            "".join("%s = %s\n" % pair for pair in text.items()), encoding="utf-8")
        caplog.clear()
        with caplog.at_level(logging.DEBUG, logger="variety"):
            options = thumbs.load_options(str(tmp_path))
        assert _values(options) == want[key], key
        records = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert len(records) == 1, (key, [r.getMessage() for r in records])
        assert key in records[0].getMessage(), records[0].getMessage()


FOLDER = "C:\\walls\\nature"
LISTED = [FOLDER + "\\a.jpg", FOLDER + "\\b.jpg"]
NEW = FOLDER + "\\new.jpg"


@pytest.mark.parametrize("case", ["history_front", "history_reload", "downloads_showing",
                                  "folder_match"])
def test_ta01_add_rule(case):
    """TA-01: `add_action`, the rule of the GTK port object
    (`VarietyWindow.py:212-228`). [history_front] history showing, `at_front` → `front`;
    no window, or another kind showing → None. [history_reload] history showing, not
    `at_front` → `reload`; a file already listed still reloads. [downloads_showing]
    downloads showing and the file not listed → `add`; listed → None; history showing
    and no folders → None. [folder_match] a preview whose folders hold the file → `add`;
    a folder that does not hold it → None; a folder whose name starts with the file's
    folder name → None; the file already listed → None."""
    add = _thumbs().add_action
    if case == "history_front":
        assert add("history", True, "history", LISTED, None, NEW) == "front"
        assert add("history", True, None, [], None, NEW) is None
        assert add("history", True, "downloads", LISTED, None, NEW) is None
    elif case == "history_reload":
        assert add("history", False, "history", LISTED, None, NEW) == "reload"
        assert add("history", False, "history", LISTED, None, LISTED[0]) == "reload"
        assert add("history", False, "selector", LISTED, [FOLDER], NEW) is None
    elif case == "downloads_showing":
        assert add("downloads", False, "downloads", LISTED, None, NEW) == "add"
        assert add("downloads", False, "downloads", LISTED, None, LISTED[1]) is None
        assert add("downloads", False, "history", LISTED, None, NEW) is None
        assert add("downloads", False, None, [], None, NEW) is None
    else:
        assert add("downloads", False, None, LISTED, [FOLDER], NEW) == "add"
        assert add("downloads", False, "selector", LISTED, ["C:\\other", FOLDER], NEW) == "add"
        assert add("downloads", False, None, LISTED, ["C:\\other"], NEW) is None
        assert add("downloads", False, None, LISTED, ["C:\\walls\\nat"], NEW) is None
        assert add("downloads", False, None, LISTED, [FOLDER], LISTED[0]) is None
        assert add("downloads", False, None, LISTED, [], NEW) is None
