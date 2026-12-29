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

"""Frozen entry of `variety-cli.exe`, the console launcher over the same `_internal`:
`--version`, `--help` and replies forwarded from a running instance print here. The Windows UI
language selects the catalog before the app is imported."""

from variety_lib import uilang

uilang.apply()

from variety.qt.app import main  # noqa: E402

if __name__ == "__main__":
    main()
