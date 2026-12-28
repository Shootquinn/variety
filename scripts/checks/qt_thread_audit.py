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

"""Qt thread audit (TA-10): no GUI call from a worker thread under `variety/qt`.

Usage: qt_thread_audit.py [ROOT]
ROOT: a folder or one `.py` file; default `variety/qt` of the clone this script is in. AST
only; no module of ROOT is imported. `PySide6.QtGui` and `PySide6.QtWidgets` are imported for
the GUI method names; no `QApplication` is built. Run it through `tests/_harness/child.py`.

Worker functions (Discovery). Roots: the `run` of a class with a base named `QRunnable` or
`QThread`; the `target` of a `Thread(` call; the first argument of a `.start(` call when it
names a function, a method of the class or a lambda. From a worker, to a fixed point:
(i) a call of a module-level function of the same module; (ii) `self.<name>(` to the method
`<name>` of the class (looked up through its in-tree bases) and to every override in a
subclass under ROOT, classes resolved by name through the `import` lines; (iii)
`self.<attribute>.<name>(` to each method `<name>` of a class of the same module and of a
class the module binds by `from <module under ROOT> import <Class>`. No method
is skipped for its body: a base method that raises `NotImplementedError` is a worker.
(iv) At every call of an attribute named `list` the first argument is `<alias>.<name>` or
`functools.partial(<alias>.<name>, ...)`, `<alias>` bound to `variety.core.thumbs` and `<name>`
a function of `variety/core/thumbs.py`: the function joins the list, and its body is not
read. Any other form is a hit `list`, except inside a function of `FORWARDERS` whose argument
is its own parameter.
(v) A call of a name bound by `from <module> import <name>`, or `<alias>.<name>(` with
`<alias>` bound to a module, when the module is under ROOT and holds that function: the
function joins the list. The same lookup serves a `target` and a `.start(` argument.

Thread entries the audit cannot resolve (reported for every file of ROOT, worker or not):
(vi) a name or attribute `tryStart`, `Timer`, `moveToThread`, `start_new_thread` or
`QtConcurrent`; a call of a function named `submit`; an attribute `create` on a receiver named
`QRunnable`. Each is a hit named by the matched word (`QRunnable.create` for the last).
(vii) a `.start(` call with a first argument that is no function, method or lambda found
above and no call of a class of ROOT with a `QRunnable` or `QThread` base: a hit
`<receiver>.start`. A `pool.start(job)` with `job` a local is such a hit (a known limit).

Hits inside a worker (nested `def` and `lambda` bodies are not read):
(a) a call `<receiver>.<name>(` with `<name>` a method of a GUI class, unless the receiver's
    root is allowed: a local or module-level name assigned from a call of `QImageReader`,
    `QImage`, `QSize`, a builtin, a standard-library name or a call on an allowed name; a
    standard-library module;
(b) an `emit(` call, an `invokeMethod(` call, the name `QTimer`;
(c) an `assert` statement (reported for every file of ROOT, worker or not);
(d) a `call_soon(` call outside a `try` body whose handlers name `SchedulerStopped`. Inside
    one it is the allowed hand-off.
A `Thread(` target that resolves to no function is a hit `target`.

Output: `<path>:<line>: <function>: <name>` per hit (`<receiver>.<name>` for (a), (iv), (vii)
and `QRunnable.create`);
`allowed: ...` per hit of `ALLOW`; `worker: <path>: <function>` per worker; `gui names: <n>`;
`workers: <n>`; `hits: <n>`. Paths are relative to the clone. Exit 1 with any hit, 2 on a
ROOT that does not exist, else 0.
"""

import ast
import builtins
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]

GUI_BASES = ("QWidget", "QAbstractItemModel", "QAction", "QLayout", "QPixmap")
ALLOWED_BUILDERS = ("QImageReader", "QImage", "QSize")
THREAD_BASES = ("QRunnable", "QThread")
HAND_OFF_NAMES = ("QTimer",)
CORE_THUMBS = "variety.core.thumbs"
FORWARDERS = (("variety/qt/thumbs/window.py", "ThumbsWindow.list"),)
ENTRY_NAMES = ("tryStart", "Timer", "moveToThread", "start_new_thread", "QtConcurrent")

