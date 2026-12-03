"""IL-01..IL-04: `import variety` is light; the dbus/gi bootstrap lives in `variety/gtk_main.py` (TP-2.2b).

IL-01, IL-02 and IL-03 [submodule_first] run in a fresh `py -I` interpreter
with the clone root on `sys.path` and no conftest, so the gi stub is absent
unless the child installs it.
"""

import ast
import json
import logging
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
GTK_MAIN = CLONE / "variety" / "gtk_main.py"


def _child(code, timeout=120):
    prog = "import sys\nsys.path.insert(0, %r)\n%s" % (str(CLONE), code)
    r = subprocess.run([sys.executable, "-I", "-c", prog], cwd=str(CLONE),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    return r


def _last_json(r):
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    assert lines, "no result line (exit %d):\n%s%s" % (r.returncode, r.stdout, r.stderr)
    return json.loads(lines[-1])


def test_il01_import_variety_without_stub():
    """IL-01: `import variety` without the stub exits 0; gi, dbus, cairo not loaded."""
    r = _child("import json\nimport variety\n"
               "print(json.dumps({m: m in sys.modules for m in ('gi', 'dbus', 'cairo')}))")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _last_json(r) == {"gi": False, "dbus": False, "cairo": False}


def test_il02_entry_point_intact_and_lazy():
    """IL-02: `variety.main` callable; `variety.gtk_main` not imported by `import variety`;
    pyproject keeps `variety = "variety:main"`."""
    r = _child("import json\nimport variety\n"
               "print(json.dumps({'callable': callable(getattr(variety, 'main', None)),"
               " 'gtk_main': 'variety.gtk_main' in sys.modules}))")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _last_json(r) == {"callable": True, "gtk_main": False}
    with open(CLONE / "pyproject.toml", "rb") as f:
        scripts = tomllib.load(f)["project"]["scripts"]
    assert scripts.get("variety") == "variety:main"


_SUBMODULE_FIRST = """
import json, logging
try:
    from tests._stubs import gi_stub
    gi_stub.install()  # Util imports gi until 2.4; the line goes at 3.3 (stub deleted)
except ImportError:
    pass
import variety.Options
print(json.dumps({"cls": type(logging.getLogger("variety")).__name__}))
"""


@pytest.mark.parametrize("mode", ["in_process", "submodule_first"])
def test_il03_logger_class_is_safelogger(mode):
    """IL-03: SafeLogger is the logger class after `import variety` and when a submodule is imported first."""
    if mode == "in_process":
        import variety  # noqa: F401
        assert logging.getLoggerClass().__name__ == "SafeLogger"
        return
    r = _child(_SUBMODULE_FIRST)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _last_json(r) == {"cls": "SafeLogger"}


def test_il04_bootstrap_in_gtk_main():
    """IL-04: `variety/gtk_main.py` defines main, VarietyService, _check_quit, _sigint_handler, _GtkScheduler."""
    assert GTK_MAIN.is_file(), "missing: %s" % GTK_MAIN
    tree = ast.parse(GTK_MAIN.read_text(encoding="utf-8"))
    defined = {n.name for n in tree.body
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    need = {"main", "VarietyService", "_check_quit", "_sigint_handler", "_GtkScheduler"}
    assert need <= defined, sorted(need - defined)
