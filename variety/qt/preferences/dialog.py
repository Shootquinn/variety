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

"""The Preferences dialog (upstream `variety/PreferencesVarietyDialog.py` and
`variety/data/ui/PreferencesVarietyDialog.ui`).

`PreferencesDialog(shell, parent=None)` is a `BaseDialog("preferences_variety_dialog", title,
scroll=False)`; the title is "Variety Preferences", with " (Profile: <name>)" on a profile
that is not the default one (upstream `:87-90`). `Shell.preferences()` constructs it, and no
other code does (QB-02).
- `caps`: `shell.caps`, the value `Shell.__init__` read once.
- `notebook`: a `QTabWidget` with the pages of `PAGES` in upstream order; the Slideshow page
  is built only with `caps.slideshow` (upstream `:84-85`). Each page is a `page.Page` (a
  `ScrollBody`) named by its page id: the notebook and the tab bar stay in view and a page
  scrolls by itself. The tab bar's two scroll buttons fill their background with the
  window role. Close and `reject` empty the favorites error label. The tab bar is the
  notebook's one Tab stop; a page is a Tab stop only while it scrolls. A page module fills
  its page: `wallpaper.build(dialog, page)`, `general.build(dialog, page)`,
  `clock.build(dialog, page)`, `quotes.build(dialog, page)`,
  `slideshow.build(dialog, page)` on a dialog that has the page,
  `downloading.build(dialog, page)`, `filtering.build(dialog, page)`,
  `customize.build(dialog, page)`, and `static.build_tips`, `static.build_changelog` and
  `static.build_donate`: each of the 11 pages is built.
- `options_changed()`: the boxes of `ENGINE_SIDE` (`change_enabled`, `quotes_enabled`,
  `quotes_change_enabled`) show the values of `facade.options`; no apply is posted (OC-01).
- `parts`: {id: part} of the parts the page modules made (`filters_grid`, `sources`,
  `favorites_folder_chooser`, `clock_font`, `clock_date_font`, `quotes_text_color`,
  `quotes_font`, `quotes_bg_color`, `quotes_sources_grid`). `find(id)` gives the part of
  an id, else the widget named by it, else the menu entry named by it, else `KeyError`.
- `add_sources(type, locations) -> int` and `focus_source(source, image=None)`:
  the `sources` part's `add` and, with the General page made current, its `focus`. Close,
  Escape and `save` cancel a pending thumbnail preview and call
  `shell.thumbs_hide(force=False)` (upstream `:1205`).
- `footer`: `status_message` (`.ui:4425`), then the box `dialog-action_area1` with `save`
  ("Close", `.ui:144`).
- `binder`: the `bindings.Binder` of the dialog over `bindings.TABLE`.
- `reload()` (upstream `reload`, `:124-373`): `binder.flush()` (a pending apply runs on the
  controls as the user left them), the display modes of
  `facade.get_display_modes()` into `wallpaper_display_mode`, `binder.load()`, the mode
  description, `update_status()`. The constructor ends with it.
- `update_status()` (upstream `:101-122`): the text of `facade.server_options
  ["status_message"]` for the running version, else for `*`, stripped. A text that holds
  `%SMART_PROFILE_URL%` is dropped: the port has no profile URL (upstream `:94-98`). With no
  text the label is hidden. A link of the text goes out through `link_activated`.
- `select_page(page_id)`: that page becomes the current one; an id with no page is logged.
- `save` clicked (upstream `on_save_clicked`, `:934-936`): `binder.post(FAST_MS)`, hide,
  `facade.trigger_download()`. The window's close button and Escape (`reject`): hide and
  `facade.trigger_download()`; a pending apply stays posted (upstream `close`, `:926-932`).
- `sizeHint()`: the layout's hint, at least as wide as the tab bar with every tab in view
  (the GTK notebook shows every tab; Qt counts at most 200 px of the tab bar in the hint
  and scrolls the tabs). `minimumSizeHint()` stays small: on a narrower window the tab bar
  scrolls.
- First show: the rule of `BaseDialog.setVisible`.

A file that names a display mode no mode has: the combo box has no current item and an apply
leaves the id in the file. Upstream writes None (`:979`).
"""

