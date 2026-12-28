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

"""The EngineFacade seam: what the UI and plugins read from the engine
(10 attributes + 41 methods, `process_urls` included).

The member set is the AL-08 union of names read from outside VarietyWindow at
07dab4c (62, five access paths) less 15 exclusions, plus 3 attributes read
by methods that move to Qt (`current`, `used`, `real_download_folder`).
`scripts/checks/facade_surface.py --csv tests/core/method_allocation.csv`
checks the mapping (AL-08); AL-06 holds the CSV and this protocol equal. An
addition updates the CSV with it.

Signatures follow VarietyWindow at 07dab4c (line numbers below) with the GTK
signal argument `widget` dropped; the Qt shell connects through closures.
Callbacks into the engine run on the Scheduler's owner thread.

Thread partition: the 17 `ANY_THREAD` members
(the 10 attributes, `size_ok`, `show_notification`, `get_source`,
`get_folder_of_source`, `determine_favorites_operation`,
`get_actual_copyto_folder`, `get_display_modes`) may be read or called from
any thread; the other 34 members are owner-only.

Signatures: where upstream read `widget is None` as
"automatic" (`next_wallpaper`, `prev_wallpaper`, `move_to_trash`) the method
takes keyword `manual`; a shell user action passes `manual=True`, timers and
IPC commands pass nothing. Flags are keyword-only. A signature change updates the CSV, as a member
addition does.
"""

from typing import Any, Dict, List, Optional, Protocol, Set

ANY_THREAD = frozenset({
    "banned", "config_folder", "current", "jumble", "options", "quote",
    "real_download_folder", "running", "server_options", "used",
    "size_ok", "show_notification", "get_source", "get_folder_of_source",
    "determine_favorites_operation", "get_actual_copyto_folder", "get_display_modes",
})


class EngineFacade(Protocol):
    # ---------------------------------------------------------------- attributes (read-only)
    banned: Set[str]
    config_folder: str
    current: Optional[str]
    jumble: Any
    options: Any
    quote: Optional[Dict[str, Any]]
    real_download_folder: str
    running: bool
    server_options: Dict[str, Any]
    used: List[str]

    # ---------------------------------------------------------------- wallpaper navigation
    def next_wallpaper(self, *, bypass_history: bool = False, manual: bool = False) -> None:
        """:1649; `manual` replaces `widget` (:1650 `auto_changed = widget is None`)."""
        ...

    def prev_wallpaper(self, *, manual: bool = False) -> None:
        """:1639; `manual` replaces `widget` (:1640 `auto_changed = widget is None`)."""
        ...

    def next_image_same_quote(self) -> None:
        """:1663"""
        ...

    def move_to_history_position(self, position: int) -> None:
        """:1670"""
        ...

    def set_wallpaper(self, img: str, auto_changed: bool = False) -> None:
        """:1784"""
        ...

    def refresh_texts(self) -> None:
        """:1353"""
        ...

    def toggle_no_effects(self, no_effects: bool) -> None:
        """:3059"""
        ...

    def get_display_modes(self) -> List[Any]:
        """:1426"""
        ...

    def on_pause_resume(self, *, change_enabled: Optional[bool] = None) -> None:
        """:2463"""
        ...

    def on_start_slideshow(self) -> None:
        """:3136"""
        ...

    # ---------------------------------------------------------------- files, favorites, rating
    def open_file(self, file: Optional[str] = None) -> None:
        """:1950"""
        ...

    def open_folder(self, file: Optional[str] = None) -> None:
        """:1944"""
        ...

    def move_to_trash(self, file: Optional[str] = None, *, manual: bool = False) -> None:
        """:2078; `manual` replaces `widget`, forwarded to `next_wallpaper` (:2094)."""
        ...

    def copy_to_favorites(self, file: Optional[str] = None) -> None:
        """:2145"""
        ...

    def move_to_favorites(self, file: Optional[str] = None) -> None:
        """:2160"""
        ...

    def determine_favorites_operation(self, file: Optional[str] = None) -> Optional[str]:
        """:2197"""
        ...

    def get_actual_copyto_folder(self, option: Optional[str] = None) -> str:
        """:1529"""
        ...

    def on_rating_changed(self, file: str) -> None:
        """:1853; the Qt thumbs rating menu calls it after `Util.set_rating`."""
        ...

    def size_ok(self, width: int, height: int, fuzziness: int = 0) -> bool:
        """:1932"""
        ...

    # ---------------------------------------------------------------- sources and downloads
    def get_source(self, file: Optional[str] = None) -> Optional[Any]:
        """:1968"""
        ...

    def get_folder_of_source(self, source: Any) -> Optional[str]:
        """:607"""
        ...

    def delete_files_of_source(self, source: Any) -> None:
        """:624"""
        ...

    def trigger_download(self) -> None:
        """:1141"""
        ...

    def on_show_origin(self) -> None:
        """:1956"""
        ...

    def on_show_author(self) -> None:
        """:1963"""
        ...

    def google_image_search(self) -> None:
        """:3051"""
        ...

    def process_urls(self, urls: List[str], verbose: bool = True) -> None:
        """:2588; the Qt clipboard watcher posts it with `verbose=False`
        (`tests/core/method_allocation.csv` row 14)."""
        ...

    # ---------------------------------------------------------------- quotes
    def next_quote(self, *, bypass_history: bool = False) -> None:
        """:2957"""
        ...

    def prev_quote(self) -> None:
        """:2951"""
        ...

    def view_quote(self) -> None:
        """:3033"""
        ...

    def quote_save_to_favorites(self) -> None:
        """:2992"""
        ...

    def quote_view_favorites(self) -> None:
        """:3013"""
        ...

    def on_quotes_pause_resume(self, *, change_enabled: Optional[bool] = None) -> None:
        """:3017"""
        ...

    def disable_quotes(self) -> None:
        """:2939"""
        ...

    def google_quote_text(self) -> None:
        """:3037"""
        ...

    def google_quote_author(self) -> None:
        """:3044"""
        ...

    # ---------------------------------------------------------------- state, config, lifecycle
    def show_notification(self, title: str, message: str = "", icon: Optional[str] = None,
                          important: bool = False) -> None:
        """:1681; forwards to `UIPort.notify` on the owner thread."""
        ...

    def update_indicator(self, file: Optional[str] = None, auto_changed: Optional[bool] = None) -> None:
        """:724; pushes state through `UIPort.refresh_tray`."""
        ...

    def reload_config(self, is_on_start: bool = False,
                      first_run_internet_enabled: Optional[bool] = None) -> None:
        """:384"""
        ...

    def create_autostart_entry(self) -> None:
        """:3102"""
        ...

    def on_quit(self) -> None:
        """:2229"""
        ...
