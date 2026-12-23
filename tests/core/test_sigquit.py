"""SQ-02: `signal.SIGQUIT` guarded in `gtk_main.py` (TP-5.4a commit 3, M7; P-7).
`signal.SIGQUIT` does not exist on Windows; the unguarded call raises AttributeError."""

import ast
from pathlib import Path

GTK_MAIN = Path(__file__).resolve().parents[2] / "variety" / "gtk_main.py"


def _guarded(node, parents):
    for p in parents:
        if isinstance(p, ast.If) and node in ast.walk(ast.Module(body=p.body, type_ignores=[])):
            t = p.test
            if (isinstance(t, ast.Call) and isinstance(t.func, ast.Name) and t.func.id == "hasattr"
                    and len(t.args) == 2 and isinstance(t.args[0], ast.Name)
                    and t.args[0].id == "signal" and isinstance(t.args[1], ast.Constant)
                    and t.args[1].value == "SIGQUIT"):
                return True
    return False


def test_sq02_sigquit_guarded():
    """SQ-02: AST over `gtk_main.py`: every `signal.SIGQUIT` reference sits inside an
    `if hasattr(signal, "SIGQUIT")` body."""
    tree = ast.parse(GTK_MAIN.read_text(encoding="utf-8"))
    parents = {}
    for p in ast.walk(tree):
        for c in ast.iter_child_nodes(p):
            parents[c] = p
    refs = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "SIGQUIT"
            and isinstance(n.value, ast.Name) and n.value.id == "signal"]
    assert refs, "no signal.SIGQUIT reference in gtk_main.py"
    unguarded = []
    for n in refs:
        chain, cur = [], n
        while cur in parents:
            cur = parents[cur]
            chain.append(cur)
        if not _guarded(n, chain):
            unguarded.append(n.lineno)
    assert unguarded == [], "unguarded signal.SIGQUIT at gtk_main.py lines %s" % unguarded
