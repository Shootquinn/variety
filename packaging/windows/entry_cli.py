"""Frozen entry of `variety-cli.exe`, the console launcher over the same `_internal` (TP-9.1b;
D9-3): `--version`, `--help` and replies forwarded from a running instance print here. The
Windows UI language selects the catalog before the app is imported (ULG-01; review §S8 F-6)."""

from variety_lib import uilang

uilang.apply()

from variety.qt.app import main  # noqa: E402

if __name__ == "__main__":
    main()