# {(function, receiver text, name): reason}; pinned by TA-10 [zero]. The four `start` keys
# come from Discovery (vii). A reason holds no " (".
ALLOW = {
    ("QtScheduler._run_due", "self._waker.timer", "start"):
        "a QTimer interval in milliseconds, on the GUI thread",
    ("Shell.thumbs_add", "self._thumbs_show('history')", "start"):
        "ThumbsWindow.start takes the file list, on the GUI thread",
    ("Shell.thumbs_toggle", "self._thumbs_show(kind)", "start"):
        "ThumbsWindow.start takes the file list, on the GUI thread",
    ("Shell.thumbs_repaint", "new", "start"):
        "ThumbsWindow.start takes the file list, on the GUI thread",
    ("Loader.post", "self._handles", "append"):
        "a collections.deque; the name is QTextEdit.append",
    ("Loader.post", "self.scheduler", "cancel"):
        "Scheduler.cancel under the queue lock, thread-safe; a stale post cancels its handle",
    ("AbstractAddByQueryDialog._validate", "self", "validate"):
        "the dialog's own validate(query), a plain method; the name is QAbstractSpinBox.validate",
    ("AddConfigurableDialog.validate", "self.source", "validate"):
        "the source plugin's validate; no Qt object",
    ("AddWallhavenDialog.validate", "self.source", "validate"):
        "the source plugin's validate; no Qt object",
}


def gui_names():
    """Method names of every class of QtGui and QtWidgets that derives from a `GUI_BASES`
    class, less the names of `object`."""
    from PySide6 import QtCore, QtGui, QtWidgets
    bases = tuple(getattr(m, b) for b in GUI_BASES for m in (QtCore, QtGui, QtWidgets)
                  if hasattr(m, b))
    names = set()
    for module in (QtGui, QtWidgets):
        for attribute in dir(module):   # PySide6 fills a module's dict on first access
            value = getattr(module, attribute, None)
            if isinstance(value, type) and issubclass(value, bases):
                for name in dir(value):
                    member = getattr(value, name, None)
                    if callable(member) and not isinstance(member, type):
                        names.add(name)
    return names - set(dir(object))


