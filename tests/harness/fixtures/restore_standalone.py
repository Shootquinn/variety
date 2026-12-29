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

r"""DS-05 [standalone] fixture: `restore_desktop_state.py` as a plain command line.

Usage: restore_standalone.py <script> [script args...]   (run with `py -I`)

Installs `desktop_backstop` (any registry write, blocked subprocess or SPI set prints
`desktop backstop: ...` to stderr), then drops every `tests*` and `variety*` module this runner
imported and sets `sys.path` as `py <script>` would: the script's directory first, the clone
root absent. Runs the script as `__main__` with its arguments and exits with its exit code.
"""

import runpy
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CLONE))

from tests._harness import desktop_backstop  # noqa: E402

desktop_backstop.install()
if not desktop_backstop.installed():
    print("backstop not installed", file=sys.stderr)
    sys.exit(3)

script = Path(sys.argv[1]).resolve()
for name in [m for m in sys.modules if m.split(".")[0] in ("tests", "variety")]:
    del sys.modules[name]
sys.path[:] = [str(script.parent)] + [p for p in sys.path[1:]
                                      if p and Path(p).resolve() != CLONE]
sys.argv = [str(script)] + sys.argv[2:]
try:
    runpy.run_path(str(script), run_name="__main__")
except SystemExit as e:
    sys.exit(e.code)
sys.exit(0)
