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

r"""In-memory desktop for the wrapper tests. Not a test module.

`FakeDesktop.install(monkeypatch)` replaces `winreg.OpenKey`, `OpenKeyEx`, `CreateKey`,
`CreateKeyEx`, `QueryValueEx`, `EnumValue`, `SetValueEx`, `DeleteValue`, `CloseKey` and
`variety.platform.windows._win32.user32` with this object's methods (monkeypatch also
replaces the desktop guard's registry patches for the test). State: `keys[subkey][name] =
(value, type)` for `Control Panel\Desktop`, the Run key and Explorer's `Wallpapers` key (seeded
with `BackgroundType` 0 REG_DWORD and two history paths), `wallpaper` for SPI. An SPI set
emulates Explorer: the path goes onto `BackgroundHistoryPath0` and 0-3 shift down
to 1-4. `ops` records every call as `(name, detail)`. Faults for the known-bads: `drop_writes`
(value names whose `SetValueEx` is ignored), `force_type` (value name → type written instead
of the one asked) and `spi_set_fails` (an SPI set returns 0 and changes nothing).
"""

import winreg

DESKTOP = "Control Panel\\Desktop"
RUN = "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
WALLPAPERS = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Wallpapers"
HISTORY = tuple("BackgroundHistoryPath%d" % i for i in range(5))
SPI_SETDESKWALLPAPER = 0x0014
SPI_GETDESKWALLPAPER = 0x0073
ERROR_NO_MORE_ITEMS = 259


class _Key:
    def __init__(self, sub):
        self.sub = sub

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def Close(self):
        pass


class FakeDesktop:
    def __init__(self, wallpaper="C:\\Win\\Web\\img0.jpg", style=("6", winreg.REG_SZ),
                 tile=("0", winreg.REG_SZ), run=None):
        self.wallpaper = wallpaper
        self.keys = {DESKTOP: {"WallpaperStyle": style, "TileWallpaper": tile},
                     RUN: dict(run or {}),
                     WALLPAPERS: {"BackgroundType": (0, winreg.REG_DWORD),
                                  "BackgroundHistoryPath0": (wallpaper, winreg.REG_SZ),
                                  "BackgroundHistoryPath1": ("C:\\Win\\Web\\img19.jpg",
                                                             winreg.REG_SZ)}}
        self.ops = []
        self.drop_writes = set()
        self.force_type = {}
        self.spi_set_fails = False

    def state(self):
        """A comparable copy: (wallpaper, {subkey: {name: (value, type)}})."""
        return self.wallpaper, {k: dict(v) for k, v in self.keys.items()}

    # ------------------------------------------------------------ winreg

    def _sub(self, root, sub):
        assert root == winreg.HKEY_CURRENT_USER, root
        sub = sub.rstrip("\\")
        if sub not in self.keys:
            raise FileNotFoundError(2, "fake registry: no key", sub)
        return sub

    def OpenKey(self, root, sub, reserved=0, access=winreg.KEY_READ):
        self.ops.append(("OpenKey", sub))
        return _Key(self._sub(root, sub))

    OpenKeyEx = OpenKey

    def CreateKey(self, root, sub):
        self.ops.append(("CreateKey", sub))
        return _Key(self._sub(root, sub))

    def CreateKeyEx(self, root, sub, reserved=0, access=winreg.KEY_WRITE):
        return self.CreateKey(root, sub)

    def QueryValueEx(self, key, name):
        self.ops.append(("QueryValueEx", name))
        values = self.keys[key.sub]
        if name not in values:
            raise FileNotFoundError(2, "fake registry: no value", name)
        return values[name]

    def EnumValue(self, key, index):
        self.ops.append(("EnumValue", index))
        items = list(self.keys[key.sub].items())
        if index >= len(items):
            err = OSError(None, "No more data is available", None, ERROR_NO_MORE_ITEMS)
            raise err
        name, (value, typ) = items[index]
        return name, value, typ

    def SetValueEx(self, key, name, reserved, typ, value):
        self.ops.append(("SetValueEx", name))
        if name in self.drop_writes:
            return
        self.keys[key.sub][name] = (value, self.force_type.get(name, typ))

    def DeleteValue(self, key, name):
        self.ops.append(("DeleteValue", name))
        if name not in self.keys[key.sub]:
            raise FileNotFoundError(2, "fake registry: no value", name)
        del self.keys[key.sub][name]

    def CloseKey(self, key):
        self.ops.append(("CloseKey", key.sub))

    # ------------------------------------------------------------ user32

    def SystemParametersInfoW(self, action, param, pv, flags):
        action = getattr(action, "value", action)
        if action == SPI_GETDESKWALLPAPER:
            self.ops.append(("SPI_GET", None))
            pv.value = self.wallpaper
            return 1
        if action == SPI_SETDESKWALLPAPER:
            path = getattr(pv, "value", pv)
            self.ops.append(("SPI_SET", (path, getattr(flags, "value", flags))))
            if self.spi_set_fails:
                return 0
            self.wallpaper = path
            self._push_history(path)
            return 1
        raise AssertionError("unexpected SPI action 0x%04X" % action)

    def _push_history(self, path):
        """Explorer's recent-images list: the new path first, the rest shifted down by one."""
        values = self.keys[WALLPAPERS]
        old = [values.get(n) for n in HISTORY]
        new = [(path, winreg.REG_SZ)] + old[:-1]
        for name, pair in zip(HISTORY, new):
            if pair is None:
                values.pop(name, None)
            else:
                values[name] = pair

    def user32(self):
        return self

    # ------------------------------------------------------------ install

    def install(self, monkeypatch):
        from variety.platform.windows import _win32

        for name in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx", "QueryValueEx",
                     "EnumValue", "SetValueEx", "DeleteValue", "CloseKey"):
            monkeypatch.setattr(winreg, name, getattr(self, name))
        monkeypatch.setattr(_win32, "user32", self.user32)
        return self
