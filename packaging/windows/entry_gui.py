"""Frozen entry of `Variety.exe`, the windowed launcher (TP-9.1b; D9-2). The Windows UI
language selects the catalog before the app is imported (ULG-01; review §S8 F-6)."""

from variety_lib import uilang

uilang.apply()

from variety.qt.app import main  # noqa: E402

if __name__ == "__main__":
    main()
