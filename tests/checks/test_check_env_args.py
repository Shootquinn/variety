"""CGE-01: `scripts/env/check_env.py` records an absolute `--python` path (TP-9.1a; CG-1, Step 8
S9 ruling; `scripts/env/check_env.py:432`, `:440`).

`check_env.main(argv)` runs each `(n, name, fn)` of the module list `CHECKS` with the parsed
`args`. The node replaces `CHECKS` with one recorder and starts `main` from the clone with a
relative `--python`. Control (ER-9, not a node): from Git Bash in `variety/`,
`py -3.14 scripts/env/check_env.py --python .venv/Scripts/python.exe` exits 0 with 7/7.
"""

import importlib.util
import os
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "env" / "check_env.py"
RELATIVE = ".venv/Scripts/python.exe"


def _load():
    spec = importlib.util.spec_from_file_location("check_env_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cge01_abspath(monkeypatch, capsys):
    """CGE-01 [abspath]: the recorded `args.python` is absolute and equals
    `os.path.abspath(".venv/Scripts/python.exe")` taken in the clone."""
    check_env = _load()
    seen = []

    def recorder(args, decisions):
        seen.append(args.python)
        return True, "recorded"

    monkeypatch.setattr(check_env, "CHECKS", [(1, "recorder", recorder)])
    monkeypatch.chdir(CLONE)
    rc = check_env.main(["--python", RELATIVE])
    capsys.readouterr()
    assert rc == 0 and len(seen) == 1, (rc, seen)
    assert os.path.isabs(seen[0]), seen[0]
    assert seen[0] == os.path.abspath(RELATIVE), (seen[0], os.path.abspath(RELATIVE))
