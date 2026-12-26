"""Upstream text (plan harness rule 24; TP-8.4 "Text readers"; from `[8.4a]`).

`text(path)` returns the text of `git show characterization-dr2:<path>`, `path` relative to
the clone with forward slashes, cached for the process. A test or script that reads a file
of the GTK removal list (`tests/checks/gtk_removal_list.txt`) as text reads it here: the
files leave the working tree at `[8.4b]`, and the tag keeps them. The helper serves one
revision, the tag. Line ends are returned as `\\n` (`variety/FolderChooser.py` is stored
with CRLF), as `Path.read_text` returns them.

A missing tag or path raises `LookupError` with the tag's name in the message. The module
imports the standard library alone: `scripts/qt/glade_manifest.py` imports it outside
pytest.
"""

import functools
import subprocess
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
TAG = "characterization-dr2"


@functools.lru_cache(maxsize=None)
def text(path):
    """The text of `path` at the tag `TAG`."""
    path = str(path).replace("\\", "/")
    r = subprocess.run(["git", "-C", str(CLONE), "show", "%s:%s" % (TAG, path)],
                       capture_output=True, timeout=60)
    if r.returncode != 0:
        raise LookupError("upstream_text: `git show %s:%s` failed (tag %s, exit %d): %s" % (
            TAG, path, TAG, r.returncode, r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout.decode("utf-8").replace("\r\n", "\n")
