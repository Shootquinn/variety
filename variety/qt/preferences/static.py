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

"""The Tips, Changelog and Donate pages of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:3900-4085`, `:4096-4281`, `:4292-4407`;
upstream `variety/PreferencesVarietyDialog.py:335-348`). No page binds an option.

- `build_tips(dialog, page)`: the heading `label20`; `textview1`, a read-only
  `QPlainTextEdit` with the tips of `Texts.TIPS` joined by blank lines, `{PROFILE_PATH}`
  replaced by `get_profile_path(expanded=False)` (upstream `:335-342`); the links grid.
- `build_changelog(dialog, page)`: the heading `label24`; `textview2`, a read-only
  `QPlainTextEdit` with the text of `CHANGES`; a file that cannot be read leaves it empty
  and logs one warning (upstream `:344-348`); the links grid. `CHANGES` is read through
  this module at each build.
- `build_donate(dialog, page)`: the heading `label30`; indented under it the text
  `label31`, the link `linkbutton4`, then `donate_bitcoin_label` with
  `donate_bitcoin_address`, a read-only `QLineEdit` that holds the `.ui` text.
A text view scrolls itself and Tab leaves it (`tabChangesFocus`); the GtkScrolledWindow
around it is not built (waiver rows `tips_scrolled_window`, `changes_scrolled_window`). A
links grid holds three bold labels, each above its link (`Page.link`): the
website and the issue page in the first column, the donation link in the second; the two
columns have one width.
"""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLineEdit, QPlainTextEdit

from variety import Texts
from variety.profile import get_profile_path
from variety.qt.dialogs._parts import bold
from variety.qt.preferences.page import Cell
from variety.Util import _
from variety_lib import varietyconfig

logger = logging.getLogger("variety")

CHANGES = varietyconfig.get_data_file("ui", "changes.txt")
SITE = "https://github.com/varietywalls/variety"  # `.ui:3980`
ISSUES = SITE + "/issues"  # `.ui:4013`
PAYPAL = ("https://www.paypal.com/donate/?business=DHQUELMQRQW46&no_recurring=0"
          "&item_name=Variety+Wallpaper+Changer&currency_code=EUR")  # `.ui:4046`
PAYPAL_TEXT = "Donate via PayPal"
BITCOIN = "bc1qgxlvmwe2pj5lvku6vm53edes3q7c3ykta7xyu4"  # `.ui:4383`
THANKS = ("I am developing Variety in my spare time, which usually means the late hours "
          "after my kids go to bed. Any amount you donate will be appreciated. It will show "
          "me Variety is valued by you - the users - and will motivate me to continue "
          "working actively on it.\n\nThank you,\nPeter Levi")
# (label id, text, link id, URI, link text or None, column), in Tab order
TIPS_LINKS = (("label23", "Visit website", "linkbutton3", SITE, None, 0),
              ("label21", "Report a bug or request a feature", "linkbutton1", ISSUES, None, 0),
              ("label3", "Donate to Variety", "linkbutton5", PAYPAL, PAYPAL_TEXT, 1))
CHANGES_LINKS = (("label5", "Visit website", "linkbutton6", SITE, None, 0),
                 ("label27", "Report a bug or request a feature", "linkbutton7", ISSUES,
                  None, 0),
                 ("label35", "Donate to Variety", "linkbutton9", PAYPAL, PAYPAL_TEXT, 1))


def _view(page, name, title, text):
    view = page.add(QPlainTextEdit(page.body), name)
    view.setReadOnly(True)
    view.setTabChangesFocus(True)
    view.setAccessibleName(title)
    view.setPlainText(text)
    page.rows.setStretchFactor(view, 1)
    return view


def _links(page, rows):
    """The links grid: a row pair per entry of column 0; an entry of column 1 stands beside
    the last pair (`.ui:3966-4050`). The two columns are equal (`column-homogeneous`,
    `.ui:3953`, `:4149`) and each cell starts at its column's left edge (`halign` start)."""
    grid = QGridLayout()
    page.rows.addLayout(grid)
    left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    at = 0
    for label_id, text, link_id, uri, shown, column in rows:
        top = at if column == 0 else at - 2
        label = bold(page.label(_(text), label_id, Cell(grid, top, column, alignment=left)))
        link = page.link(uri, link_id, None if shown is None else _(shown),
                         Cell(grid, top + 1, column, alignment=left))
        label.setBuddy(link)
        if column == 0:
            at += 2
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)


def build_tips(dialog, page):
    title = _("Tips and tricks")
    page.heading(title, "label20")
    path = get_profile_path(expanded=False)
    _view(page, "textview1", title,
          "\n\n".join(tip.replace("{PROFILE_PATH}", path) for tip in Texts.TIPS))
    _links(page, TIPS_LINKS)


def build_changelog(dialog, page):
    title = _("Recent changes")
    page.heading(title, "label24")
    try:
        with open(CHANGES, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        logger.warning("Missing ui/changes.txt file: %s", CHANGES)
        text = ""
    _view(page, "textview2", title, text)
    _links(page, CHANGES_LINKS)


def build_donate(dialog, page):
    page.heading(_("Donate to Variety"), "label30")
    group = page.indented()  # the rows start right of the heading
    page.label(_(THANKS), "label31", group, wrap=True)
    page.link(PAYPAL, "linkbutton4", _(PAYPAL_TEXT), group)
    row = QHBoxLayout()
    group.addLayout(row)
    label = page.label(_("To donate in Bitcoin, please send to this wallet:"),
                       "donate_bitcoin_label", row)
    address = page.add(QLineEdit(BITCOIN, page.body), "donate_bitcoin_address", row)
    address.setReadOnly(True)
    label.setBuddy(address)
    page.end()
