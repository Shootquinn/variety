"""Add Wallhaven (TP-7.1d DL-01, DL-05; upstream `variety/AddWallhavenDialog.py:26-44`,
`variety/data/ui/AddWallhavenDialog.ui`).

`AddWallhavenDialog(options, scheduler, on_add, parent=None)`: Add Configurable with the API
key rows `wallhaven_separator`, `title1`, `wallhaven_nsfw_notice`, `apikey_instruction` (the
buddy of `apikey`) and `apikey`, which holds `options.wallhaven_api_key` at build. The key is
read from `apikey` on the GUI thread in the `btn_ok` slot and handed to the worker (DECLARED,
review S10s; upstream reads the entry on the worker, `:35`). A valid query writes the key to
`options.wallhaven_api_key` and calls `options.write()` once, on the worker as upstream
(`:36-41`); an error leaves both untouched. The empty label after the entry
(`AddWallhavenDialog.ui:227`) is not built (waiver row `wallhaven_apikey_spacer_label`).
"""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QWidget

from variety.qt.dialogs._parts import heading, rich
from variety.qt.dialogs.add_configurable import AddConfigurableDialog
from variety.Util import _

TITLE = '<b><span size="x-large">Wallhaven API key</span></b>'
NOTICE = (
    "To fetch <b>NSFW</b> images, you can provide your own "
    "<a href='https://wallhaven.cc/settings/account'>Wallhaven API key</a>. You need a free "
    "Wallhaven account, log in, go to "
    "<a href='https://wallhaven.cc/settings/account'>Account Settings</a>, find it under "
    "<b>API Key</b>. Without an API key, even if your search shows NSFW images in the browser, "
    "Variety will not be able to fetch them. Even with an API key, in order to fetch <b>NSFW</b> "
    "images, you need to provide a full search URL, not just keywords. \n\n"
    "<b>Note: This is a global setting which affects all Wallhaven sources</b>")


class AddWallhavenDialog(AddConfigurableDialog):
    def __init__(self, options, scheduler, on_add, parent=None):
        super().__init__(scheduler, on_add, parent, "add_wallhaven_dialog")
        self.options = options
        self._api_key = ""
        line = self.add(QFrame(self.body), "wallhaven_separator", self.extra)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        self.label(heading(_(TITLE)), "title1", layout=self.extra)
        notice = self.label(rich(_(NOTICE)), "wallhaven_nsfw_notice", wrap=True,
                            layout=self.extra)
        row = QHBoxLayout()
        self.extra.addLayout(row)
        label = self.add(QLabel(_("API Key:"), self.body), "apikey_instruction", row)
        self.apikey = self.add(QLineEdit(self.body), "apikey", row, stretch=1)
        label.setBuddy(self.apikey)
        self.apikey.setText((options.wallhaven_api_key or "").strip())
        for first, second in ((self.query, notice), (notice, self.apikey),
                              (self.apikey, self.btn_ok)):
            QWidget.setTabOrder(first, second)

    def on_btn_ok_clicked(self, _checked=False):
        self._api_key = self.apikey.text().strip()
        super().on_btn_ok_clicked()

    def validate(self, query):
        api_key = self._api_key
        query, msg = self.source.validate(query, api_key=api_key)
        if not msg:
            # valid query - persist the API key for future use
            self.options.wallhaven_api_key = api_key
            self.options.write()
        return query, msg
