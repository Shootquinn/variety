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

"""The UIPort seam: what the engine asks of the UI (15 members, `thumbs_toggle` included).

The engine calls these; the shell (Qt, the
headless host) implements them. Every call happens on the Scheduler's owner
thread: a worker thread submits through `scheduler.call_soon(ui.<member>, ...)`.
An addition or a signature change updates `tests/core/method_allocation.csv` with it (AL-05
holds the CSV and this protocol equal).

Sources (VarietyWindow.py at 07dab4c): see `tests/core/method_allocation.csv`,
rows with destination `UIPort.<member>`.
"""

import dataclasses
from typing import Optional, Protocol, Sequence


@dataclasses.dataclass(frozen=True)
class TrayState:
    """What the tray shows (written with the engine half of
    `update_indicator` :724-919 and `update_indicator_icon` :2570-2586). `icon` None
    hides the tray. UI-side state stays in the UI: thumbs `is_showing` flags, the
    rating submenu (built from `file` when `deleteable`), the 2 s re-enable timer."""

    file: Optional[str] = None
    auto_changed: bool = False
    deleteable: bool = False
    favs_op: Optional[str] = None
    has_source: bool = False
    origin_label: Optional[str] = None
    origin_enabled: bool = False
    author_label: Optional[str] = None
    can_prev: bool = False
    can_fast_forward: bool = False
    has_downloaders: bool = False
    has_downloads: bool = False
    has_image_url: bool = False
    change_enabled: bool = False
    quotes_visible: bool = False
    quote_has_author: bool = False
    quote_source_name: Optional[str] = None
    quote_can_prev: bool = False
    quotes_change_enabled: bool = False
    quote_in_favorites: bool = False
    quote_favorites_exist: bool = False
    no_effects_visible: bool = False
    no_effects_active: bool = False
    icon: Optional[str] = None


class UIPort(Protocol):
    def notify(self, title: str, message: str = "", icon: Optional[str] = None,
               important: bool = False) -> None:
        """Show a desktop notification (upstream `show_notification`, :1681)."""
        ...

    def refresh_tray(self, state: TrayState) -> None:
        """Push the engine state the tray shows: icon, current file, menu sensitivity
        (upstream `update_indicator` :724, `update_indicator_icon`)."""
        ...

    def alert(self, title: str, message: str, *, warning: bool = False) -> None:
        """Show a message with an OK button (upstream Gtk.MessageDialog): WARNING at :2068
        (`warning=True`), INFO at :2446. Returns no value and may return before the user
        dismisses the message (the Qt shell's does); a caller sequences no work on the
        answer."""
        ...

    def thumbs_mark_active(self, file: str, position: Optional[int] = None) -> None:
        """Mark `file` active in an open thumbs view (upstream :1245, :2644, :2937)."""
        ...

    def thumbs_add(self, kind: str, file: str, *, at_front: bool = False) -> None:
        """A file joined history (`kind="history"`) or downloads (`"downloads"`);
        the UI decides whether its view shows it (upstream :1823-1840). For
        `"history"`, `at_front=False` reloads the view from `EngineFacade.used`
        and pins (upstream `refresh_thumbs_history` :1818-1829); ignored for
        `"downloads"`."""
        ...

    def thumbs_remove(self, file: str) -> None:
        """A file left history/downloads (upstream `move_to_trash`, :2099)."""
        ...

    def thumbs_toggle(self, kind: str) -> None:
        """Show or hide the thumbs view `kind`: `"history"`, `"downloads"` or `"selector"`
        (upstream `process_command` `--history`, `--downloads`, `--selector` →
        `show_hide_history`, `show_hide_downloads`, `show_hide_wallpaper_selector`)."""
        ...

    def thumbs_repaint(self) -> None:
        """Files under a shown folder changed (upstream `delete_files_of_source`, :628-638)."""
        ...

    def options_changed(self) -> None:
        """Options changed from the engine side; an open Preferences window reloads its
        checkboxes (upstream :2469, :2943, :3023)."""
        ...

    def server_status_changed(self) -> None:
        """Server options changed (upstream `server_options_thread`, :1080); the UI
        builds its status line from `EngineFacade.server_options`."""
        ...

    def add_sources(self, source_type: str, locations: Sequence[str]) -> int:
        """Add sources and apply them; returns the count newly added
        (upstream `process_variety_url` :2674-2690, `delayed_apply` :2685)."""
        ...

    def show_welcome(self) -> None:
        """First-run welcome dialog; blocks until closed (upstream :125)."""
        ...

    def ask_privacy(self) -> bool:
        """First-run privacy dialog; True when internet features are allowed (upstream :126, :2443)."""
        ...

    def show_preferences(self) -> None:
        """Open Preferences (upstream `first_run` :2276)."""
        ...

    def quit(self) -> None:
        """Leave the UI main loop (upstream `Gtk.main_quit`, :2265)."""
        ...
