"""The UIPort seam: what the engine asks of the UI (TP-2.1; frozen at S4, 14 members).

The engine calls these; the shell (Qt from Phase 3, the frozen GTK shell, the
headless host) implements them. Every call happens on the Scheduler's owner
thread: a worker thread submits through `scheduler.call_soon(ui.<member>, ...)`.
An addition, or a signature change after the S6 freeze (TP-2.1 "Signatures
frozen at S6"), needs an SWE ruling logged in Process Learning (AL-05 holds
the CSV and this protocol equal).

Sources (VarietyWindow.py at 07dab4c): see `tests/core/method_allocation.csv`,
rows with destination `UIPort.<member>`.
"""

from typing import Any, Optional, Protocol, Sequence

# TrayState: frozen dataclass written at 3.1a with the engine half of
# `update_indicator` (24 fields, TP-2.1). Until then `refresh_tray` takes Any.


class UIPort(Protocol):
    def notify(self, title: str, message: str = "", icon: Optional[str] = None,
               important: bool = False) -> None:
        """Show a desktop notification (upstream `show_notification`, :1681)."""
        ...

    def refresh_tray(self, state: Any) -> None:
        """Push the engine state the tray shows: icon, current file, menu sensitivity
        (upstream `update_indicator` :724, `update_indicator_icon`). `state` is a
        `TrayState` from 3.1a (TP-2.1, S6)."""
        ...

    def alert(self, title: str, message: str, *, warning: bool = False) -> None:
        """Modal message + OK (upstream Gtk.MessageDialog): WARNING at :2068
        (`warning=True`), INFO at :2446."""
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
