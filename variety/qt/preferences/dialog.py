"""The Preferences dialog (TP-7.2a, `[7.2a2]`: the shell and the Wallpaper page; upstream
`variety/PreferencesVarietyDialog.py` and `variety/data/ui/PreferencesVarietyDialog.ui`).

`PreferencesDialog(shell, parent=None)` is a `BaseDialog("preferences_variety_dialog", title,
scroll=False)`; the title is "Variety Preferences", with " (Profile: <name>)" on a profile
that is not the default one (upstream `:87-90`). `Shell.show_preferences` constructs it.
- `notebook`: a `QTabWidget` with the pages of `PAGES` in upstream order; the Slideshow page
  is built only with `capabilities().slideshow` (upstream `:84-85`). Each page is a
  `ScrollBody` named by its page id: the notebook and the tab bar stay in view and a page
  scrolls by itself (standard row Fit). The tab bar is the notebook's one Tab stop; a page is
  a Tab stop only while it scrolls. A page outside `bindings.DONE_TABS` is empty.
- `footer`: `status_message` (`.ui:4425`), then the box `dialog-action_area1` with `save`
  ("Close", `.ui:144`).
- `binder`: the `bindings.Binder` of the dialog over `bindings.TABLE`.
- `reload()` (upstream `reload`, `:124-373`): the display modes of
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
- First show: the dialog takes its `sizeHint()`, bounded by the screen's available size. Qt
  caps a window that was never resized at 2/3 of the screen width (`QWidget.adjustSize`),
  where a page would scroll on a screen that holds the whole page.

Wallpaper page (`.ui:735-960`): `wallpaper_auto_rotate`; `wallpaper_display_mode` with its
label as buddy, `wallpaper_mode_description` (the description of the current mode, empty
with no current mode, upstream `:898-907`) and the note on experimental modes; `filters_grid`,
a `FilterGrid` with one `QCheckBox` `filter_<name>` per `options.filters` entry, four a row
(upstream `:303-317`), built again at every load.
"""

import logging

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialogButtonBox, QGridLayout, QHBoxLayout,
                               QLabel, QStyle, QTabWidget, QVBoxLayout, QWidget)

from variety import Texts
from variety.profile import get_profile_short_name, is_default_profile
from variety.qt.dialogs._parts import BaseDialog, LinkLabel, ScrollBody, bold, rich
from variety.qt.preferences import bindings
from variety.Util import _
from variety_lib import varietyconfig

logger = logging.getLogger("variety")

# page id -> tab label (`.ui:176-4407`), in upstream order
PAGES = (("general_tab_box", "General"), ("effects_box", "Wallpaper"), ("quotes_box", "Quotes"),
         ("clock_box", "Clock"), ("slideshow_box", "Slideshow"), ("fetch_box", "Downloading"),
         ("filtering_box", "Filtering"), ("customize_box", "Customize"),
         ("tips_and_tricks_box", "Tips"), ("changelog_box", "Changelog"),
         ("donate_box", "Donate"))
FILTER_COLUMNS = 4  # upstream `:316`
SMART_URL = "%SMART_PROFILE_URL%"
EXPERIMENTAL = ("Experimental: Some options may not work well in all desktop environments or "
                "multi-monitor configurations.")
EFFECTS = ("Randomly apply these effects to the displayed wallpapers (thanks to the wonderful "
           "ImageMagick):")


def _italic(label):
    font = label.font()
    font.setItalic(True)
    label.setFont(font)
    return label


