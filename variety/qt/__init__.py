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

"""Qt shell: PySide6 widgets on `variety.host.run()`.

`app.main` is the GUI entry (`python -m variety`, `[project.gui-scripts]`). `scheduler.QtScheduler`
runs the engine's owner-thread work on the GUI thread; `ui_port.QtUIPort` is the UIPort. This
package imports PySide6 and `variety`; no ctypes, winrt or win32 binding (NT-03). This
module imports nothing.
"""
