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

"""The Customize page of Preferences (
`variety/data/ui/PreferencesVarietyDialog.ui:3386-3889`; upstream
`variety/PreferencesVarietyDialog.py:152-185` load, `:990-1029` apply, `:1226-1296` the
handlers).

`build(dialog, page)` fills the `Page` `customize_box`; the controls under each heading sit
in a `page.indented()` column:
- `label66` (Indicator Icon): `label71` with `icon` (the nine entries of `ICON_TEXTS`;
  `bindings.ICON_ROW`), then `icon_chooser`, a `QLineEdit` with the button
  `icon_chooser_browse` (GtkFileChooserButton): the button asks
  `_blocking.get_open_file(<the window>, "Select an icon", <the folder of the text>,
  IMAGES)` and puts a picked path in the line; `""` changes nothing. A change of the line's
  text posts the apply. The two are the `dependents()` of the part `icon_chooser`
  (`IconFile`), shown while `icon` is at `bindings.ICON_FILE` (upstream `:1239`); `label67`;
- `label69` (Favorites Operations): `label70` with `favorites_operations` (`FAVOPS_TEXTS`;
  `bindings.FAVOPS_ROW`) and `edit_favorites_operations`, shown at index
  `bindings.FAVOPS_CUSTOM` (`:1242`): a click runs `EditFavoriteOperationsDialog` through
  `Shell.run_modal` with the held list as `a:b` lines; OK parses the text as upstream
  (`:1232-1234`), holds the list and posts the apply. Difference from upstream: Cancel
  posts no apply (upstream posts one after every run, `:1236`);
- `label10` (Login & Lock Screen Support): `change_lock_screen_box`, hidden by its
  `VISIBILITY` row on a platform whose `capabilities().lock_screen` is False;
  `copyto_enabled`; `label26` with `copyto_folder_chooser` (a `FolderButton` under a
  `CopyToChooser`, the part of the ids `folder_chooser_copyto` and
  `copyto_folder_chooser`; `bindings.COPYTO_ROW`), `copyto_use_default` (sets the engine's
  default folder, `:1274-1276`) and the link `copyto_faq_link`; `copyto_encrypted_note`;
  `copyto_permissions_box` with the two warnings, `label25` and `copyto_fix_permissions`;
  `label19`.
The enabled and visible states are rows of `bindings.SENSITIVITY` and `bindings.VISIBILITY`
(upstream `:1238-1271`).

`copyto_state(folder)` → `(under_encrypted, can_write, can_read)` as upstream computes them
(`:1258-1263`). It is read through this module at each call, so a test and the capture rig
replace it. `under_encrypted` keeps the upstream expression, `Util.is_home_encrypted()` and
`folder.startswith(home + "/")`: on Windows `is_home_encrypted()` is True and no path starts
with `home + "/"`, so the note stays hidden. `can_read` keeps `st_mode | S_IROTH`,
which is never zero (an upstream defect). A folder that does not exist gives
`(False, False, True)`: the port's chooser can hold a folder that is gone.

`CopyToChooser(button, default)` is a `FolderChooser` that is also a controller and a
dependent of the form: `state()` gives the chooser, `dependents()` its button,
`is_default()` whether the folder is `default()` (the engine's default folder) and `read()`
the held triple. The chooser calls `copyto_state(folder)` at two places: in `set_folder`
(the load, a chosen folder, `copyto_use_default`) and in `refresh()`, which the fix handler
calls once after its command. A form evaluation reads the held triple and touches no file.
The page sets its `on_change`: the form is evaluated again and the apply posted
(upstream `on_copyto_changed`, `:1250-1272`).

`copyto_fix_permissions` (upstream `:1278-1296`): `Util.superuser_exec("chmod", mode,
folder)` with `a+`, `r` when the held triple says the folder cannot be read and `w` when it
cannot be written; then `refresh()` and `on_change`. `PlatformUnsupported` (the `win32`
branch of `superuser_exec`) gives one WARNING without a
traceback and a notification that names the folder's Properties window. Another failure
gives one notification whose text names `sudo chmod` (upstream `:1290-1294`).
"""

import logging
import os
import stat

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QPushButton
from PySide6.QtWidgets import QVBoxLayout, QWidget

from variety.qt import _blocking
from variety.qt.dialogs.edit_favorite_operations import EditFavoriteOperationsDialog
from variety.qt.dialogs.folder_chooser import FolderButton, FolderChooser
from variety.qt.preferences import bindings
from variety.platform import PlatformUnsupported
from variety.Util import Util, _

logger = logging.getLogger("variety")

