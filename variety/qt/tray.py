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

"""The tray: icon and menu of the Qt shell (TM-01..TM-06; upstream
`variety/indicator.py` `create_menu` `:59-312`, `left_click_event` `:323-331`, `set_icon`
`:369-407`; `VarietyWindow.py` at `07dab4c`: `update_favorites_menuitems` `:695-722`,
`update_indicator` `:724-919`, `update_indicator_icon` `:2570-2586`).

`Tray(facade, platform, scheduler, icon, shell)` is built on
the GUI thread by `variety.qt.shell.Shell`, which hands it the tray icon (`Tray.icon`) and
itself (`Tray.shell`); the tray holds no port. It sets `Tray.menu` as the icon's context menu;
`Shell.refresh_tray(state)` calls `Tray.refresh(state)`. `Tray.actions`
maps each `tests/qt/indicator_menu_spec.json` `id` (the upstream `Indicator` attribute) to its
`QAction`; a submenu id maps to the `QAction` of the submenu. Labels are the upstream `_()`
strings with the GTK `_` mnemonic written as Qt `&`. The slideshow entries exist when
`shell.caps.slideshow` (upstream `indicator.py:283`).

Actions call `EngineFacade` members on `facade`, `manual=True` where upstream passed a widget.
UI-side handlers: Copy to Clipboard → `clipboard.copy_quote`; History, Wallpaper Selector,
Recent Downloads → `shell.thumbs_toggle(kind)` (the check mark follows
`shell.thumbs_showing(kind)`); Preferences → `shell.show_preferences()`,
Quote Preferences → `shell.show_preferences(page="quotes_box")`, Where is it from? →
`shell.show_preferences(focus_current=True)`, Donate →
`shell.show_preferences(page="donate_box")` and `platform.open_url(DONATE_URL)` (upstream
`VarietyWindow.py:342-345`); About → `shell.show_about()`.

`refresh(state)` is the UI half of `update_indicator` and `update_indicator_icon`: one pass over
the `TrayState`. `icon` None hides the tray icon; "Light", "Dark", "1".."4" pick the bundled
`variety-indicator*.svg` (48 x 48 at a 48 px request, where the PNG of each name gives
22 x 22); a readable image path is used as the icon, loaded as given. After an
automatic change
Trash, Copy and Move stay disabled for `REENABLE_MS` (upstream 2 s, `:906-914`), then take the
values of the latest state; the delay is one `scheduler.call_later` handle, cancelled by the
next refresh (no `QTimer` here, QB-02). The EXIF rating submenu is one `QMenu` (`Tray.rating_menu`),
cleared and refilled on each refresh with `deleteable`; without it the entry has no menu.

One writer: the `Tray` owns the icon's image and visibility while
the `Shell` lives. `hold_visible(ms)` is the notification's entry (mechanism (i)): it sets the
bundled Light icon when the tray icon has none, calls `show()` and posts one
`scheduler.call_later(ms, <release>)`; a hold that is pending is cancelled first, so the
window restarts. The release calls `hide()` when the user's choice is still None. While a
hold is pending `_set_icon(None)` records the choice and does not hide (a `NIM_DELETE`
inside the window, `qwindowssystemtrayicon.cpp:160-165`, `:284-293` at Qt `v6.12.1`); a
refresh that turns the icon on cancels the pending release. Difference from upstream: with
`icon` "None" the tray icon and its menu are in the notification area for the window.
`close()` cancels the two handles the tray can hold pending, the hold release and
the 2 s re-enable, and hides the icon: after `Shell.close()` no handle that a part posted is
pending.

Left click (`activated`, reason `Trigger`) opens the menu at the cursor. Qt delivers no wheel
events to a tray icon on Windows (`qwindowssystemtrayicon.cpp:370-423` at Qt
`v6.12.1`): the scroll tip is built and hidden (`tests/qt/glade_waivers.csv`).
"""

import functools
import logging
import os

from PySide6.QtGui import QAction, QCursor, QGuiApplication, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from variety.qt import clipboard
from variety.Util import Util, _
from variety_lib import varietyconfig

logger = logging.getLogger("variety")

REENABLE_MS = 2000
DONATE_URL = (
    "https://www.paypal.com/donate/?business=DHQUELMQRQW46&no_recurring=0"
    "&item_name=Variety+Wallpaper+Changer&currency_code=EUR"
)
THUMBS = ("history", "selector", "downloads")  # tray entry id = `thumbs_toggle` kind
ICON_LIGHT = "variety-indicator.svg"
ICON_FILES = {"Light": ICON_LIGHT, "Dark": "variety-indicator-dark.svg",
              "1": "variety-indicator-num1.svg", "2": "variety-indicator-num2.svg",
              "3": "variety-indicator-num3.svg", "4": "variety-indicator-num4.svg"}


