"""IG-10 [runtime] probe (TP-8.4 `[8.4a]`). Run through `tests/_harness/child.py`:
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
