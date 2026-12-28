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

"""Upstream text of files the GTK removal deleted, read from the `characterization-dr2` tag.

`text(path)` returns the text of `git show characterization-dr2:<path>`, `path` relative to
the clone with forward slashes, cached for the process. A test or script that reads a file
of the GTK removal list (`tests/checks/gtk_removal_list.txt`) as text reads it here: the
files are gone from the working tree, and the tag keeps them. The helper serves one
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