import logging

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QPalette
from PySide6.QtWidgets import QDialogButtonBox, QTabWidget, QToolButton, QWidget

from variety.profile import get_profile_short_name, is_default_profile
from variety.qt.dialogs._parts import BaseDialog, LinkLabel, has_link, rich
from variety.qt.preferences import (
    bindings, clock, customize, downloading, filtering, general, quotes, slideshow, static,
    wallpaper)
from variety.qt.preferences.page import Page
from variety.Util import _
from variety_lib import varietyconfig

logger = logging.getLogger("variety")

# page id -> tab label (`.ui:176-4407`), in upstream order
PAGES = (("general_tab_box", "General"), ("effects_box", "Wallpaper"), ("quotes_box", "Quotes"),
         ("clock_box", "Clock"), ("slideshow_box", "Slideshow"), ("fetch_box", "Downloading"),
         ("filtering_box", "Filtering"), ("customize_box", "Customize"),
         ("tips_and_tricks_box", "Tips"), ("changelog_box", "Changelog"),
         ("donate_box", "Donate"))
SMART_URL = "%SMART_PROFILE_URL%"
BUILDERS = {"general_tab_box": general.build, "effects_box": wallpaper.build,
            "quotes_box": quotes.build, "clock_box": clock.build,
            "slideshow_box": slideshow.build, "fetch_box": downloading.build,
            "filtering_box": filtering.build, "customize_box": customize.build,
            "tips_and_tricks_box": static.build_tips,
            "changelog_box": static.build_changelog, "donate_box": static.build_donate}
# the options the engine changes while the dialog is open (upstream `VarietyWindow.py:238-245`,
# `:306-313`)
ENGINE_SIDE = ("change_enabled", "quotes_enabled", "quotes_change_enabled")