def plain(text):
    """Text shown as written: `&` is no mnemonic."""
    return text.replace("&", "&&")


_plain = plain


def favorites_labels(copy, move, favs_op):
    """Text and visibility of a Copy and a Move to Favorites entry for the operation
    `favs_op` (upstream `update_favorites_menuitems`, `VarietyWindow.py:703-722` at
    `07dab4c`). The tray menu and the thumbnail context menu use it."""
    if favs_op is None:
        copy.setVisible(False)
        move.setVisible(False)
    elif favs_op == "favorite":
        copy.setText(_("Already in Favorites"))
        copy.setVisible(True)
        move.setVisible(False)
    else:
        copy.setText(_("Copy to _Favorites").replace("_", "&"))
        move.setText(_("Move to _Favorites").replace("_", "&") if favs_op == "move"
                     else _("Move to Favorites"))
        copy.setVisible(favs_op in ("copy", "both"))
        move.setVisible(favs_op in ("move", "both"))


def fill_rating_menu(menu, file, facade):
    """The EXIF rating entries of `file` in `menu` (upstream
    `ThumbsManager.create_rating_menu`, `ThumbsManager.py:232-275`); `clear()` deletes the
    entries the menu held. The one builder: the tray's rating menu and the thumbnail
    context menu's rating submenu come from it. An entry's `objectName()` is `rating_<n>`,
    `rating_unrated` or `rating_rejected`."""
    try:
        actual = Util.get_rating(file)
    except Exception:
        actual = None
    menu.clear()
    rows = [("★" * n, "rating_%d" % n, n, actual == n) for n in range(5, 0, -1)]
    rows += [None, (_("Unrated"), "rating_unrated", None, actual is None or actual == 0),
             (_("Rejected"), "rating_rejected", -1, actual is not None and actual < 0)]
    for row in rows:
        if row is None:
            menu.addSeparator()
            continue
        label, name, rating, active = row
        item = menu.addAction(label)
        item.setObjectName(name)
        item.setCheckable(True)
        item.setChecked(active)
        item.setEnabled(not active)
        item.triggered.connect(functools.partial(set_rating, facade, file, rating))


def set_rating(facade, file, rating, checked=False):
    try:
        Util.set_rating(file, rating)
        facade.on_rating_changed(file)
    except Exception:
        logger.exception("Could not set EXIF rating")
        facade.show_notification(_("Could not set EXIF rating"))


