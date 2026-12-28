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

"""IG-10 [runtime] probe. Run through `tests/_harness/child.py`:
`ig10_import_probe.py <modules.json>`. Imports each dotted module name of the JSON list and
prints one JSON line: `failed` ([module, repr of the exception]), `found` (which of gi, dbus,
cairo are in `sys.modules`), `imported` (the count that imported)."""

import importlib
import json
import sys
from pathlib import Path

ROOTS = ("gi", "dbus", "cairo")

modules = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
failed = []
for name in modules:
    try:
        importlib.import_module(name)
    except BaseException as e:  # noqa: BLE001 (a SystemExit at import is a failure too)
        failed.append([name, repr(e)])
found = sorted({key.split(".")[0] for key in sys.modules if key.split(".")[0] in ROOTS})
print(json.dumps({"failed": failed, "found": found, "imported": len(modules) - len(failed)}))
