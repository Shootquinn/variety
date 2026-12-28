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

"""Thumbnail strip tables with no toolkit import.

Upstream sources: `variety/ThumbsWindow.py:53-60`, `:277-302` (strip geometry), `:381-404`
(hover scroll step); `variety/ThumbsManager.py:33-59` (positions, sizes, limits),
`:326-329` (menu origin), `:348-349` (limit), `:400-440` (`ui.conf`);
`variety/VarietyWindow.py:212-228` (the add rule of the GTK port object).

A position is a name of `POSITIONS`. A breadth is the `thumbs_size` value; a vertical strip
is `int(breadth * area width / area height)` wide.
"""

import logging
import os
import random
from dataclasses import dataclass
from typing import Union

from configobj import ConfigObj

from variety.Options import Options
from variety.Util import Util

logger = logging.getLogger("variety")

POSITIONS = ("bottom", "top", "left", "right")
HORIZONTAL = ("bottom", "top")
SIZES = tuple(x * 30 for x in range(2, 11))
UNLIMITED = "Unlimited"
LIMITS = (10, 50, 100, 200, 500, 1000, 2000, UNLIMITED)

HOVER_SPEED = 30  # px a step at the strip's end (upstream `:393`, `:399`)
HOVER_RAMP = 0.1  # the speed grows by at most this much a step (`:396`, `:402`)
HOVER_DAMP = 800  # px from a bound inside which the speed falls linearly (`:394`, `:400`)
MENU_TOP = 40  # the menu opens above the pointer when its top stays this far down (`:329`)


def is_horizontal(position):
    """True for a strip along the bottom or top edge. An unknown name raises `ValueError`."""
    if position not in POSITIONS:
        raise ValueError("Unsupported thumbs position: %s" % (position,))
    return position in HORIZONTAL


def strip_breadth(area, position, breadth):
    """The strip's size across its edge for the work area `area` = `(x, y, width, height)`."""
    if is_horizontal(position):
        return int(breadth)
    return int(breadth * float(area[2]) / area[3])


