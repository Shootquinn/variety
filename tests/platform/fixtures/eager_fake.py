"""Known-bad control (TP-2.3): a FakePlatform that applies the wallpaper after a hook exits 3.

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
