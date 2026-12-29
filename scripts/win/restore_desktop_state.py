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

r"""Restore the desktop from the live-test wrapper's snapshot.

Usage: py scripts\win\restore_desktop_state.py [--snapshot PATH]

PATH defaults to `%LOCALAPPDATA%\variety-test\desktop_state.json`, the snapshot
`preserved_desktop_state` writes before a live test changes anything and keeps when its own
restore fails or the run is killed. Runs from any working directory with no PYTHONPATH: it
puts the clone root on `sys.path` itself.

Restores the items the snapshot holds (style and tile with their types, `Variety*` Run values,
the wallpaper by SPI set, then Explorer's `Wallpapers` history), re-reads them and compares
with types. Exit 0: restored and verified, snapshot deleted, its directory too when empty.
Exit 1: a restore step failed, the verify found a difference, or the snapshot is
unreadable (nothing written); the snapshot is kept. Exit 2: no snapshot (`no snapshot: <path>` on stderr).
"""

import argparse
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
if str(CLONE) not in sys.path:
    sys.path.insert(0, str(CLONE))

from tests.live import _desktop_state as ds  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="Restore the desktop from a live-test snapshot")
    parser.add_argument("--snapshot", type=Path, default=None,
                        help="snapshot file (default %%LOCALAPPDATA%%\\variety-test\\"
                             "desktop_state.json)")
    args = parser.parse_args(argv)
    path = args.snapshot if args.snapshot is not None else ds.snapshot_path()
    if not path.is_file():
        print("no snapshot: %s" % path, file=sys.stderr)
        return 2
    try:
        snap = ds.read_snapshot(path)
    except (OSError, ValueError) as e:
        print("snapshot unreadable, nothing written: %s: %s" % (path, e), file=sys.stderr)
        return 1
    errors = ds.restore(snap)
    diffs = ds.verify(snap)
    if errors or diffs:
        print(ds.mismatch_message(errors, diffs), file=sys.stderr)
        return 1
    ds.delete_snapshot(path)
    print("restored and verified from %s; snapshot deleted" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