class PreferencesDialog(BaseDialog):
    def __init__(self, shell, parent=None):
        suffix = "" if is_default_profile() else _(" (Profile: {})").format(
            get_profile_short_name())
        super().__init__("preferences_variety_dialog", _("Variety Preferences") + suffix, parent,
                         scroll=False)
        self.shell = shell
        self.caps = shell.caps
        self.notebook = self.add(QTabWidget(self.body), "notebook")
        # the two scroll buttons of the tab bar cover the tab under them
        for button in self.notebook.tabBar().findChildren(QToolButton):
            button.setAutoFillBackground(True)
            button.setBackgroundRole(QPalette.ColorRole.Window)
        self.pages = {}
        self.parts = {}
        for page_id, title in PAGES:
            if page_id == "slideshow_box" and not self.caps.slideshow:
                continue
            page = self.pages[page_id] = Page(self, page_id)
            self.notebook.addTab(page, _(title))
            if page_id in BUILDERS:
                BUILDERS[page_id](self, page)
        self.status_message = LinkLabel("", self)
        self.status_message.setObjectName("status_message")
        self.status_message.linkActivated.connect(self.link_activated)
        self.status_message.hide()
        self.footer.addWidget(self.status_message)
        box = self.button_box("dialog-action_area1")
        self.save = box.addButton(QDialogButtonBox.StandardButton.Close)
        self.save.setObjectName("save")
        self.save.clicked.connect(self.on_save_clicked)
        self.binder = bindings.Binder(shell, self.find, caps=self.caps)
        self.binder.connect()
        self.mode.currentIndexChanged.connect(self.on_wallpaper_display_mode_changed)
        self.filters.on_fill = self.quote_sources.on_fill = self._retab
        self.reload()

    # ---- pages --------------------------------------------------------------------------------

    def _retab(self):
        for chain in (general.tab_chain(self), quotes.tab_chain(self),
                      [self.rotate, self.mode] + list(self.filters.boxes.values())):
            for first, second in zip(chain, chain[1:]):
                QWidget.setTabOrder(first, second)

    def options_changed(self):
        """`Shell.options_changed` (upstream `VarietyWindow.py:1695` → `:306-313`, and
        `:238-245` for the two quotes boxes): the engine changed an option of
        `ENGINE_SIDE`; each box shows the engine's value and no apply is posted."""
        options = self.shell.facade.options
        if options is not None:
            for attr in ENGINE_SIDE:
                if hasattr(options, attr):
                    self.binder.show(attr, getattr(options, attr))

    def find(self, name):
        """The part of the id `name`, else the widget named `name`, else the menu entry
        (`QAction`) named `name` (the `find` of the binder)."""
        if name in self.parts:
            return self.parts[name]
        found = self.findChild(QWidget, name) or self.findChild(QAction, name)
        if found is None:
            raise KeyError(name)
        return found

    # ---- the sources table (upstream `add_sources`, `focus_source_and_image`) -----------------

    def add_sources(self, source_type, locations):
        return self.sources.add(source_type, list(locations))

    def focus_source(self, source, image=None):
        self.select_page("general_tab_box")
        self.sources.focus(source, image)

    def select_page(self, page_id):
        page = self.pages.get(page_id)
        if page is None:
            logger.warning("preferences: no page %r", page_id)
            return
        self.notebook.setCurrentWidget(page)

    def shutdown(self):
        """No handle of the binder or of the sources preview stays posted
        (`Shell.close`)."""
        self.sources.cancel_preview()
        self.binder.close()

    # ---- load ---------------------------------------------------------------------------------

    def reload(self):
        self.binder.flush()
        modes = self.shell.facade.get_display_modes() or []
        self.mode.blockSignals(True)
        self.mode.clear()
        for mode in modes:
            self.mode.addItem(mode.title, mode.id)
        self.mode.blockSignals(False)
        self.binder.load()
        self.on_wallpaper_display_mode_changed()
        self.update_status()

    def on_wallpaper_display_mode_changed(self, _index=-1):
        current = self.mode.currentData()
        modes = [m for m in self.shell.facade.get_display_modes() or [] if m.id == current]
        self.description.setText(modes[0].description if modes else "")

    def update_status(self):
        text = ""
        try:
            table = (self.shell.facade.server_options or {}).get("status_message", {})
            version = varietyconfig.get_version()
            if version in table:
                text = table[version].strip()
            elif "*" in table:
                text = table["*"].strip()
        except Exception:
            logger.exception("Could not parse status message")
            text = ""
        if SMART_URL in text:
            text = ""
        self.status_message.setText(rich(text))
        self.status_message.setFocusPolicy(Qt.FocusPolicy.TabFocus if has_link(text)
                                           else Qt.FocusPolicy.NoFocus)
        self.status_message.setVisible(bool(text))

    # ---- show and close -----------------------------------------------------------------------

    def sizeHint(self):
        hint = super().sizeHint()
        around = hint.width() - self.notebook.sizeHint().width()
        tabs = self.notebook.tabBar().sizeHint().width()
        return QSize(max(hint.width(), tabs + around), hint.height())

    def on_save_clicked(self, _checked=False):
        self.binder.post(bindings.FAST_MS)
        self.hide()
        self._clear_errors()
        self._hide_preview()
        self.shell.facade.trigger_download()

    def _hide_preview(self):
        # upstream `:1205`: an unpinned thumbnail window does not outlive the dialog
        self.sources.cancel_preview()
        self.shell.thumbs_hide(force=False)

    def _clear_errors(self):
        # upstream `close`, `:925-927`: the two folder errors do not outlive the window
        for name in ("favorites_folder_chooser", "fetched_folder_chooser"):
            chooser = self.parts.get(name)
            if chooser is not None:
                chooser.clear_error()

    def reject(self):
        # Escape and the window's close button (`QDialog.closeEvent` calls `reject`)
        super().reject()
        self._clear_errors()
        self._hide_preview()
        self.shell.facade.trigger_download()
