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

"""Shared parts of the dialogs: fit at any scale factor and text size, keyboard reach.

- `BaseDialog(name, title, parent=None, *, scroll=True)`: a `QDialog` whose `objectName` is the
  Glade id of the `.ui` root, with the Variety window icon,
  `scroll` (a `ScrollBody`) and below it `footer`
  (a `QVBoxLayout` with the margins of `rows`). Content widgets go into `self.body`, laid
  out by `self.rows` (a `QVBoxLayout`). `button_box(name)` builds the dialog's
  `QDialogButtonBox` as a child of the dialog and puts it in `footer`, so the button row
  is in view at any dialog size while the content above it scrolls. A dialog calls it
  after its content, which keeps the buttons last in the Tab order.
  `link_activated(str)` carries every link a label of the dialog activates; `Shell` connects
  that of a top-level dialog to `Shell.open_url`, and a dialog built with a
  `BaseDialog` parent sends its own to the parent's. No dialog opens a
  link itself (`openExternalLinks()` False). With `scroll=False` (the Preferences dialog,
  whose pages scroll one by one) no `ScrollBody` is built: `scroll` is
  None and `body` is a plain `QWidget` above `footer`. First show: a
  dialog that was never resized takes its `sizeHint()`, bounded by the screen's available
  size less `PM_TitleBarHeight` in height. Qt caps a window that was never resized at 2/3
  of the screen (`QWidget.adjustSize`), where the content would scroll on a screen that
  holds it.
- `ScrollBody`: a frameless `QScrollArea` whose `sizeHint()` is its content's, so a dialog at
  its natural size shows no scroll bar, and whose `minimumSizeHint()` stays small, so the
  dialog fits a 640 x 312 screen and any text size: the content scrolls.
  It takes the keyboard (arrows, Page Up, Page Down) only while a scroll bar has a range.
- `LinkLabel`: a `QLabel` whose links take the mouse and the keyboard and that is one Tab
  stop (Tab visits every interactive widget once). Entered by Tab it
  marks its first link, by Shift+Tab its last; the arrow keys move the mark between its
  links; Enter opens the marked link through `linkActivated`; Tab and Shift+Tab leave. A
  plain `QLabel` takes the focus first and a link only at the next Tab, and on Shift+Tab
  finds a link at position 0 again. `setText` drops the mark: Qt
  marks no link of a new text. Disabled, it holds its
  visible text as plain text, underlined when the whole text is one link, so the style
  draws it as any disabled label; enabled again it holds the rich link in the link color;
  `text()` is the text as set in both states.
- `has_link(text)`: True for a text that holds a link; the one copy of that test.
- `rich(text)`: Pango markup as Qt rich text: `<span ...>` tags out, a newline as `<br>`.
  `heading(text)`: that text bold and one step larger, relative to the widget's font (no
  point size is set: QB-05).
"""

import html
import re

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFrame, QLabel, QScrollArea, QStyle
from PySide6.QtWidgets import QVBoxLayout, QWidget

from variety_lib import varietyconfig

_SPAN = re.compile(r"</?span\b[^>]*>")
_LINK = "<a "
_ONE_LINK = re.compile(r"<a [^>]*>(?:(?!<a ).)*</a>\Z", re.DOTALL)  # a text that is one link
_BREAK = re.compile(r"<br\s*/?>")
_TAG = re.compile(r"<[^>]+>")


def has_link(text):
    return _LINK in text


def _visible(text):
    """The text a rich text shows: `<br>` as a newline, the other tags out, the entities
    read."""
    return html.unescape(_TAG.sub("", _BREAK.sub("\n", text)))


def rich(text):
    return _SPAN.sub("", text).replace("\n", "<br>")


def heading(text):
    return "<big><b>%s</b></big>" % rich(text)


def bold(label):
    """The label's font in bold; the size stays the application's."""
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


def _tab_stop(widget, top):
    return bool(widget.focusPolicy() & Qt.FocusPolicy.TabFocus and widget.isEnabled()
                and widget.isVisibleTo(top))


