"""The MR-02 body rule (TP-4.1b; S8 FIX-2), shared by MR-02 and PS-03.

A function has a body unless, after its docstring, it holds nothing, a sole `pass`, a sole
`_todo(...)` call, or a sole `raise NotImplementedError[(...)]`. An inherited base body counts
(the caller passes the attribute the class resolves, e.g. `Platform.resolve_hook`).
"""

import ast
import inspect
import textwrap


def has_body(fn):
    src = textwrap.dedent(inspect.getsource(fn))
    node = ast.parse(src).body[0]
    body = [s for s in node.body
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    if not body or (len(body) == 1 and isinstance(body[0], ast.Pass)):
        return False
    if len(body) == 1:
        s = body[0]
        if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and \
                isinstance(s.value.func, ast.Name) and s.value.func.id == "_todo":
            return False
        if isinstance(s, ast.Raise) and s.exc is not None:
            exc = s.exc.func if isinstance(s.exc, ast.Call) else s.exc
            if isinstance(exc, ast.Name) and exc.id == "NotImplementedError":
                return False
    return True
