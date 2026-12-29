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

"""Glade manifest generator: every widget id of the live `.ui` files and its handlers.

Usage, from the clone: `py scripts\\qt\\glade_manifest.py [--check] [--manifest PATH] [--hand PATH]`

Reads the seven live `.ui` files of `variety/data/ui/` (`FILES`; `AddFlickrDialog.ui` has no
live class and is not read), `variety/PreferencesVarietyDialog.py` and the hand file
`tests/qt/glade_manifest_hand.json`; writes `tests/qt/glade_manifest.json`. The output is
deterministic: files in the order of `FILES`, entries in document order, one entry a line.
`--check` regenerates in memory, compares the parsed documents (line endings and indentation
aside), writes nothing and exits 0 when they are equal, else 1 with the first differing id on
stdout. Exit 2: an input the generator cannot use (a message on stderr).

Manifest: `{"files", "entries", "sensitivity", "visibility"}`.
- One entry per `<object>` with an id: `file`, `line` (of the start tag), `id`, `class`,
  `tab` (`{"index", "id"}` of the notebook page that holds the object, the page included;
  null outside the notebook), `tab_label` (true for the 11 objects under `<child type="tab">`
  of the notebook: Qt draws their text in the `QTabBar` and has no widget for one), `label`
  (the translatable `label` property, else the translatable `title`, else null), `tooltip`
  (`tooltip-text` or `tooltip-markup`, else null), `has_tooltip_only` (`has-tooltip` True and
  no tooltip text) and `handlers`, a list of `{"signal", "handler", "source"}`: `source`
  `"ui"` for a `<signal>` element; `"name"` for a method `on_<id>_<signal>` of the dialog
  class or a base class, which `variety_lib/Builder.py:265-299` (`auto_connect_by_name`)
  connects when the widget's class has that signal (`BY_NAME_SIGNALS`) and the `.ui` file
  does not already make the same connection. Property names are read with `_` as `-`.
- `sensitivity`: one entry per `set_sensitive` call of `PreferencesVarietyDialog.py`, by AST:
  `line` and `expression` (the argument, unparsed) from the source; `id`, `kind`,
  `controllers` and `cases` from the hand file's entry for that line. A line with no hand
  entry, a hand entry with no call, or a hand `id` that differs from the `self.ui.<id>`
  receiver of the call is an error (exit 2). `cases` gives the dependent's state once the
  handler that holds the call has returned, for every combination of the controllers'
  states.
- `visibility`: one entry per `set_visible` call: `line`, `id` (the `self.ui.<id>` receiver,
  else the hand file's `visibility` entry for the line) and `expression`.

Hand file: `rows` (the widgets built in Python, the two `GtkAboutDialog` built-ins and the
16 objects without an id), `excluded_sites`, `sensitivity`, `visibility`. The generator
checks what it can (exit 2): every row id is unique and no generated id; a row with `parent`
(a Preferences entry) carries the tab of that entry; the rows with `no_id` true and the
`<object>` elements without an id are the same set by file, line, class and tab.
"""

import argparse
import ast
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
if str(CLONE) not in sys.path:
    sys.path.insert(0, str(CLONE))

from tests._harness import upstream_text  # noqa: E402

UI = CLONE / "variety" / "data" / "ui"
MANIFEST = CLONE / "tests" / "qt" / "glade_manifest.json"
HAND = CLONE / "tests" / "qt" / "glade_manifest_hand.json"
# The GTK sources (`PREFS`, `HANDLER_MODULES`) are read through `upstream_text`:
# `git show characterization-dr2:<path>`. They are no longer in the working tree.
PREFS = "variety/PreferencesVarietyDialog.py"
PREFS_UI = "PreferencesVarietyDialog.ui"
FILES = ["AboutVarietyDialog.ui", "WelcomeDialog.ui", "PrivacyNoticeDialog.ui",
         "AddConfigurableDialog.ui", "AddWallhavenDialog.ui", "EditFavoriteOperationsDialog.ui",
         PREFS_UI]