class Module:
    def __init__(self, path, rel, dotted):
        self.path, self.rel, self.dotted = path, rel, dotted
        self.tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        self.functions, self.classes, self.assigned, self.imports = {}, {}, {}, {}
        for node in self.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                self.classes[node.name] = node
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.assigned[target.id] = node.value
        package = dotted.rsplit(".", 1)[0] if "." in dotted else ""
        if path.name == "__init__.py":
            package = dotted
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname:
                        self.imports[a.asname] = ("module", a.name)
                    else:
                        self.imports[a.name.split(".")[0]] = ("module", a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    parts = package.split(".") if package else []
                    parts = parts[:len(parts) - (node.level - 1)]
                    base = ".".join(parts + ([node.module] if node.module else []))
                for a in node.names:
                    self.imports[a.asname or a.name] = ("from", base, a.name)

    def methods(self, cls):
        return {n.name: n for n in self.classes[cls].body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def dotted_of(self, name):
        """The dotted module a module-level name is bound to by an import, or None."""
        entry = self.imports.get(name)
        if entry is None:
            return None
        if entry[0] == "module":
            return entry[1]
        return "%s.%s" % (entry[1], entry[2]) if entry[1] else entry[2]


def _stdlib(dotted):
    return bool(dotted) and dotted.split(".")[0] in sys.stdlib_module_names


def _rel(path, root):
    path = path.resolve()
    for base in (CLONE, root if root.is_dir() else root.parent):
        try:
            return path.relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
    return path.as_posix()


def load(root):
    root = Path(root).resolve()
    files = [root] if root.is_file() else sorted(root.rglob("*.py"))
    modules = []
    for path in files:
        rel = _rel(path, root)
        dotted = rel[:-len(".py")].replace("/", ".")
        if dotted.endswith(".__init__"):
            dotted = dotted[:-len(".__init__")]
        modules.append(Module(path, rel, dotted))
    return modules


def _last(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _root_name(node):
    """The leftmost name of a receiver chain, or None (a literal, a call of a non-name)."""
    while True:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, (ast.Attribute, ast.Subscript)):
            node = node.value
        elif isinstance(node, ast.Call):
            node = node.func
        else:
            return None


class Audit:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.modules = load(self.root)
        self.by_dotted = {m.dotted: m for m in self.modules}
        self.workers = {}   # (rel, qualname) -> (module, class name or None, node or None)
        self.hits = set()   # (rel, line, function, receiver, name)
        thumbs = CLONE / "variety" / "core" / "thumbs.py"
        self.listers = set()
        if thumbs.is_file():
            tree = ast.parse(thumbs.read_text(encoding="utf-8"), filename=str(thumbs))
            self.listers = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}

    # ---- classes ---------------------------------------------------------------------------

    def resolve_class(self, module, name):
        if name in module.classes:
            return module, name
        entry = module.imports.get(name)
        if entry and entry[0] == "from" and entry[1] in self.by_dotted:
            other = self.by_dotted[entry[1]]
            if entry[2] in other.classes:
                return other, entry[2]
        return None

    def bases(self, module, cls):
        found = []
        for base in module.classes[cls].bases:
            if isinstance(base, ast.Name):
                resolved = self.resolve_class(module, base.id)
                if resolved:
                    found.append(resolved)
        return found

    def find_method(self, module, cls, name, seen=None):
        seen = seen or set()
        if (module.rel, cls) in seen:
            return None
        seen.add((module.rel, cls))
        if name in module.methods(cls):
            return module, cls
        for base_module, base in self.bases(module, cls):
            found = self.find_method(base_module, base, name, seen)
            if found:
                return found
        return None

    def subclasses(self, module, cls):
        found, grew = [], True
        known = {(module.rel, cls)}
        while grew:
            grew = False
            for m in self.modules:
                for name in m.classes:
                    if (m.rel, name) in known:
                        continue
                    if any((bm.rel, b) in known for bm, b in self.bases(m, name)):
                        known.add((m.rel, name))
                        found.append((m, name))
                        grew = True
        return found

    def thread_class(self, module, cls, seen=None):
        """True when the class, or an in-tree base of it, names a `THREAD_BASES` base."""
        seen = seen or set()
        if (module.rel, cls) in seen:
            return False
        seen.add((module.rel, cls))
        if {_last(b) for b in module.classes[cls].bases} & set(THREAD_BASES):
            return True
        return any(self.thread_class(bm, b, seen) for bm, b in self.bases(module, cls))

    def job_call(self, expr, module):
        """(vii) True when `expr` is a call of a class under ROOT that is a thread class."""
        if not (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name)):
            return False
        resolved = self.resolve_class(module, expr.func.id)
        return bool(resolved) and self.thread_class(*resolved)

    def attribute_classes(self, module):
        """(iii) The classes a `self.<attribute>` of `module` may hold: its own, and each
        class it binds by `from <module under ROOT> import <Class>`."""
        found = [(module, name) for name in module.classes]
        for entry in module.imports.values():
            if entry[0] == "from" and entry[1] in self.by_dotted:
                other = self.by_dotted[entry[1]]
                if entry[2] in other.classes and (other, entry[2]) not in found:
                    found.append((other, entry[2]))
        return found

    def imported_function(self, module, expr):
        """(v) (module, name) of the function of another module under ROOT that `expr`
        names: a name bound by `from <module> import <name>`, or `<alias>.<name>` with
        `<alias>` bound to a module. None otherwise."""
        if isinstance(expr, ast.Name):
            entry = module.imports.get(expr.id)
            if entry and entry[0] == "from":
                other = self.by_dotted.get(entry[1])
                if other is not None and entry[2] in other.functions:
                    return other, entry[2]
        elif isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            other = self.by_dotted.get(module.dotted_of(expr.value.id))
            if other is not None and expr.attr in other.functions:
                return other, expr.attr
        return None

    @staticmethod
    def entry_name(node):
        """(vi) (receiver text, name) when `node` is a thread entry name, else None."""
        if isinstance(node, (ast.Name, ast.Attribute)):
            if _last(node) in ENTRY_NAMES:
                return "", _last(node)
            if isinstance(node, ast.Attribute) and node.attr == "create" \
                    and _last(node.value) == "QRunnable":
                return "QRunnable", "create"
        elif isinstance(node, ast.Call) and _last(node.func) == "submit":
            return "", "submit"
        return None

    # ---- workers ---------------------------------------------------------------------------

    def add(self, module, cls, node, qual, queue):
        key = (module.rel, qual)
        if key in self.workers:
            return
        self.workers[key] = (module, cls, node)
        queue.append(key)

    def add_method(self, module, cls, name, queue):
        found = self.find_method(module, cls, name)
        if found:
            fm, fc = found
            self.add(fm, fc, fm.methods(fc)[name], "%s.%s" % (fc, name), queue)
        for sm, sc in self.subclasses(module, cls):
            if name in sm.methods(sc):
                self.add(sm, sc, sm.methods(sc)[name], "%s.%s" % (sc, name), queue)
        return bool(found)

    def resolve_callable(self, expr, module, cls, func, qual, queue):
        if isinstance(expr, ast.Lambda):
            self.add(module, cls, expr, "%s.<lambda>" % qual, queue)
            return True
        if (isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name)
                and expr.value.id == "self" and cls):
            return self.add_method(module, cls, expr.attr, queue)
        if isinstance(expr, ast.Name):
            if func is not None:
                for node in ast.walk(func):
                    if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and node is not func and node.name == expr.id):
                        self.add(module, cls, node, "%s.%s" % (qual, expr.id), queue)
                        return True
            if expr.id in module.functions:
                self.add(module, None, module.functions[expr.id], expr.id, queue)
                return True
        found = self.imported_function(module, expr)
        if found:
            self.add(found[0], None, found[0].functions[found[1]], found[1], queue)
            return True
        return False

    def lister(self, expr, module):
        """The `variety/core/thumbs.py` function `expr` names, or None."""
        if (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute)
                and expr.func.attr == "partial" and isinstance(expr.func.value, ast.Name)
                and module.dotted_of(expr.func.value.id) == "functools" and expr.args):
            expr = expr.args[0]
        if (isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name)
                and module.dotted_of(expr.value.id) == CORE_THUMBS
                and expr.attr in self.listers):
            return expr.attr
        return None

    def scopes(self, module):
        """(class name or None, function node or None, qualname, node) for every node."""
        def visit(node, cls, func, qual):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.ClassDef):
                    yield from visit(child, child.name, None, child.name)
                elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    inner = "%s.%s" % (qual, child.name) if qual else child.name
                    yield cls, child, inner, child
                    yield from visit(child, cls, child, inner)
                else:
                    yield cls, func, qual, child
                    yield from visit(child, cls, func, qual)
        yield from visit(module.tree, None, None, "")

    def discover(self):
        queue = []
        for module in self.modules:
            for cls, node in module.classes.items():
                if {_last(b) for b in node.bases} & set(THREAD_BASES):
                    if "run" in module.methods(cls):
                        self.add(module, cls, module.methods(cls)["run"], cls + ".run", queue)
            for cls, func, qual, node in self.scopes(module):
                if isinstance(node, ast.Assert):
                    self.hits.add((module.rel, node.lineno, qual or "<module>", "", "assert"))
                where = qual or "<module>"
                entry = self.entry_name(node)
                if entry:
                    self.hits.add((module.rel, node.lineno, where, entry[0], entry[1]))
                if not isinstance(node, ast.Call):
                    continue
                name = _last(node.func)
                if name == "Thread":
                    target = [k.value for k in node.keywords if k.arg == "target"]
                    target = target or node.args[1:2]
                    if target and not self.resolve_callable(target[0], module, cls, func,
                                                            where, queue):
                        self.hits.add((module.rel, node.lineno, where, "", "target"))
                elif name == "start" and isinstance(node.func, ast.Attribute) and node.args:
                    if not self.resolve_callable(node.args[0], module, cls, func, where, queue) \
                            and not self.job_call(node.args[0], module):
                        self.hits.add((module.rel, node.lineno, where,
                                       ast.unparse(node.func.value), "start"))
                elif name == "list" and isinstance(node.func, ast.Attribute):
                    self.list_call(node, module, func, where)
        while queue:
            module, cls, node = self.workers[queue.pop()]
            if node is None:
                continue
            for call in self.body_nodes(node):
                if not isinstance(call, ast.Call):
                    continue
                f = call.func
                if isinstance(f, ast.Name) and f.id in module.functions:
                    self.add(module, None, module.functions[f.id], f.id, queue)
                elif self.imported_function(module, f):
                    om, name = self.imported_function(module, f)
                    self.add(om, None, om.functions[name], name, queue)
                elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) \
                        and f.value.id == "self" and cls:
                    self.add_method(module, cls, f.attr, queue)
                elif (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute)
                      and isinstance(f.value.value, ast.Name) and f.value.value.id == "self"):
                    for om, other in self.attribute_classes(module):
                        if f.attr in om.methods(other):
                            self.add(om, other, om.methods(other)[f.attr],
                                     "%s.%s" % (other, f.attr), queue)

    def list_call(self, node, module, func, where):
        first = node.args[0] if node.args else None
        if (module.rel, where) in FORWARDERS and isinstance(first, ast.Name) and func is not None \
                and first.id in [a.arg for a in func.args.args]:
            return
        name = self.lister(first, module) if first is not None else None
        if name is None:
            self.hits.add((module.rel, node.lineno, where, ast.unparse(node.func.value), "list"))
        else:
            self.workers.setdefault(("variety/core/thumbs.py", name), (None, None, None))

    # ---- hits ------------------------------------------------------------------------------

    @staticmethod
    def body_nodes(func):
        """Every node of a worker's body; nested `def` and `lambda` bodies left out."""
        stack = [func.body] if isinstance(func, ast.Lambda) else list(func.body)
        while stack:
            node = stack.pop()
            yield node
            for child in ast.iter_child_nodes(node):
                if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda,
                                          ast.ClassDef)):
                    stack.append(child)

    def builder_allowed(self, value, module, local):
        """True when `value` is a call that builds an allowed object."""
        if not isinstance(value, ast.Call):
            return False
        f = value.func
        if isinstance(f, ast.Name):
            return (f.id in ALLOWED_BUILDERS or hasattr(builtins, f.id)
                    or (f.id not in local and _stdlib(module.dotted_of(f.id))))
        root = _root_name(f)
        return root is not None and self.name_allowed(root, module, local)

    def name_allowed(self, name, module, local):
        if name in local:
            return local[name]
        if name in module.assigned:
            return self.builder_allowed(module.assigned[name], module, {})
        return _stdlib(module.dotted_of(name)) or name in ALLOWED_BUILDERS

    def check(self, key, names):
        module, _cls, func = self.workers[key]
        if func is None:
            return
        rel, qual = key
        args = func.args
        local = {a.arg: False for a in args.posonlyargs + args.args + args.kwonlyargs}
        for extra in (args.vararg, args.kwarg):
            if extra:
                local[extra.arg] = False
        nodes = list(self.body_nodes(func))
        for _pass in range(3):   # an allowed local may be built from a later-listed one
            for node in nodes:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                        and isinstance(node.targets[0], ast.Name):
                    local[node.targets[0].id] = self.builder_allowed(node.value, module, local)
                elif isinstance(node, (ast.Assign, ast.For, ast.With, ast.ExceptHandler)):
                    for target in ast.walk(node):
                        if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store):
                            local.setdefault(target.id, False)
                    if isinstance(node, ast.ExceptHandler) and node.name:
                        local.setdefault(node.name, False)

        def visit(node, guarded):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda,
                                 ast.ClassDef)):
                return
            if isinstance(node, ast.Try):
                catches = any(h.type is not None and "SchedulerStopped" in
                              {_last(n) for n in ast.walk(h.type)} for h in node.handlers)
                for child in node.body:
                    visit(child, guarded or catches)
                for child in node.handlers + node.orelse + node.finalbody:
                    visit(child, guarded)
                return
            if isinstance(node, ast.Assert):
                self.hits.add((rel, node.lineno, qual, "", "assert"))
            elif isinstance(node, (ast.Name, ast.Attribute)) and _last(node) in HAND_OFF_NAMES:
                self.hits.add((rel, node.lineno, qual, "", _last(node)))
            elif isinstance(node, ast.Call):
                name = _last(node.func)
                if name in ("emit", "invokeMethod"):
                    self.hits.add((rel, node.lineno, qual, "", name))
                elif name == "call_soon":
                    if not guarded:
                        self.hits.add((rel, node.lineno, qual, "", "call_soon"))
                elif isinstance(node.func, ast.Attribute) and name in names:
                    root = _root_name(node.func.value)
                    if root is not None and not self.name_allowed(root, module, local):
                        self.hits.add((rel, node.lineno, qual, ast.unparse(node.func.value),
                                       name))
            for child in ast.iter_child_nodes(node):
                visit(child, guarded)

        for node in ([func.body] if isinstance(func, ast.Lambda) else func.body):
            visit(node, False)

    def run(self, names):
        self.discover()
        for key in sorted(self.workers):
            self.check(key, names)
        return sorted(self.workers), sorted(self.hits)


def main(argv):
    root = Path(argv[0]) if argv else CLONE / "variety" / "qt"
    if not root.exists():
        print("no such file or folder: %s" % root, file=sys.stderr)
        return 2
    names = gui_names()
    workers, hits = Audit(root).run(names)
    bad = 0
    for rel, line, function, receiver, name in hits:
        text = "%s:%d: %s: %s" % (rel, line, function,
                                  "%s.%s" % (receiver, name) if receiver else name)
        reason = ALLOW.get((function, receiver, name))
        if reason:
            print("allowed: %s (%s)" % (text, reason))
        else:
            print(text)
            bad += 1
    for rel, function in workers:
        print("worker: %s: %s" % (rel, function))
    print("gui names: %d" % len(names))
    print("workers: %d" % len(workers))
    print("hits: %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
