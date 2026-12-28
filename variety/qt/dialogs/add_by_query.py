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

"""The base of the add-by-query dialogs (DL-04; upstream
`variety/AbstractAddByQueryDialog.py:24-93`).

`AbstractAddByQueryDialog(scheduler, parent=None)` builds the ten widgets both add `.ui`
files share: `title`, `instruction`, `short_instruction` (the buddy of `query`), `query`,
`message`, `spinner` (the GtkSpinner as a busy `QProgressBar`), `error`,
`buttonbox`, `btn_ok`, `btn_cancel`. A subclass adds rows to `self.extra`, between the query
and the message, and supplies `validate(query) -> (final_query, error or None)` and
`commit(final_query)`. `btn_ok` is the default button (`has_default`,
`AddConfigurableDialog.ui:50`, `AddWallhavenDialog.ui:53`): Return in `query` starts the
run (`activates_default`, `:136`, `:133`). Difference from upstream: Return
in any other line edit of a subclass does the same in Qt.

`btn_ok` with an empty query closes the dialog (`:56-58`). Else `set_busy(True)` disables
`buttonbox` and `query` and shows `message` and `spinner` (`:65-72`), and `validate` runs on a
`threading.Thread`. Its result comes back to the GUI thread through `scheduler.call_soon`: an
error text is shown in `error`, the controls are enabled again and `query` takes the focus
(`:80-86`); with no error `commit` runs once on the GUI thread and the dialog is accepted
(`:87-91`). A `validate` that raises is logged and its message shown as the error (upstream
left the dialog disabled). A result that arrives after the dialog has ended is dropped. The
post sits in a `try` that returns on `SchedulerStopped`: a request that ends after the
scheduler stopped has no GUI thread to report to.
`set_edited_row(row)` keeps the row and writes `row[2]` to `query` (`:52-54`).

The dialog is opened from a Qt slot of its parent window (`show()` or `open()`), never by
`exec` inside a scheduler callback: the drain would hold the worker's post until the dialog
closed. It is closed when `isVisible()` is False; its opener calls `deleteLater()`.
"""

import functools
import logging
import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QProgressBar
from PySide6.QtWidgets import QVBoxLayout

from variety.core.scheduler import SchedulerStopped
from variety.qt.dialogs._parts import BaseDialog, LinkLabel, bold, has_link, rich
from variety.Util import _

logger = logging.getLogger("variety")


class AbstractAddByQueryDialog(BaseDialog):
    def __init__(self, scheduler, parent=None, name="", window_title=""):
        super().__init__(name, window_title, parent)
        self.scheduler = scheduler
        self.edited_row = None
        self._ended = False
        self.title = bold(self.label("", "title"))
        self.instruction = self.add(LinkLabel("", self.body), "instruction")
        self.instruction.linkActivated.connect(self.link_activated)
        self.instruction.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row = QHBoxLayout()
        self.rows.addLayout(row)
        self.short_instruction = self.add(QLabel(self.body), "short_instruction", row)
        self.query = self.add(QLineEdit(self.body), "query", row, stretch=1)
        self.short_instruction.setBuddy(self.query)
        self.extra = QVBoxLayout()
        self.rows.addLayout(self.extra)
        busy = QHBoxLayout()
        self.rows.addLayout(busy)
        busy.addStretch(1)
        self.message = self.add(QLabel(_("Just a moment to check for images"), self.body),
                                "message", busy)
        self.spinner = self.add(QProgressBar(self.body), "spinner", busy)
        self.spinner.setRange(0, 0)
        self.spinner.setTextVisible(False)
        self.error = self.label("  ", "error")
        self.error.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.rows.addStretch(1)
        self.buttonbox = self.button_box("buttonbox")
        self.btn_ok = self.buttonbox.addButton(QDialogButtonBox.StandardButton.Ok)
        self.btn_ok.setObjectName("btn_ok")
        self.btn_cancel = self.buttonbox.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.btn_cancel.setObjectName("btn_cancel")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.on_btn_ok_clicked)
        self.btn_cancel.clicked.connect(self.on_btn_cancel_clicked)
        self.finished.connect(self._finished)
        self.set_busy(False)
        self.query.setFocus()

    def validate(self, query):
        raise NotImplementedError()

    def commit(self, final_query):
        raise NotImplementedError()

    def set_instructions(self, name, instruction, short_instruction):
        """The three texts a source supplies (`AddConfigurableDialog.py:36-41`)."""
        self.title.setText(name)
        self.instruction.setText(rich(instruction))
        self.instruction.setFocusPolicy(
            Qt.FocusPolicy.TabFocus if has_link(instruction) else Qt.FocusPolicy.NoFocus)
        self.short_instruction.setText(rich(short_instruction))
        self.query.setAccessibleName(self.short_instruction.text().strip().rstrip(":"))

    def set_edited_row(self, edited_row):
        self.edited_row = edited_row
        self.query.setText(edited_row[2])

    def set_busy(self, busy):
        self.message.setVisible(busy)
        self.spinner.setVisible(busy)
        self.buttonbox.setEnabled(not busy)
        self.query.setEnabled(not busy)

    def on_btn_cancel_clicked(self, _checked=False):
        self.reject()

    def on_btn_ok_clicked(self, _checked=False):
        query = self.query.text().strip()
        if not query:
            self.reject()
            return
        self.set_busy(True)
        self.error.setText("")
        threading.Thread(target=self._validate, args=(query,), name="variety-add-validate",
                         daemon=True).start()

    def _validate(self, query):
        """On the worker thread; touches no widget."""
        try:
            final_query, invalid_msg = self.validate(query)
        except Exception as e:
            logger.exception("add dialog: validate raised")
            final_query, invalid_msg = query, "%s: %s" % (type(e).__name__, e)
        try:
            self.scheduler.call_soon(functools.partial(self._validated, final_query, invalid_msg))
        except SchedulerStopped:
            return  # the scheduler stopped during the request: no GUI thread takes the result

    def _validated(self, final_query, invalid_msg):
        if self._ended:
            return
        if invalid_msg:
            self.set_busy(False)
            self.error.setText(invalid_msg)
            self.query.setFocus()
            return
        self.commit(final_query)
        self.accept()

    def _finished(self, _code=None):
        self._ended = True