class LinkLabel(QLabel):
    def __init__(self, text, parent, wrap=True):
        super().__init__(text, parent)
        self._marked = -1  # the index of the link that holds the focus mark
        self._source = text  # the text as set; Qt holds the form of `_apply()`
        self._underlined = False  # this label underlined its font for the disabled form
        self.setWordWrap(wrap)
        self.setOpenExternalLinks(False)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse
                                     | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._apply()

    def _apply(self):
        """Give Qt the form of this moment. Enabled, or with no link: the text as set.
        Disabled with a link: the visible text as plain text, in an underlined font when
        the whole text is one link, so the label holds no link color. Qt
        fixes a link's color when it reads rich text and draws rich text in the palette's
        disabled `WindowText`, which is the window text color on the native Light palette
        (`#000000`). The plain form draws `#787878` on the native Light
        Customize page, where a disabled plain `QLabel` draws `#9b9b9b`."""
        plain = not self.isEnabled() and has_link(self._source)
        text = _visible(self._source) if plain else self._source
        under = plain and _ONE_LINK.match(self._source.strip()) is not None
        if under != self._underlined:
            self._underlined = under
            font = self.font()
            font.setUnderline(under)
            self.setFont(font)
        form = Qt.TextFormat.PlainText if plain else Qt.TextFormat.AutoText
        if self.textFormat() != form:
            self.setTextFormat(form)
        if super().text() != text:
            self._marked = -1
            super().setText(text)

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.Type.EnabledChange
                and getattr(self, "_source", None) is not None):
            self._apply()

    def text(self):
        return self._source

    def setText(self, text):
        self._marked = -1
        self._source = text
        self._apply()

    def _links(self):
        return self.text().count(_LINK)

    def _mark(self, forward):
        """Move the focus mark one link on; False at either end. `QLabel.focusNextPrevChild`
        is called only while a link is left in that direction, where it marks that link."""
        target = self._marked + 1 if forward else self._marked - 1
        if not 0 <= target < self._links():
            return False
        super().focusNextPrevChild(forward)
        self._marked = target
        return True

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() == Qt.FocusReason.TabFocusReason:
            self._marked = -1
            self._mark(True)
        elif event.reason() == Qt.FocusReason.BacktabFocusReason and self._links():
            super().focusNextPrevChild(False)  # with no mark Qt takes the last link
            self._marked = self._links() - 1

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if event.reason() not in (Qt.FocusReason.ActiveWindowFocusReason,
                                  Qt.FocusReason.PopupFocusReason):
            self._marked = -1

    def keyPressEvent(self, event):
        forward = event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down)
        if forward or event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self._mark(forward)
            return
        super().keyPressEvent(event)

    def focusNextPrevChild(self, forward):
        widget = self
        while True:
            widget = widget.nextInFocusChain() if forward else widget.previousInFocusChain()
            if widget is self:
                return False
            if _tab_stop(widget, self.window()):
                widget.setFocus(Qt.FocusReason.TabFocusReason if forward
                                else Qt.FocusReason.BacktabFocusReason)
                return True


class ScrollBody(QScrollArea):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.body = QWidget()
        self.setWidget(self.body)
        for bar in (self.horizontalScrollBar(), self.verticalScrollBar()):
            bar.rangeChanged.connect(self._range_changed)
        self._range_changed()

    def sizeHint(self):
        return self.body.sizeHint()

    def _range_changed(self, *_range):
        scrolls = self.horizontalScrollBar().maximum() or self.verticalScrollBar().maximum()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus if scrolls else Qt.FocusPolicy.NoFocus)


class BaseDialog(QDialog):
    link_activated = Signal(str)

    def __init__(self, name, title, parent=None, *, scroll=True):
        super().__init__(parent)
        self.setObjectName(name)
        self.setWindowTitle(title)
        self.setWindowIcon(QIcon(varietyconfig.get_data_file("media", "variety.svg")))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        if scroll:
            self.scroll = ScrollBody(self)
            outer.addWidget(self.scroll)
            self.body = self.scroll.body
        else:
            self.scroll = None
            self.body = QWidget(self)
            outer.addWidget(self.body)
        self.rows = QVBoxLayout(self.body)
        self.footer = QVBoxLayout()
        self.footer.setContentsMargins(self.rows.contentsMargins())
        outer.addLayout(self.footer)
        if isinstance(parent, BaseDialog):
            self.link_activated.connect(parent.link_activated)

    def shutdown(self):
        """`Shell.close` calls this on each window before it hides and deletes it.
        A dialog that holds a scheduler handle or a worker overrides it."""

    def setVisible(self, visible):
        if visible and not self.testAttribute(Qt.WidgetAttribute.WA_Resized):
            available = self.screen().availableGeometry().size()
            title = self.style().pixelMetric(QStyle.PixelMetric.PM_TitleBarHeight)
            self.resize(self.sizeHint().boundedTo(
                QSize(available.width(), available.height() - title)))
        super().setVisible(visible)

    def button_box(self, name):
        """The dialog's `QDialogButtonBox` named `name`: a child of the dialog, in `footer`,
        below the scroll area."""
        box = QDialogButtonBox(self)
        box.setObjectName(name)
        self.footer.addWidget(box)
        return box

    def add(self, widget, name=None, layout=None, **place):
        """`widget` named `name` (a Glade id, or None for a widget with no Glade origin) at
        the end of `layout` (default: the dialog's rows)."""
        if name:
            widget.setObjectName(name)
        (self.rows if layout is None else layout).addWidget(widget, **place)
        return widget

    def label(self, text, name=None, wrap=False, layout=None, **place):
        """A text label; one whose text holds a link is a `LinkLabel` wired to
        `link_activated`."""
        if has_link(text):
            label = LinkLabel(text, self.body, wrap)
            label.linkActivated.connect(self.link_activated)
        else:
            label = QLabel(text, self.body)
            label.setWordWrap(wrap)
        return self.add(label, name, layout, **place)

    def picture(self, file, name=None):
        """A centered image of `variety/data/media`."""
        label = QLabel(self.body)
        label.setPixmap(QPixmap(varietyconfig.get_data_file("media", file)))
        return self.add(label, name, alignment=Qt.AlignmentFlag.AlignHCenter)
