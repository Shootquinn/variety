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

"""Known-bad control: a FakePlatform that applies the wallpaper after a hook exits 3.

Used only by the EagerFake control run (`VARIETY_CONTRACT_BACKEND=eager`,
tests/platform/conftest.py); PC-05[rc3] must fail against it.
"""

from variety.platform.fake import FakePlatform


class EagerFake(FakePlatform):
    def set_wallpaper(self, path, mode, *, auto="manual", original=None, script=None):
        hook = self.resolve_hook("set_wallpaper", script=script)
        if hook is not None:
            self.run_hook(hook, [path, auto, path if original is None else original, mode], timeout=10)
        self._apply_wallpaper(path, mode)  # ignores rc 3 ("handled")