def strip_rect(area, position, breadth, total, bar=0):
    """`(x, y, width, height)` of the strip: centered on its edge while `total` (the sum of
    the thumbnail sizes along the strip) is below the area's length, the full length
    otherwise. `bar` is the extent of the scroll bar along the strip: past the area's
    length the strip is that much wider across, at most the area's extent on that axis,
    and stays flush with its edge, so the rows keep the full breadth (upstream's
    scrolled window sizes its content to the breadth, `variety/ThumbsWindow.py:62-71`)."""
    x, y, width, height = area
    across = strip_breadth(area, position, breadth)
    if is_horizontal(position):
        if total > width:
            across = min(across + int(bar), height)
        left = x + max(0, (width - total) // 2)
        top = y + height - across if position == "bottom" else y
        return left, top, min(total, width), across
    if total > height:
        across = min(across + int(bar), width)
    top = y + max(0, (height - total) // 2)
    left = x + width - across if position == "right" else x
    return left, top, across, min(total, height)


def hover_step(value, lower, upper, page, total, current, previous):
    """One hover scroll step. `value`, `lower`, `upper`, `page`: the scroll bar's value,
    bounds and page; `total`: the view's length along the strip; `current`: the pointer's
    coordinate along it; `previous`: the speed of the step before. Returns `(value, speed)`,
    or `(value, previous)` when the pointer is in the middle three fifths or the bar is at
    the bound it would move to."""
    left_limit = total / 5
    right_limit = 4 * total / 5
    if current <= left_limit and value > lower:
        speed = HOVER_SPEED * (left_limit - current) ** 3 / left_limit ** 3
        if value < lower + HOVER_DAMP:
            speed = speed * (value - lower) / HOVER_DAMP
        speed = min(speed, previous + HOVER_RAMP)
        return max(lower, value - speed), speed
    if current >= right_limit and value < upper:
        speed = HOVER_SPEED * (current - right_limit) ** 3 / (total - right_limit) ** 3
        if value > upper - page - HOVER_DAMP:
            speed = speed * (upper - page - value) / HOVER_DAMP
        speed = min(speed, previous + HOVER_RAMP)
        return min(upper, value + speed), speed
    return value, previous


def menu_origin(x, y, height):
    """Where the context menu of height `height` opens for a pointer at `(x, y)`."""
    return x, (y - height if y - height >= MENU_TOP else y)


def limited(files, limit):
    """The first `limit` files, or all of them for `UNLIMITED`; a new list."""
    return list(files) if limit == UNLIMITED else list(files[:limit])


@dataclass
class ThumbsOptions:
    """The three `ui.conf` values."""

    position: str = "bottom"
    breadth: int = 120
    limit: Union[int, str] = 200


def _conf_path(config_folder):
    return os.path.join(config_folder, "ui.conf")


def _read_position(config):
    name = config["thumbs_position"].lower()
    if name not in POSITIONS:
        raise ValueError(name)
    return name


def _read_limit(config):
    value = config["thumbs_limit"]
    return UNLIMITED if value == UNLIMITED else int(value)


_READERS = (
    ("thumbs_position", "position", _read_position),
    ("thumbs_size", "breadth", lambda config: int(config["thumbs_size"])),
    ("thumbs_limit", "limit", _read_limit),
)


def load_options(config_folder):
    """Read `ui.conf` of `config_folder`. A missing or bad key takes its default and logs one
    WARNING that names the key. The file is written back (upstream `:400-427`)."""
    options = ThumbsOptions()
    try:
        config = ConfigObj(_conf_path(config_folder))
    except Exception:
        logger.exception("Could not read ui.conf")
        config = {}
    for key, field, read in _READERS:
        try:
            setattr(options, field, read(config))
        except Exception:
            logger.warning("Missing or bad %s option in ui.conf", key)
    save_options(config_folder, options)
    return options


def save_options(config_folder, options):
    """Write the three keys to `ui.conf`; every other key of the file stays."""
    try:
        config = ConfigObj(_conf_path(config_folder))
        config["thumbs_position"] = options.position
        config["thumbs_size"] = options.breadth
        config["thumbs_limit"] = str(options.limit)
        config.write()
    except Exception:
        logger.exception("Could not save ui.conf")


def list_downloads(folder):
    """The images under `folder`, newest first (upstream `VarietyWindow.py:799-807`). File
    access only: a `ListJob` runs it on a pool thread."""
    files = list(Util.list_files(files=[], folders=[folder], filter_func=Util.is_image,
                                 randomize=False))
    return sorted(files, key=lambda f: os.stat(f).st_mtime, reverse=True)


def source_order(kinds):
    """The order of the folder images for source rows of the types `kinds`: `"name"` for one
    album-by-filename row, `"date"` for one album-by-date row, else `"shuffle"` (upstream
    `PreferencesVarietyDialog.py:865-870`)."""
    kinds = list(kinds)
    if kinds == [Options.SourceType.ALBUM_FILENAME]:
        return "name"
    if kinds == [Options.SourceType.ALBUM_DATE]:
        return "date"
    return "shuffle"


def list_sources(images, folders, order, first=None):
    """`images`, then the images under `folders` in `order` (upstream `:862-871`); `first`,
    when given, is moved or added to the front (`:871-878`). File access only: a `ListJob`
    runs it on a pool thread."""
    found = list(Util.list_files(folders=folders, filter_func=Util.is_image, max_files=10000))
    if order == "name":
        found.sort()
    elif order == "date":
        found.sort(key=os.path.getmtime)
    else:
        random.shuffle(found)
    files = list(images) + found
    if first is not None:
        if first in files:
            files.remove(first)
        files.insert(0, first)
    return files


def add_action(kind, at_front, showing_kind, files, folders, file):
    """What `thumbs_add(kind, file, at_front)` does to the window that shows `showing_kind`
    (None: no pinned kind) with the rows `files` and the preview folders `folders`:
    `"front"` (add the file as the first row), `"reload"` (show the history again),
    `"add"` (add the file), or None."""
    if kind == "history":
        if showing_kind != "history":
            return None
        return "front" if at_front else "reload"
    if file in files:
        return None
    if showing_kind == "downloads":
        return "add"
    if folders is not None and any(Util.file_in(file, folder) for folder in folders):
        return "add"
    return None
