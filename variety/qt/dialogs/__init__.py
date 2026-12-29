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

"""The dialogs of the Qt shell (upstream `variety/*Dialog.py`, `variety/FolderChooser.py`
and the `.ui` files of `variety/data/ui`).

Every widget's `objectName` is its Glade id (or its hand-row id in
`tests/qt/glade_manifest_hand.json`); a widget with no Glade origin has no name (GT-02). A
top-level window class (`about`, `welcome`, `privacy`) is constructed in `variety/qt/shell.py`
only (QB-02); a child dialog is constructed in its parent's module with the parent passed.
No module here calls a blocking Qt call: a modal dialog runs through `Shell.run_modal` and a
native dialog through `variety.qt._blocking` (DL-09).
"""