class FilterGrid(QWidget):
    """`filters_grid`: `fill(filters)` builds the check boxes again, `boxes` maps a filter
    name to its check box, `on_change` is called at a user change, `on_fill` after a fill."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("filters_grid")
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.boxes = {}
        self.on_change = None
        self.on_fill = None

    def fill(self, filters):
        for box in self.boxes.values():
            self.grid.removeWidget(box)
            box.hide()
            box.setParent(None)
            box.deleteLater()
        self.boxes = {}
        for i, (enabled, name, *_rest) in enumerate(filters):
            box = QCheckBox(Texts.FILTERS.get(name, name), self)
            box.setObjectName("filter_" + name)
            box.setChecked(bool(enabled))
            box.toggled.connect(self._changed)
            self.grid.addWidget(box, i // FILTER_COLUMNS, i % FILTER_COLUMNS)
            self.boxes[name] = box
        if self.on_fill is not None:
            self.on_fill()

    def _changed(self, _checked=False):
        if self.on_change is not None:
            self.on_change()


class PreferencesDialog(BaseDialog):
    def __init__(self, shell, parent=None):
        suffix = "" if is_default_profile() else _(" (Profile: {})").format(
            get_profile_short_name())
        super().__init__("preferences_variety_dialog", _("Variety Preferences") + suffix, parent,
                         scroll=False)
        self.shell = shell
        self.notebook = self.add(QTabWidget(self.body), "notebook")
        self.pages = {}
        for page_id, title in PAGES:
            if page_id == "slideshow_box" and not shell.platform.capabilities().slideshow:
                continue
            page = ScrollBody(self.notebook)
            page.setObjectName(page_id)
            self.notebook.addTab(page, _(title))
            self.pages[page_id] = page
        self._wallpaper(self.pages["effects_box"].body)
        self.status_message = LinkLabel("", self)
        self.status_message.setObjectName("status_message")
        self.status_message.linkActivated.connect(self.link_activated)
        self.status_message.hide()
        self.footer.addWidget(self.status_message)
        box = self.button_box("dialog-action_area1")
        self.save = box.addButton(QDialogButtonBox.StandardButton.Close)
        self.save.setObjectName("save")
        self.save.clicked.connect(self.on_save_clicked)
        self.binder = bindings.Binder(shell, self.find)
        self.binder.connect()
        self.mode.currentIndexChanged.connect(self.on_wallpaper_display_mode_changed)
        self.filters.on_change = lambda: self.binder.changed(bindings.FILTERS_ROW)
        self.filters.on_fill = self._retab
        self.reload()

    # ---- pages --------------------------------------------------------------------------------

    def _wallpaper(self, body):
        style = self.style()
        indent = (style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth)
                  + style.pixelMetric(QStyle.PixelMetric.PM_CheckBoxLabelSpacing))
        rows = QVBoxLayout(body)

        def label(text, name, layout, wrap=False):
            widget = QLabel(text, body)
            widget.setObjectName(name)
            widget.setWordWrap(wrap)
            layout.addWidget(widget)
            return widget

        def indented():
            layout = QVBoxLayout()
            layout.setContentsMargins(indent, 0, 0, 0)
            rows.addLayout(layout)
            return layout

        bold(label(_("Alignment and scaling"), "label58", rows))
        options = indented()
        self.rotate = QCheckBox(_("Auto-rotate the image according to EXIF data"), body)
        self.rotate.setObjectName("wallpaper_auto_rotate")
        options.addWidget(self.rotate)
        mode_row = QHBoxLayout()
        options.addLayout(mode_row)
        mode_label = label(_("Display mode"), "display_mode_label", mode_row)
        self.mode = QComboBox(body)
        self.mode.setObjectName("wallpaper_display_mode")
        mode_row.addWidget(self.mode)
        mode_row.addStretch(1)
        mode_label.setBuddy(self.mode)
        self.description = _italic(label("", "wallpaper_mode_description", options, wrap=True))
        _italic(label(_(EXPERIMENTAL), "display_mode_experimental_note", options, wrap=True))
        bold(label(_("Effects"), "label14", rows))
        effects = indented()
        label(_(EFFECTS), "label2", effects, wrap=True)
        self.filters = FilterGrid(body)
        effects.addWidget(self.filters)
        rows.addStretch(1)

    def _retab(self):
        chain = [self.rotate, self.mode] + list(self.filters.boxes.values())
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def find(self, name):
        """The widget named `name` (the `find` of the binder)."""
        widget = self.findChild(QWidget, name)
        if widget is None:
            raise KeyError(name)
        return widget

    def select_page(self, page_id):
        page = self.pages.get(page_id)
        if page is None:
            logger.warning("preferences: no page %r", page_id)
            return
        self.notebook.setCurrentWidget(page)

    # ---- load ---------------------------------------------------------------------------------

    def reload(self):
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
        self.status_message.setFocusPolicy(Qt.FocusPolicy.TabFocus if "<a " in text
                                           else Qt.FocusPolicy.NoFocus)
        self.status_message.setVisible(bool(text))

    # ---- show and close -----------------------------------------------------------------------

    def sizeHint(self):
        hint = super().sizeHint()
        around = hint.width() - self.notebook.sizeHint().width()
        tabs = self.notebook.tabBar().sizeHint().width()
        return QSize(max(hint.width(), tabs + around), hint.height())

    def setVisible(self, visible):
        if visible and not self.testAttribute(Qt.WidgetAttribute.WA_Resized):
            self.resize(self.sizeHint().boundedTo(self.screen().availableGeometry().size()))
        super().setVisible(visible)

    def on_save_clicked(self, _checked=False):
        self.binder.post(bindings.FAST_MS)
        self.hide()
        self.shell.facade.trigger_download()

    def reject(self):
        # Escape and the window's close button (`QDialog.closeEvent` calls `reject`)
        super().reject()
        self.shell.facade.trigger_download()