class Tray:
    def __init__(self, facade, platform, scheduler, icon, shell):
        self.facade = facade
        self.platform = platform
        self.scheduler = scheduler
        self.icon = icon
        self.shell = shell
        self.icon_path = None
        self.actions = {}
        self._state = None
        self._reenable = None  # the pending `call_later` handle of the 2 s re-enable
        self._hold = None  # the pending release of `hold_visible`
        self._choice = None  # the `TrayState.icon` of the latest refresh
        self.menu = QMenu()
        self._build()
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)

    # ---- menu (indicator.py:59-312) -----------------------------------------------------------

    def _add(self, menu, name, label, slot=None, check=False):
        action = QAction(label, menu)
        action.setCheckable(check)
        if slot is not None:
            action.triggered.connect(functools.partial(self._run, name, slot))
        menu.addAction(action)
        self.actions[name] = action
        return action

    def _run(self, name, slot, checked=False):
        try:
            slot(checked) if self.actions[name].isCheckable() else slot()
        except Exception:
            logger.exception("tray: %s failed", name)

    def _build(self):
        e, m, add = self.facade, self.menu, self._add
        add(m, "next_main", _("_Next").replace("_", "&"),
            lambda: e.next_wallpaper(manual=True))
        add(m, "prev_main", _("_Previous").replace("_", "&"),
            lambda: e.prev_wallpaper(manual=True))
        m.addSeparator()
        add(m, "file_label", _("Current desktop wallpaper"), lambda: e.open_file())
        add(m, "show_origin", _("Show origin"), lambda: e.on_show_origin()).setEnabled(False)
        add(m, "show_author", "Show author", lambda: e.on_show_author()).setEnabled(False)
        add(m, "copy_to_favorites", _("Copy to _Favorites").replace("_", "&"),
            lambda: e.copy_to_favorites())
        add(m, "move_to_favorites", _("Move to Favorites"), lambda: e.move_to_favorites())
        add(m, "trash", _("Delete to _Trash").replace("_", "&"),
            lambda: e.move_to_trash(manual=True))
        m.addSeparator()

        im = QMenu(_("_Image").replace("_", "&"), m)
        self.image_menu = im
        self.actions["image_item"] = m.addMenu(im)
        add(im, "next", _("_Next").replace("_", "&"), lambda: e.next_image_same_quote())
        add(im, "prev", _("_Previous").replace("_", "&"),
            lambda: e.prev_wallpaper(manual=True))
        add(im, "fast_forward", _("_Next, skipping forward history").replace("_", "&"),
            lambda: e.next_wallpaper(bypass_history=True, manual=True))
        im.addSeparator()
        tip = add(im, "scroll_tip", _("Tip: Scroll wheel over icon\nfor Next and Previous"))
        tip.setEnabled(False)
        tip.setVisible(False)  # no wheel events on a Windows tray icon
        im.addSeparator()
        add(im, "pause_resume", _("Pause on current"), lambda: e.on_pause_resume())
        im.addSeparator()
        add(im, "focus", _("Where is it from?"),
            lambda: self.shell.show_preferences(focus_current=True))
        add(im, "no_effects", _("Show without effects"),
            lambda checked: e.toggle_no_effects(checked), check=True)
        add(im, "google_image", _("Google Image Search"), lambda: e.google_image_search())
        im.addSeparator()
        add(im, "rating", _("Set EXIF Rating"))
        self.rating_menu = QMenu(im)  # one menu, refilled per refresh

        qm = QMenu(_("_Quote").replace("_", "&"), m)
        self.quotes_menu = qm
        self.actions["quotes"] = m.addMenu(qm)
        add(qm, "next_quote", _("_Next").replace("_", "&"), lambda: e.next_quote())
        add(qm, "prev_quote", _("_Previous").replace("_", "&"), lambda: e.prev_quote())
        add(qm, "fast_forward_quote", _("_Next, skipping forward history").replace("_", "&"),
            lambda: e.next_quote(bypass_history=True))
        qm.addSeparator()
        add(qm, "quotes_pause_resume", _("Pause on current"),
            lambda: e.on_quotes_pause_resume())
        qm.addSeparator()
        add(qm, "quote_favorite", _("Save to Favorites"), lambda: e.quote_save_to_favorites())
        add(qm, "quote_view_favs", _("View Favorites..."), lambda: e.quote_view_favorites())
        qm.addSeparator()
        add(qm, "quote_clipboard", _("Copy to Clipboard"),
            lambda: clipboard.copy_quote(e, QGuiApplication.clipboard()))
        add(qm, "view_quote", "", lambda: e.view_quote())
        add(qm, "google_quote_text", _("Google Quote"), lambda: e.google_quote_text())
        add(qm, "google_quote_author", _("Google Author"), lambda: e.google_quote_author())
        qm.addSeparator()
        add(qm, "quotes_preferences", _("Preferences..."),
            lambda: self.shell.show_preferences(page="quotes_box"))
        add(qm, "quotes_disable", _("Turn off"), lambda: e.disable_quotes())
        m.addSeparator()

        add(m, "history", _("_History").replace("_", "&"),
            lambda checked: self._thumbs("history"), check=True)
        add(m, "selector", _("_Wallpaper Selector").replace("_", "&"),
            lambda checked: self._thumbs("selector"), check=True)
        add(m, "downloads", _("Recent _Downloads").replace("_", "&"),
            lambda checked: self._thumbs("downloads"), check=True)
        if self.shell.caps.slideshow:
            m.addSeparator()
            add(m, "slideshow", _("Start Slideshow"), lambda: e.on_start_slideshow())
        m.addSeparator()
        add(m, "preferences", _("Preferences..."), lambda: self.shell.show_preferences())
        add(m, "about", _("About"), lambda: self.shell.show_about())
        add(m, "donate", _("Donate"), self._donate)
        add(m, "quit", _("Quit"), lambda: e.on_quit())

    def _thumbs(self, name):
        self.shell.thumbs_toggle(name)
        self.actions[name].setChecked(bool(self.shell.thumbs_showing(name)))

    def _donate(self):
        self.shell.show_preferences(page="donate_box")
        self.platform.open_url(DONATE_URL)

    def _activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.menu.popup(QCursor.pos())

    # ---- state (VarietyWindow.py:695-919, :2570-2586) -----------------------------------------

    def refresh(self, state):
        self._state = state
        a, file = self.actions, state.file
        a["prev"].setEnabled(state.can_prev)
        a["prev_main"].setEnabled(state.can_prev)
        a["fast_forward"].setEnabled(state.can_fast_forward)

        a["file_label"].setVisible(bool(file))
        a["file_label"].setEnabled(bool(file))
        a["file_label"].setText(_plain(os.path.basename(file)) if file else _("Unknown"))
        a["focus"].setEnabled(state.has_source)
        a["trash"].setVisible(bool(file))
        self._favorites_labels(state.favs_op)
        if self._reenable is not None:
            self.scheduler.cancel(self._reenable)
            self._reenable = None
        self._file_operations(hold=state.auto_changed)
        if state.auto_changed:
            self._reenable = self.scheduler.call_later(REENABLE_MS, self._reenabled)

        a["show_origin"].setVisible(bool(state.origin_label))
        a["show_origin"].setEnabled(state.origin_enabled)
        if state.origin_label:
            # the engine doubles `_` in a folder label (GTK escaping, `engine.py:704`)
            a["show_origin"].setText(_plain(state.origin_label.replace("__", "_")))
        a["show_author"].setVisible(bool(state.author_label))
        a["show_author"].setEnabled(bool(state.author_label))
        if state.author_label:
            a["show_author"].setText(_plain(state.author_label))

        a["rating"].setEnabled(state.deleteable)
        if state.deleteable:
            self._fill_rating_menu(file)
        a["rating"].setMenu(self.rating_menu if state.deleteable else None)

        for name in THUMBS:
            a[name].setChecked(bool(self.shell.thumbs_showing(name)))
        a["downloads"].setVisible(state.has_downloaders)
        a["downloads"].setEnabled(state.has_downloads)
        a["google_image"].setEnabled(state.has_image_url)
        a["pause_resume"].setText(
            _("Pause on current") if state.change_enabled else _("Resume regular changes"))

        a["quotes"].setVisible(state.quotes_visible)
        if state.quotes_visible:
            a["google_quote_author"].setVisible(state.quote_has_author)
            a["view_quote"].setVisible(bool(state.quote_source_name))
            if state.quote_source_name:
                a["view_quote"].setText(_plain(_("View at %s") % state.quote_source_name))
            a["prev_quote"].setEnabled(state.quote_can_prev)
            a["quotes_pause_resume"].setText(
                _("Pause on current") if state.quotes_change_enabled
                else _("Resume regular changes"))
            a["quote_favorite"].setEnabled(not state.quote_in_favorites)
            a["quote_favorite"].setText(
                _("Already in Favorites") if state.quote_in_favorites
                else _("Save to Favorites"))
            a["quote_view_favs"].setEnabled(state.quote_favorites_exist)
            a["quote_clipboard"].setEnabled(True)

        a["no_effects"].setVisible(state.no_effects_visible)
        a["no_effects"].setChecked(state.no_effects_active)
        self._set_icon(state.icon)

    def _favorites_labels(self, favs_op):
        favorites_labels(self.actions["copy_to_favorites"], self.actions["move_to_favorites"],
                         favs_op)

    def _reenabled(self):
        self._reenable = None
        self._file_operations()

    def _file_operations(self, hold=False):
        """Trash, Copy, Move sensitivity of the latest state; all off while `hold`."""
        state, a = self._state, self.actions
        a["trash"].setEnabled(state.deleteable and not hold)
        a["copy_to_favorites"].setEnabled(state.favs_op in ("copy", "both") and not hold)
        a["move_to_favorites"].setEnabled(state.favs_op in ("move", "both") and not hold)

    def _fill_rating_menu(self, file):
        fill_rating_menu(self.rating_menu, file, self.facade)

    def _set_icon(self, icon):
        """Upstream `update_indicator_icon` and `Indicator.set_icon` (`indicator.py:369-407`).
        The one place that records the user's choice."""
        self._choice = icon
        if icon is None:
            if self._hold is None:  # a notification's window is open: its release hides
                self.icon.hide()
            return
        self._cancel_hold()
        if icon in ICON_FILES:
            path = varietyconfig.get_data_file("media", ICON_FILES[icon])
        elif icon and os.access(icon, os.R_OK) and Util.is_image(icon):
            path = icon
        else:
            path = varietyconfig.get_data_file("media", ICON_LIGHT)
        self._load(path)
        self.icon.show()

    def _load(self, path):
        if path != self.icon_path:
            self.icon.setIcon(QIcon(path))
            self.icon_path = path

    def _cancel_hold(self):
        if self._hold is not None:
            self.scheduler.cancel(self._hold)
            self._hold = None

    def hold_visible(self, ms):
        """Keep the tray icon in the notification area for `ms` from now (mechanism (i)):
        `QSystemTrayIcon.showMessage` needs a visible icon with an image."""
        self._cancel_hold()
        if self.icon.icon().isNull():
            self._load(varietyconfig.get_data_file("media", ICON_LIGHT))
        self.icon.show()
        self._hold = self.scheduler.call_later(ms, self._release)

    def _release(self):
        self._hold = None
        if self._choice is None:
            self.icon.hide()

    def close(self):
        """Called once by `Shell.close()`: no pending handle of the tray is left, the icon is
        hidden."""
        self._cancel_hold()
        if self._reenable is not None:
            self.scheduler.cancel(self._reenable)
            self._reenable = None
        self.icon.hide()
