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

"""QP-01: the three builtin quote plugins import on Windows.
`CustomUnixCommand.py`, `FortuneSource.py`, `UrbanDictionarySource.py` import
`from locale import gettext` (POSIX-only); the fix imports `gettext` from `gettext`."""

import os
import subprocess
import sys
from pathlib import Path

from tests.core.test_import_guard import _guard

CLONE = Path(__file__).resolve().parents[2]
PLUGINS = ["variety.plugins.builtin.quotes." + n
           for n in ("CustomUnixCommand", "FortuneSource", "UrbanDictionarySource")]

_PROBE = r'''
import importlib, sys
sys.path.insert(0, sys.argv[1])
for m in sys.argv[2:]:
    importlib.import_module(m)
print("ok")
'''


def test_qp01_quote_plugins_import():
    """QP-01: `KNOWN_IMPORT_FAILURES == {}`; importing the three plugins in a `py -I` child
    exits 0 (AG-03 [boundary] then passes with no exclusions)."""
    assert dict(_guard("KNOWN_IMPORT_FAILURES")) == {}
    r = subprocess.run([sys.executable, "-I", "-c", _PROBE, str(CLONE), *PLUGINS],
                       capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, VARIETY_PLATFORM="fake"))
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]