# `.ui:3444-3452`, by index (`bindings.ICONS`)
ICON_TEXTS = ("Light", "Dark", "Number 1", "Number 2", "Number 3", "Number 4",
              "Use current wallpaper", "Custom image...", "None")
# `.ui:3562-3565`, by index (`bindings.FAVOPS`)
FAVOPS_TEXTS = ("Copy to Favorites", "Move to Favorites", "Both Copy and Move",
                "Depends on folder...")
ICON_TITLE = "Select an icon"  # `.ui:3469`
IMAGES = "Images (*.png *.svg *.jpg *.jpeg *.gif *.bmp *.ico);;All files (*)"
FAQ = "https://answers.launchpad.net/variety/+faq/2271"  # `.ui:3742`
HIDDEN_ICON = ("When the icon is hidden, Variety can be controlled from the command line, or "
               "from the launcher quicklist. Run \"variety --help\" to see all available "
               "commands.")
COPYTO = ("Copy wallpapers to a static location (for programs like LightDM that require a "
          "static path)")
ENCRYPTED = ("It seems your home folder is encrypted, so using folders inside it will not "
             "work.")
NO_WRITE = "You don't have write permissions for this folder."
NO_READ = "Permissions do not allow world readable access to this folder."
ADJUST = ("Variety can adjust the permissions, but you will have to provide superuser "
          "privileges.")
UNSUPPORTED = ("Variety cannot change folder permissions on this system. Choose another "
               "folder, or change its permissions in its Properties window.")
PRIVACY = ("<b>Privacy warning:</b> To show your wallpaper in a display manager, it may need "
           "read permissions to the image. With this option on, Variety will copy the "
           "wallpapers to a public folder and change their permissions to make them readable "
           "by all. By default, the folder is ~/Pictures if your home folder in not "
           "encrypted, and /usr/share/backgrounds if it is. Please use with care on "
           "multiuser systems.")


def _name(text):
    return text.strip().rstrip(":").strip()


def copyto_state(folder):
    under_encrypted = Util.is_home_encrypted() and folder.startswith(
        os.path.expanduser("~") + "/")
    can_write = os.access(folder, os.W_OK)
    try:
        can_read = bool(os.stat(folder).st_mode | stat.S_IROTH)
    except OSError:
        can_read = True
    return bool(under_encrypted), can_write, can_read


class IconFile:
    """The part `icon_chooser`: the line that holds the icon file and its Browse button."""

    def __init__(self, line, browse):
        self.line = line
        self.browse = browse

    def text(self):
        return self.line.text()

    def set_text(self, text):
        self.line.setText(text)

    def dependents(self):
        return (self.line, self.browse)


class CopyToChooser(FolderChooser):
    def __init__(self, button, default):
        super().__init__(button)
        self.default = default
        self.on_state = None
        self.held = None  # the triple of `copyto_state(folder)`, read by `refresh()`

    def set_folder(self, folder):
        super().set_folder(folder)
        self.refresh()

    def refresh(self):
        self.held = copyto_state(self.folder)

    def state(self):
        return self

    def dependents(self):
        return (self.button,)

    def is_default(self):
        default = self.default()
        return bool(self.folder and default) and self.folder == os.path.normpath(default)

    def read(self):
        return self.held


