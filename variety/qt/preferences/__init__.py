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

"""The Preferences dialog of the Qt shell (upstream `variety/PreferencesVarietyDialog.py`
and `variety/data/ui/PreferencesVarietyDialog.ui`).

`bindings.py`: the binding table, the sensitivity rows and the `Binder` that loads
the controls from a fresh `Options` read and applies them after a delay. `dialog.py`:
`PreferencesDialog`, the notebook and its pages; the Wallpaper page is bound.
Inside `variety/qt` the dialog is constructed in `shell.py` only; every widget's
`objectName` is its Glade id or its hand-row id (GT-02).
"""
