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

"""`build_menu`: the context menu of a thumbnail (upstream
`variety/ThumbsManager.py` `create_menu` `:76-229`, `create_rating_menu` `:231-275`;
manifest `tests/qt/thumbs_menu_spec.json`).

`build_menu(window, shell, file)` → an unshown `QMenu` owned by `window`, built for `file` at
the call. Each entry's `objectName()` is its id in the manifest. Order: `Position`, `Size`,
`Maximum Shown Images` (submenus of check entries; the checked one is the `ui.conf` value
of this moment, and a pick goes to `shell.thumbs_set_option`, which writes `ui.conf` and
repaints, upstream `:284-303`); the file's base name (`facade.open_file(file)`); `Show
Containing Folder` (`facade.open_folder(file)`); with `sourceURL` and `sourceName` in the
file's metadata the origin entry (`shell.open_url(url)`; label rule `origin_label`); `Set
EXIF Rating` (the entries of `variety.qt.tray.fill_rating_menu`, disabled for a file that
cannot be written); `Copy to Favorites`, `Move to Favorites` (shown and labeled by
`variety.qt.tray.favorites_labels` for `facade.determine_favorites_operation(file)`; the
move also removes the row); `Delete to Trash` (`facade.move_to_trash(file)`, the existing
command; no `Platform.trash` call here); `Where is it from?` (enabled when
`facade.get_source(file)` is not None; `shell.show_preferences(file=file)`); `Close`
(`shell.thumbs_hide(force=True)`).

A text that comes from a file or a source name shows as written (`&` doubled).
"""

import functools
import logging
import os

from PySide6.QtWidgets import QMenu

from variety.core import thumbs as core_thumbs
from variety.qt.tray import favorites_labels, fill_rating_menu, plain
from variety.Util import Util, _

logger = logging.getLogger("variety")

ORIGIN_MAX = 50  # upstream `:156-157`


def position_names():
    """Upstream `POSITION_NAMES`, `ThumbsManager.py:40-45`."""
    return {"bottom": _("Bottom"), "top": _("Top"), "left": _("Left"), "right": _("Right")}


def origin_label(source_name):
    """Upstream `:151-157`."""
    label = (_("Fetched: Show Origin") if "Fetched" in source_name
             else _("View at %s") % source_name)
    return label[:ORIGIN_MAX] + "..." if len(label) > ORIGIN_MAX else label


def _run(name, slot, _checked=False):
    try:
        slot()
    except Exception:
        logger.exception("thumbs menu: %s failed", name)


def _add(menu, name, label, slot, checked=None):
    action = menu.addAction(label)
    action.setObjectName(name)
    if checked is not None:
        action.setCheckable(True)
        action.setChecked(checked)
    action.triggered.connect(functools.partial(_run, name, slot))
    return action


def _submenu(menu, name, label):
    sub = menu.addMenu(label)
    sub.menuAction().setObjectName(name)
    return sub


def build_menu(window, shell, file):
    facade = shell.facade
    options = core_thumbs.load_options(facade.config_folder)
    menu = QMenu(window)
    pick = shell.thumbs_set_option

    sub = _submenu(menu, "position", _("Position"))
    for position, label in position_names().items():
        _add(sub, "position_%s" % position, label,
             functools.partial(pick, "position", position), options.position == position)
    sub = _submenu(menu, "size", _("Size"))
    for size in core_thumbs.SIZES:
        _add(sub, "size_%s" % size, str(size), functools.partial(pick, "breadth", size),
             options.breadth == size)
    sub = _submenu(menu, "limit", _("Maximum Shown Images"))
    for limit in core_thumbs.LIMITS:
        _add(sub, "limit_%s" % limit, str(limit), functools.partial(pick, "limit", limit),
             options.limit == limit)
    menu.addSeparator()

    _add(menu, "open_file", plain(os.path.basename(file)), lambda: facade.open_file(file))
    _add(menu, "open_folder", _("Show Containing Folder"), lambda: facade.open_folder(file))
    info = Util.read_metadata(file)
    if info and "sourceURL" in info and "sourceName" in info:
        url = info["sourceURL"]
        _add(menu, "show_origin", plain(origin_label(info["sourceName"])),
             lambda: shell.open_url(url))
    menu.addSeparator()

    rating = _submenu(menu, "rating", _("Set EXIF Rating"))
    fill_rating_menu(rating, file, facade)
    writable = os.access(file, os.W_OK)
    rating.setEnabled(writable)
    rating.menuAction().setEnabled(writable)
    menu.addSeparator()

    def move():
        facade.move_to_favorites(file)
        shell.thumbs_remove(file)

    operation = facade.determine_favorites_operation(file)
    copy_entry = _add(menu, "copy_to_favorites", _("Copy to _Favorites").replace("_", "&"),
                      lambda: facade.copy_to_favorites(file))
    move_entry = _add(menu, "move_to_favorites", _("Move to _Favorites").replace("_", "&"),
                      move)
    favorites_labels(copy_entry, move_entry, operation)
    copy_entry.setEnabled(operation in ("copy", "both"))
    move_entry.setEnabled(operation in ("move", "both"))
    _add(menu, "trash", _("Delete to _Trash").replace("_", "&"),
         lambda: facade.move_to_trash(file))
    focus = _add(menu, "focus", _("Where is it from?"),
                 lambda: shell.show_preferences(file=file))
    focus.setEnabled(facade.get_source(file) is not None)
    menu.addSeparator()
    _add(menu, "close", _("Close"), lambda: shell.thumbs_hide(force=True))
    return menu