# the dialog class of each file and its base classes inside the clone
HANDLER_MODULES = {
    "AboutVarietyDialog.ui": ["variety/AboutVarietyDialog.py", "variety_lib/AboutDialog.py"],
    "WelcomeDialog.ui": ["variety/WelcomeDialog.py"],
    "PrivacyNoticeDialog.ui": ["variety/PrivacyNoticeDialog.py"],
    "AddConfigurableDialog.ui": ["variety/AddConfigurableDialog.py",
                                 "variety/AbstractAddByQueryDialog.py"],
    "AddWallhavenDialog.ui": ["variety/AddWallhavenDialog.py", "variety/AddConfigurableDialog.py",
                              "variety/AbstractAddByQueryDialog.py"],
    "EditFavoriteOperationsDialog.ui": ["variety/EditFavoriteOperationsDialog.py"],
    PREFS_UI: ["variety/PreferencesVarietyDialog.py", "variety_lib/PreferencesDialog.py"],
}
# GTK 3 signals a by-name handler can bind, per class of the seven files (`GtkSwitch` has no
# `toggled`; `on_internet_enabled_toggled` is bound by its `<signal>` element alone)
BY_NAME_SIGNALS = {
    "GtkButton": ("clicked",), "GtkLinkButton": ("clicked",), "GtkCheckButton": ("clicked",
                                                                                  "toggled"),
    "GtkColorButton": ("clicked", "color-set"), "GtkFontButton": ("clicked", "font-set"),
    "GtkComboBox": ("changed",), "GtkComboBoxText": ("changed",), "GtkEntry": ("activate",
                                                                               "changed"),
    "GtkSpinButton": ("activate", "changed", "value-changed"),
    "GtkScale": ("value-changed",), "GtkAdjustment": ("changed", "value-changed"),
    "GtkTreeSelection": ("changed",), "GtkTextBuffer": ("changed",),
    "GtkTreeView": ("row-activated",), "GtkSwitch": ("state-set",),
}
LINE = "_line"


class Unusable(Exception):
    """An input the generator cannot use."""


class _Lines(ET.TreeBuilder):
    """Records on each element the line of its start tag (the file is fed a line at a time)."""

    line = 0

    def start(self, tag, attrs):
        element = super().start(tag, attrs)
        element.set(LINE, str(self.line))
        return element


def parse(path):
    builder = _Lines()
    parser = ET.XMLParser(target=builder)
    with open(path, "rb") as f:
        for number, line in enumerate(f, 1):
            builder.line = number
            parser.feed(line)
    return parser.close()


def _properties(obj):
    return {p.get("name").replace("_", "-"): p for p in obj.findall("property")}


def _text(prop, translatable=False):
    if prop is None or (translatable and prop.get("translatable") != "yes"):
        return None
    return prop.text or ""


def _handler_names(file):
    names = set()
    for module in HANDLER_MODULES[file]:
        tree = ast.parse(upstream_text.text(module))
        names |= {n.name for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name.startswith("on_")}
    return names


def _entry(file, obj, tab, tab_label, methods):
    props = _properties(obj)
    tooltip = _text(props.get("tooltip-text"))
    if tooltip is None:
        tooltip = _text(props.get("tooltip-markup"))
    label = _text(props.get("label"), translatable=True)
    if label is None:
        label = _text(props.get("title"), translatable=True)
    handlers = [{"signal": s.get("name"), "handler": s.get("handler"), "source": "ui"}
                for s in obj.findall("signal")]
    for signal in BY_NAME_SIGNALS.get(obj.get("class"), ()):
        name = "on_%s_%s" % (obj.get("id"), signal.replace("-", "_"))
        made = {"signal": signal, "handler": name, "source": "ui"}
        if name in methods and made not in handlers:
            handlers.append({"signal": signal, "handler": name, "source": "name"})
    return {"file": file, "line": int(obj.get(LINE)), "id": obj.get("id"),
            "class": obj.get("class"), "tab": tab, "tab_label": tab_label, "label": label,
            "tooltip": tooltip or None,
            "has_tooltip_only": _text(props.get("has-tooltip")) == "True" and not tooltip,
            "handlers": handlers}


def _walk(file, element, tab, methods, out, tab_label=False):
    """Document order. Inside the notebook each page is its own tab and the object under a
    `<child type="tab">` carries the tab of the page before it. An object without an id goes
    to `out` as a `(file, line, class, tab)` tuple."""
    for child in element:
        if child.tag != "object":
            _walk(file, child, tab, methods, out)
            continue
        if child.get("id"):
            out.append(_entry(file, child, tab, tab_label, methods))
        else:
            out.append((file, int(child.get(LINE)), child.get("class"), tab))
        if child.get("class") != "GtkNotebook":
            _walk(file, child, tab, methods, out)
            continue
        index, page_tab = -1, None
        for part in child:
            if part.tag != "child":
                continue
            page = part.find("object")
            if part.get("type") == "tab":
                _walk(file, part, page_tab, methods, out, tab_label=True)
            elif page is not None:
                index += 1
                page_tab = {"index": index, "id": page.get("id")}
                _walk(file, part, page_tab, methods, out)


def entries():
    """`(entries, objects without an id)` of the seven files."""
    out = []
    for file in FILES:
        _walk(file, parse(UI / file), None, _handler_names(file), out)
    return [e for e in out if isinstance(e, dict)], [e for e in out if isinstance(e, tuple)]


def _calls(name):
    """`(line, receiver, argument)` of the `.<name>(` calls of the Preferences module."""
    tree = ast.parse(upstream_text.text(PREFS))
    found = [(n.lineno, ast.unparse(n.func.value), ast.unparse(n.args[0]) if n.args else "")
             for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == name]
    return sorted(found)


def _ui_id(receiver):
    return receiver[len("self.ui."):] if receiver.startswith("self.ui.") else None