def build(dialog, page):
    body = page.body
    group = []  # the indented column under the last heading

    def heading(text, name):
        page.heading(_(text), name)
        group[:] = [page.indented()]

    def row():
        layout = QHBoxLayout()
        group[0].addLayout(layout)
        return layout

    def combo(layout, text, label_id, name, items):
        label = page.label(_(text), label_id, layout)
        widget = page.add(QComboBox(body), name, layout)
        for shown in items:
            widget.addItem(_(shown))
        label.setBuddy(widget)
        return widget

    def button(text, name, layout):
        return page.add(QPushButton(_(text), body), name, layout)

    binder_changed = (lambda held: lambda *_args: dialog.binder.changed(held))

    heading("Indicator Icon", "label66")
    icon_row = row()
    icon = combo(icon_row, "Indicator icon:", "label71", "icon", ICON_TEXTS)
    line = page.add(QLineEdit(body), "icon_chooser", icon_row)
    line.setAccessibleName(_(ICON_TITLE))
    browse = button("Browse…", "icon_chooser_browse", icon_row)
    # the spare width goes to the line while it shows and to the trailing stretch while it
    # is hidden, so `icon` keeps one x and one width in every state
    icon_row.setStretchFactor(line, 1)
    icon_row.addStretch(0)
    dialog.parts["icon_chooser"] = IconFile(line, browse)
    icon.currentIndexChanged.connect(binder_changed(bindings.ICON_ROW))
    line.textChanged.connect(binder_changed(bindings.ICON_ROW))

    def on_browse(_checked=False):
        folder = os.path.dirname(line.text()) if line.text() else ""
        picked = _blocking.get_open_file(browse.window(), _(ICON_TITLE), folder, _(IMAGES))
        if picked:
            line.setText(os.path.normpath(picked))

    browse.clicked.connect(on_browse)
    page.label(_(HIDDEN_ICON), "label67", group[0], wrap=True)

    heading("Favorites Operations", "label69")
    favops_row = row()
    favops = combo(favops_row, "Favorites operations to show in main menu:", "label70",
                   "favorites_operations", FAVOPS_TEXTS)
    edit = button("Edit...", "edit_favorites_operations", favops_row)
    favops_row.addStretch(1)
    favops.currentIndexChanged.connect(binder_changed(bindings.FAVOPS_ROW))

    def on_edit(_checked=False):
        held = dialog.binder.state.get("favorites_operations") or []
        top = EditFavoriteOperationsDialog("\n".join(":".join(pair) for pair in held), dialog)
        try:
            dialog.shell.run_modal(top)
            text = top.result_text()
        finally:
            top.deleteLater()
        if text is None:
            return
        dialog.binder.state["favorites_operations"] = [
            entry.strip().split(":") for entry in text.split("\n") if entry]
        dialog.binder.changed(bindings.FAVOPS_ROW)

    edit.clicked.connect(on_edit)

    heading("Login & Lock Screen Support", "label10")
    page.add(QCheckBox(_("Change lock screen background automatically"), body),
             "change_lock_screen_box", group[0])
    page.add(QCheckBox(_(COPYTO), body), "copyto_enabled", group[0])
    folder_row = row()
    label = page.label(_("Copy wallpaper image files to this folder: "), "label26", folder_row)
    folder_button = page.add(FolderButton(body), "copyto_folder_chooser", folder_row)
    label.setBuddy(folder_button)
    facade = dialog.shell.facade
    chooser = CopyToChooser(folder_button, lambda: facade.get_actual_copyto_folder("Default"))
    dialog.parts["folder_chooser_copyto"] = dialog.parts["copyto_folder_chooser"] = chooser
    folder_button.setAccessibleName("%s: %s" % (_name(label.text()),
                                                folder_button.accessibleName()))
    use_default = button("Reset to default", "copyto_use_default", folder_row)
    page.link(FAQ, "copyto_faq_link", _("Still doesn't work?"), folder_row)
    folder_row.addStretch(1)
    page.label(_(ENCRYPTED), "copyto_encrypted_note", group[0], wrap=True)
    box = page.add(QWidget(body), "copyto_permissions_box", group[0])
    inner = QVBoxLayout(box)
    inner.setContentsMargins(0, 0, 0, 0)
    page.label(_(NO_WRITE), "copyto_write_permissions_warning", inner, wrap=True)
    page.label(_(NO_READ), "copyto_read_permissions_warning", inner, wrap=True)
    page.label(_(ADJUST), "label25", inner, wrap=True)
    fix_row = QHBoxLayout()
    inner.addLayout(fix_row)
    fix = button("OK, adjust the permissions", "copyto_fix_permissions", fix_row)
    fix_row.addStretch(1)
    page.label(_(PRIVACY), "label19", group[0], wrap=True)

    def on_copyto_changed():
        dialog.binder.evaluate()
        dialog.binder.changed(bindings.COPYTO_ROW)

    def on_use_default(_checked=False):
        chooser.set_folder(facade.get_actual_copyto_folder("Default"))
        chooser.on_change()

    def on_fix(_checked=False):
        folder = chooser.get_folder()
        _encrypted, can_write, can_read = chooser.read()
        mode = "a+" + ("" if can_read else "r") + ("" if can_write else "w")
        try:
            Util.superuser_exec("chmod", mode, folder)
        except PlatformUnsupported as e:
            logger.warning("Could not adjust copyto folder permissions: %s", e)
            facade.show_notification(_("Could not adjust permissions"), _(UNSUPPORTED))
        except Exception:
            logger.exception("Could not adjust copyto folder permissions")
            facade.show_notification(
                _("Could not adjust permissions"),
                _('You may try manually running this command:\nsudo chmod %s "%s"')
                % (mode, folder))
        chooser.refresh()
        chooser.on_change()

    chooser.on_change = on_copyto_changed
    use_default.clicked.connect(on_use_default)
    fix.clicked.connect(on_fix)
    page.end()
