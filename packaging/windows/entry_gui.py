"""Frozen entry of `Variety.exe`, the windowed launcher. The Windows UI language selects
the catalog before the app is imported."""

from variety_lib import uilang

uilang.apply()

from variety.qt.app import main  # noqa: E402

if __name__ == "__main__":
    main()
