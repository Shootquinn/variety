"""Survey script for variety/ clone. Read-only. Usage: py -3.14 -I survey.py <clone_root>"""
import ast
import os
import re
import subprocess
import sys

ROOT = sys.argv[1]
os.chdir(ROOT)
files = subprocess.check_output(["git", "ls-files", "*.py"], text=True).split()

UI_FILES = {
    "variety/AboutVarietyDialog.py", "variety/AddConfigurableDialog.py", "variety/AddWallhavenDialog.py",
    "variety/AbstractAddByQueryDialog.py", "variety/AddFlickrDialog.py", "variety/EditFavoriteOperationsDialog.py",
    "variety/FolderChooser.py", "variety/PreferencesVarietyDialog.py", "variety/PrivacyNoticeDialog.py",
    "variety/WelcomeDialog.py", "variety/ThumbsManager.py", "variety/ThumbsWindow.py", "variety/indicator.py",
    "variety/VarietyWindow.py",
}

def cat(f):
    if f.startswith("tests/"):
        return "tests"
    if f.startswith("variety/plugins/"):
        return "plugins"
    if f.startswith("variety_lib/"):
        return "ui" if f.endswith(("AboutDialog.py", "Builder.py", "PreferencesDialog.py")) else "core"
    if f in UI_FILES:
        return "ui"
    if f.startswith(("variety/", "jumble/")):
        return "core"
    return "other"

print("== LOC by category (physical lines, wc -l equivalent) ==")
tot = {}
per = {}
for f in files:
    n = sum(1 for _ in open(f, encoding="utf-8", errors="replace"))
    c = cat(f)
    tot[c] = tot.get(c, 0) + n
    per.setdefault(c, []).append((f, n))
for c in sorted(tot):
    print(f"{c}: {tot[c]} lines, {len(per[c])} files")
print("total:", sum(tot.values()))
for c in sorted(per):
    print(" ", c, ":", ", ".join(f"{os.path.basename(f)}={n}" for f, n in sorted(per[c])))

print("\n== gi/dbus/cairo import sites (AST) ==")
BAD = ("gi", "dbus", "cairo")
for f in files:
    try:
        tree = ast.parse(open(f, encoding="utf-8").read())
    except SyntaxError as e:
        print("SYNTAXERR", f, e)
        continue
    # map node -> depth (function nesting)
    def walk(node, in_func, in_try):
        for ch in ast.iter_child_nodes(node):
            func = in_func or isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef))
            tr = in_try or isinstance(ch, ast.Try)
            if isinstance(ch, (ast.Import, ast.ImportFrom)):
                mods = [a.name for a in ch.names] if isinstance(ch, ast.Import) else [ch.module or ""]
                for m in mods:
                    if m.split(".")[0] in BAD:
                        names = ",".join(a.name for a in ch.names) if isinstance(ch, ast.ImportFrom) else ""
                        kind = "deferred" if in_func else ("module-level(try)" if in_try else "module-level")
                        print(f"{f}:{ch.lineno}\t{kind}\t{m}\t{names}")
            walk(ch, func, tr)
    walk(tree, False, False)

print("\n== imports of variety.Util / VarietyWindow by file (transitive gi exposure) ==")
for f in files:
    s = open(f, encoding="utf-8").read()
    hits = [m for m in ("variety.Util", "variety.VarietyWindow", "variety.QuoteWriter", "variety.ThumbsManager", "from variety import") if m in s]
    if hits:
        print(f, hits)

print("\n== VarietyWindow method classification ==")
src = open("variety/VarietyWindow.py", encoding="utf-8").read()
lines = src.splitlines()
tree = ast.parse(src)
TK = re.compile(r"\b(Gtk|Gdk|GObject|Notify|Gio|GLib|GdkPixbuf|Pango)\.")
UIREF = re.compile(
    r"self\.(ind|thumbs_manager|preferences_dialog|about|dialogs|privacy_dialog|welcome_dialog|notification|gsettings)\b"
    r"|\b(PreferencesVarietyDialog|AboutVarietyDialog|WelcomeDialog|PrivacyNoticeDialog|ThumbsManager|indicator\.)"
    r"|\.set_sensitive\(|\.set_visible\(|\.set_label\(|\.set_active\(|\.get_active\(|\.set_text\(|\.show_all\(|\.present\(|\bholder\.|@on_gtk|\bon_gtk\b|self\.show_notification\(|Util\.add_mainloop_task|add_mainloop_task|webbrowser\.|xdg-open"
)
cls = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VarietyWindow"][0]
res = {"toolkit-free": [], "mixed": [], "ui-only": []}
for n in cls.body:
    if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        continue
    start = (n.decorator_list[0].lineno if n.decorator_list else n.lineno)
    body = lines[start - 1:n.end_lineno]
    code = [l for l in body[1:] if l.strip() and not l.strip().startswith("#")]
    hits = [l for l in body if TK.search(l) or UIREF.search(l)]
    nloc = n.end_lineno - start + 1
    if not hits:
        res["toolkit-free"].append((n.name, nloc))
    else:
        ratio = len(hits) / max(1, len(code))
        if ratio >= 0.5 or n.name.startswith("on_") and ratio >= 0.25:
            res["ui-only"].append((n.name, nloc))
        else:
            res["mixed"].append((n.name, nloc))
for k, v in res.items():
    print(f"{k}: {len(v)} methods, {sum(x[1] for x in v)} lines")
    print("   ", ", ".join(f"{a}({b})" for a, b in v))

print("\n== idle_add / timeout_add / threads_add_idle / add_mainloop_task / on_gtk ==")
for f in files:
    for i, l in enumerate(open(f, encoding="utf-8"), 1):
        if re.search(r"idle_add|timeout_add|threads_add_idle|source_remove", l):
            print(f"{f}:{i}: {l.strip()[:110]}")

print("\n== subprocess / os.system / xdg-open / webbrowser / os.startfile / Popen ==")
for f in files:
    for i, l in enumerate(open(f, encoding="utf-8"), 1):
        if re.search(r"subprocess\.|os\.system|os\.popen|xdg-open|webbrowser\.|show_uri|Popen", l):
            print(f"{f}:{i}: {l.strip()[:120]}")

print("\n== POSIX paths / XDG / ~ ==")
for f in files:
    if f.startswith("tests/"):
        pass
    for i, l in enumerate(open(f, encoding="utf-8"), 1):
        if re.search(r"""["'](/usr|/etc|/tmp|/home|/dev|/proc|/bin|/opt|/var)\b|~/|\.config|XDG_|expanduser|\.local/share|\.cache|os\.getuid|pwd\.|fcntl|os\.chmod|os\.symlink|os\.link\(|"/"|os\.sep|shlex""", l):
            print(f"{f}:{i}: {l.strip()[:120]}")