def sensitivity(hand):
    by_line = {s["line"]: s for s in hand.get("sensitivity", [])}
    calls = _calls("set_sensitive")
    unknown = sorted(set(by_line) - {line for line, _r, _a in calls})
    if unknown:
        raise Unusable("hand sensitivity entries with no set_sensitive call: %r" % unknown)
    out = []
    for line, receiver, argument in calls:
        if line not in by_line:
            raise Unusable("set_sensitive at line %d has no hand sensitivity entry" % line)
        row = by_line[line]
        if _ui_id(receiver) not in (None, row["id"]):
            raise Unusable("line %d: hand id %r, the call writes %s" % (line, row["id"],
                                                                        receiver))
        out.append({"line": line, "id": row["id"], "kind": row["kind"],
                    "controllers": row["controllers"], "cases": row["cases"],
                    "expression": argument})
    return out


def visibility(hand):
    by_line = {v["line"]: v["id"] for v in hand.get("visibility", [])}
    out = []
    for line, receiver, argument in _calls("set_visible"):
        widget = _ui_id(receiver) or by_line.get(line)
        if not widget:
            raise Unusable("set_visible at line %d (%s) has no hand visibility entry"
                           % (line, receiver))
        out.append({"line": line, "id": widget, "expression": argument})
    return out


def check_hand(hand, made, anonymous):
    """The hand rows against the generated entries and the objects without an id."""
    generated = {e["id"] for e in made}
    prefs = {e["id"]: e for e in made if e["file"] == PREFS_UI}
    seen = set()
    for row in hand["rows"]:
        if row["id"] in seen or row["id"] in generated:
            raise Unusable("hand id %r is used twice or is a generated id" % row["id"])
        seen.add(row["id"])
        parent = row.get("parent")
        if parent is not None and (parent not in prefs or prefs[parent]["tab"] != row["tab"]):
            raise Unusable("hand row %r: tab %r is not the tab of parent %r"
                           % (row["id"], row["tab"], parent))
    listed = sorted((row["source"], row["class"], json.dumps(row["tab"], sort_keys=True))
                    for row in hand["rows"] if row.get("no_id"))
    found = sorted(("variety/data/ui/%s:%d" % (file, line), cls, json.dumps(tab, sort_keys=True))
                   for file, line, cls, tab in anonymous)
    if listed != found:
        raise Unusable("hand rows with no_id and the objects without an id differ: %r"
                       % sorted(set(listed) ^ set(found)))


def generate(hand_path=HAND):
    hand = json.loads(Path(hand_path).read_text(encoding="utf-8"))
    made, anonymous = entries()
    check_hand(hand, made, anonymous)
    return {"files": list(FILES), "entries": made, "sensitivity": sensitivity(hand),
            "visibility": visibility(hand)}


def dumps(document):
    """One entry a line."""
    def block(name, last=False):
        rows = ",\n".join(json.dumps(row, ensure_ascii=False) for row in document[name])
        return '"%s": [\n%s\n]%s\n' % (name, rows, "" if last else ",")

    return ('{\n"files": %s,\n' % json.dumps(document["files"])
            + block("entries") + block("sensitivity") + block("visibility", last=True) + "}\n")


def first_difference(made, committed):
    """The id (or list name and line) of the first place where the two documents differ."""
    for name, key in (("entries", "id"), ("sensitivity", "line"), ("visibility", "line")):
        ours, theirs = made[name], committed.get(name, [])
        for a, b in zip(ours, theirs):
            if a != b:
                return "%s %s" % (name, a[key]) if key == "line" else "%s (%s)" % (a[key],
                                                                                   a["file"])
        if len(ours) != len(theirs):
            extra = (ours + theirs)[min(len(ours), len(theirs))]
            return "%s %s" % (name, extra.get(key))
    return "files"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="compare with the manifest file; write nothing")
    parser.add_argument("--manifest", default=str(MANIFEST))
    parser.add_argument("--hand", default=str(HAND))
    args = parser.parse_args(argv)
    try:
        made = generate(args.hand)
    except (Unusable, OSError, KeyError, ValueError) as e:
        print("glade_manifest: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 2
    if not args.check:
        Path(args.manifest).write_text(dumps(made), encoding="utf-8")
        print("glade_manifest: wrote %s (%d entries, %d sensitivity, %d visibility)"
              % (args.manifest, len(made["entries"]), len(made["sensitivity"]),
                 len(made["visibility"])))
        return 0
    try:
        committed = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("glade_manifest: cannot read %s: %s" % (args.manifest, e))
        return 1
    if made == committed:
        print("glade_manifest: %s is current (%d entries)" % (args.manifest,
                                                              len(made["entries"])))
        return 0
    print("glade_manifest: %s is stale; first difference at %s"
          % (args.manifest, first_difference(made, committed)))
    return 1


if __name__ == "__main__":
    sys.exit(main())
