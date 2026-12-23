r"""Restore the desktop from the live-test wrapper's snapshot (TP-4.1c; C-3).

Usage: py scripts\win\restore_desktop_state.py [--snapshot PATH]

PATH defaults to `%LOCALAPPDATA%\variety-test\desktop_state.json`, the snapshot
`preserved_desktop_state` writes before a live test changes anything and keeps when its own
restore fails or the run is killed. Runs from any working directory with no PYTHONPATH: it
puts the clone root on `sys.path` itself.

Restores the items the snapshot holds (style and tile with their types, `Variety*` Run values,
the wallpaper by SPI set, then Explorer's `Wallpapers` history), re-reads them and compares
with types. Exit 0: restored and verified, snapshot deleted, its directory too when empty
(S14 FIX-1). Exit 1: a restore step failed, the verify found a difference, or the snapshot is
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
