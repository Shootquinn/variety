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

"""GM-01..GM-05, GW-01: the Glade manifest, its hand file and the waiver file.

Interface:
- `py scripts\\qt\\glade_manifest.py [--check] [--manifest PATH] [--hand PATH]` reads the seven
  live `.ui` files of `variety/data/ui/` (`FILES`; `AddFlickrDialog.ui` is not read) and the
  hand file `tests/qt/glade_manifest_hand.json`, and writes `tests/qt/glade_manifest.json`.
  `--check` regenerates in memory, compares with the file at `--manifest` and exits 0 when
  equal, else 1 with the first differing id on stdout.
- `tests/qt/glade_manifest.json`: `{"files": [7 names], "entries": [...], "sensitivity":
  [...], "visibility": [...]}`. One entry per object with an id: `file`, `line`, `id`,
  `class`, `tab` (`{"index": n, "id": page id}`, null outside the notebook; a page is its own
  tab), `handlers` (a list of `{"signal", "handler", "source"}`; `source` is `"ui"` for a
  `<signal>` element and `"name"` for a method `on_<id>_<signal>` of the dialog class, which
  `variety_lib/Builder.py:265-299` connects by name), `label`, `tooltip` (text or markup, null
  without one), `has_tooltip_only`, `tab_label` (true for the 11 objects under
  `<child type="tab">` of the notebook).
- `sensitivity`: one entry per live `set_sensitive` call of `PreferencesVarietyDialog.py`:
  `line`, `id` (the dependent), `kind` (`widget`, `menu_item`, `folder_chooser`),
  `controllers` (`{controller id: [its states]}`, at least one id that is a manifest or hand
  id), `cases` (a list of `{"when": {controller id: state}, "enabled": bool}` that holds every
  combination of the controllers' states once) and `expression` (the upstream argument).
  `visibility`: one entry per `set_visible` call: `line`, `id`, `expression`.
- `tests/qt/glade_manifest_hand.json`: `{"rows": [...], "excluded_sites": [...],
  "sensitivity": [...]}`. A row: `id`, `kind` (`single` or `repeated`), `class`, `tab`,
  `source` (`<path from the clone>:<line>` or `:<first>-<last>`) and `symbol`, a text the
  source file holds inside those lines; a `repeated` row also carries `pattern` (with
  `<name>`) and `count_source`. `excluded_sites`: `{"site": "<path>:<line>", "reason"}`.
- `tests/qt/glade_waivers.csv`: columns `Glade id,reason,clause,approver,sub-task`. An id
  is a manifest id, a hand id, an `id` of `tests/qt/indicator_menu_spec.json` (the tray menu)
  or `variety/qt/<file>:<line>:<call>`, the id of one finding of the boundary scans
  (`tests/core/test_qt_boundary.py` `waivable`; the one copy of the pattern is `WAIVER_ID`
  there).
"""

import ast
import csv
import itertools
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

from tests._harness import upstream_text
from tests.core import test_qt_boundary as boundary

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "qt" / "glade_manifest.py"
MANIFEST = CLONE / "tests" / "qt" / "glade_manifest.json"
HAND = CLONE / "tests" / "qt" / "glade_manifest_hand.json"
WAIVERS = CLONE / "tests" / "qt" / "glade_waivers.csv"
TRAY_SPEC = CLONE / "tests" / "qt" / "indicator_menu_spec.json"
UI = CLONE / "variety" / "data" / "ui"
QT = CLONE / "variety" / "qt"
PREFS_UI = "PreferencesVarietyDialog.ui"
# The GTK sources are read through `upstream_text`: the files of
# `tests/checks/gtk_removal_list.txt` are no longer in the tree.
PREFS = "variety/PreferencesVarietyDialog.py"
REMOVAL_LIST = CLONE / "tests" / "checks" / "gtk_removal_list.txt"
FILES = {"AboutVarietyDialog.ui": 3, "WelcomeDialog.ui": 10, "PrivacyNoticeDialog.ui": 10,
         "AddConfigurableDialog.ui": 14, "AddWallhavenDialog.ui": 17,
         "EditFavoriteOperationsDialog.ui": 13, PREFS_UI: 306}  # ids per file
PAGES = ["general_tab_box", "effects_box", "quotes_box", "clock_box", "slideshow_box",
         "fetch_box", "filtering_box", "customize_box", "tips_and_tricks_box", "changelog_box",
         "donate_box"]
TAB_LABELS = ["general_tab_label", "effects_tab_label", "quotes_label", "clock_label",
              "slideshow_box_label", "fetch_tab_label", "filtering_tab_label",
              "customize_tab_label", "tips_and_tricks_tab_label", "changelog_label",
              "donate_tab_label"]  # the objects under `<child type="tab">`, tabs 0-10
NO_ID = {"PrivacyNoticeDialog.ui": 4, "AddWallhavenDialog.ui": 4, PREFS_UI: 8}  # objects without an id
BY_NAME = ("AddConfigurableDialog.ui", "AddWallhavenDialog.ui",
           "EditFavoriteOperationsDialog.ui")  # `on_btn_ok_clicked`, `on_btn_cancel_clicked`
DIALOG_MODULES = ["AboutVarietyDialog.py", "WelcomeDialog.py", "PrivacyNoticeDialog.py",
                  "AddConfigurableDialog.py", "AddWallhavenDialog.py",
                  "EditFavoriteOperationsDialog.py", "AbstractAddByQueryDialog.py",
                  "FolderChooser.py", "PreferencesVarietyDialog.py"]
SITES = 21  # 17 call lines in `PreferencesVarietyDialog.py`, 4 in `FolderChooser.py`
SENSITIVE = [466, 504, 797, 805, 807, 816, 829, 832, 1167, 1168, 1171, 1174, 1179, 1182, 1183,
             1186, 1189, 1192, 1222, 1247, 1248, 1252, 1255]  # 23 live calls; `:1224` a comment
VISIBLE = [121, 313, 328, 1239, 1242, 1261, 1264, 1265, 1266, 1267, 1269, 1270, 1271]
KINDS = {466: "menu_item", 504: "menu_item", 1247: "folder_chooser"}
COLUMNS = ["Glade id", "reason", "clause", "approver", "sub-task"]
GET_ACTIVE = re.compile(r"^self\.ui\.(\w+)\.get_active\(\)$")
SOURCE = re.compile(r"^(.+):(\d+)(?:-(\d+))?$")


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=str(CLONE),
                          capture_output=True, text=True, timeout=60)


def _span(source):
    """`(path, first, last)` of a `source` or `site` text."""
    m = SOURCE.match(source)
    assert m, source
    return m.group(1).replace("\\", "/"), int(m.group(2)), int(m.group(3) or m.group(2))


def _source_text(path):
    """The text a hand row's `source` names: a file of the removal list from the tag
    (`upstream_text`), any other file from the tree."""
    if path in REMOVAL_LIST.read_text(encoding="utf-8").split():
        return upstream_text.text(path)
    return (CLONE / path).read_text(encoding="utf-8")


def _call_lines(path, name):
    """Lines of the `.<name>(` calls of an upstream module, by AST."""
    tree = ast.parse(upstream_text.text(path))
    return sorted(n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call)
                  and isinstance(n.func, ast.Attribute) and n.func.attr == name)


# ---- GM-01 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["check", "stale"])
def test_gm01_generator(case, tmp_path):
    """GM-01 [check] (zero) `--check` on the committed manifest → exit 0; [stale] (known-bad) a
    copy with the label of `continue_button` changed → exit 1 and the id in the output."""
    if case == "check":
        done = _run("--check")
        assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
        return
    manifest = _json(MANIFEST)
    entry = next(e for e in manifest["entries"] if e["id"] == "continue_button")
    entry["label"] = (entry["label"] or "") + " (stale)"
    copy = tmp_path / "glade_manifest.json"
    copy.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    done = _run("--check", "--manifest", str(copy))
    assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
    assert "continue_button" in done.stdout, done.stdout


# ---- GM-02, GM-03 -----------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["ids", "tabs", "signals", "tooltips"])
def test_gm02_counts(case):
    """GM-02 [ids] ids per file 3, 10, 10, 14, 17, 13, 306 (373), no id twice in a file, every
    entry with a line and a class; [tabs] the 11 pages in order, each its own tab;
    `status_message` has tab null, `filters_grid` tab 1; the 11 tab labels carry `tab_label`
    true with tabs 0-10 in order and no other entry carries it; [signals] 87
    `<signal>` handlers with
    28 handler names in Preferences, 1 in the six dialogs (`reset`), `on_btn_ok_clicked` and
    `on_btn_cancel_clicked` by name in the two add dialogs and Edit Favorite Operations;
    [tooltips] Preferences: 11 entries with tooltip text, 8 with `has_tooltip_only`, each a
    `GtkLinkButton`; the six small dialogs: 1 entry with tooltip text, in
    `PrivacyNoticeDialog.ui`."""
    entries = _json(MANIFEST)["entries"]
    prefs = [e for e in entries if e["file"] == PREFS_UI]
    by_id = {e["id"]: e for e in prefs}
    if case == "ids":
        assert Counter(e["file"] for e in entries) == FILES, Counter(e["file"] for e in entries)
        assert len({(e["file"], e["id"]) for e in entries}) == len(entries) == 373
        assert all(isinstance(e["line"], int) and e["line"] > 0 and e["class"] for e in entries)
    elif case == "tabs":
        pages = sorted({(e["tab"]["index"], e["tab"]["id"]) for e in prefs if e["tab"]})
        assert pages == list(enumerate(PAGES)), pages
        assert [by_id[p]["tab"] for p in PAGES] == [{"index": i, "id": p}
                                                    for i, p in enumerate(PAGES)]
        assert by_id["status_message"]["tab"] is None
        assert by_id["notebook"]["tab"] is None
        assert by_id["filters_grid"]["tab"] == {"index": 1, "id": "effects_box"}
        assert all(e["tab"] is None for e in entries if e["file"] != PREFS_UI)
        labels = [(e["file"], e["id"], e["class"], e["tab"]) for e in entries
                  if e.get("tab_label")]
        assert labels == [(PREFS_UI, name, "GtkLabel", {"index": i, "id": PAGES[i]})
                          for i, name in enumerate(TAB_LABELS)], labels
        assert {e.get("tab_label") for e in entries} <= {True, False, None}
    elif case == "signals":
        ui = [(e["file"], e["id"], h) for e in entries for h in e["handlers"]
              if h["source"] == "ui"]
        in_prefs = [h for file, _id, h in ui if file == PREFS_UI]
        assert len(in_prefs) == 87 and len({h["handler"] for h in in_prefs}) == 28, \
            (len(in_prefs), len({h["handler"] for h in in_prefs}))
        others = [(file, i, h["signal"], h["handler"]) for file, i, h in ui if file != PREFS_UI]
        assert others == [("EditFavoriteOperationsDialog.ui", "reset", "clicked",
                           "on_reset_clicked")], others
        named = {(e["file"], e["id"], h["signal"], h["handler"]) for e in entries
                 for h in e["handlers"] if h["source"] == "name"}
        want = {(f, "btn_%s" % b, "clicked", "on_btn_%s_clicked" % b)
                for f in BY_NAME for b in ("ok", "cancel")}
        assert want <= named, sorted(want - named)
    else:
        text = [e["id"] for e in prefs if e["tooltip"]]
        only = [e for e in prefs if e["has_tooltip_only"]]
        assert len(text) == 11, text
        assert len(only) == 8 and {e["class"] for e in only} == {"GtkLinkButton"}, \
            [(e["id"], e["class"]) for e in only]
        assert not [e["id"] for e in only if e["tooltip"]]
        small = [(e["file"], e["id"]) for e in entries if e["file"] != PREFS_UI
                 and (e["tooltip"] or e["has_tooltip_only"])]
        assert len(small) == 1 and small[0][0] == "PrivacyNoticeDialog.ui", small


def test_gm03_add_flickr_absent():
    """GM-03 (zero): 0 entries with file `AddFlickrDialog.ui`; the manifest's input list is
    the seven live files."""
    manifest = _json(MANIFEST)
    assert sorted(manifest["files"]) == sorted(FILES), manifest["files"]
    assert not [e["id"] for e in manifest["entries"] if e["file"] == "AddFlickrDialog.ui"]


# ---- GM-04 ------------------------------------------------------------------------------------

def gtk_sites():
    """`<path>:<line>` of every `Gtk.<Class>(` and `FolderChooser(` call in the nine dialog
    modules, by AST."""
    sites = []
    for module in DIALOG_MODULES:
        rel = "variety/" + module
        tree = ast.parse(upstream_text.text(rel))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            gtk = (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                   and f.value.id == "Gtk" and f.attr[:1].isupper())
            if gtk or (isinstance(f, ast.Name) and f.id == "FolderChooser"):
                sites.append("%s:%d" % (rel, node.lineno))
    return sorted(set(sites))


def uncovered_sites(hand):
    """The sites of `gtk_sites()` outside every hand row's `source` span and outside
    `excluded_sites`."""
    spans = [_span(r["source"]) for r in hand["rows"]]
    spans += [_span(x["site"]) for x in hand["excluded_sites"]]
    out = []
    for site in gtk_sites():
        path, line, _last = _span(site)
        if not any(p == path and first <= line <= last for p, first, last in spans):
            out.append(site)
    return out


@pytest.mark.parametrize("case", ["rows", "sites"])
def test_gm04_hand_rows(case):
    """GM-04 [rows] every hand row has an id, a kind (`single`, or `repeated` with `pattern`
    and `count_source`), a class and a `source` whose file holds the row's `symbol` inside the
    cited lines; no hand id twice and none equal to a generated id; the rows hold the four
    `FolderChooser`s, the two `repeated` checkbox rows, the add and remove menus and, per
    `.ui` file, as many rows citing it as it holds `<object>` elements without an id, counted
    here by `xml.etree` (4 Privacy Notice, 4 Add Wallhaven, 8 Preferences, 0 in the other
    four), plus the About Close button and license label. [sites] every
    `Gtk.<Class>(` and `FolderChooser(` call of the nine dialog modules (exactly 21) lies in
    a hand row's span or in `excluded_sites`, each with a reason; control: the hand file
    without its first `FolderChooser` row → that site is named."""
    hand = _json(HAND)
    rows = hand["rows"]
    if case == "rows":
        generated = {e["id"] for e in _json(MANIFEST)["entries"]}
        ids = [r["id"] for r in rows]
        assert len(set(ids)) == len(ids), [i for i, n in Counter(ids).items() if n > 1]
        assert not generated & set(ids), sorted(generated & set(ids))
        bad = []
        for r in rows:
            path, first, last = _span(r["source"])
            lines = _source_text(path).splitlines()[first - 1:last]
            if r["kind"] not in ("single", "repeated") or not r["class"]:
                bad.append((r["id"], "kind or class"))
            if r["kind"] == "repeated" and not ("<name>" in r["pattern"] and r["count_source"]):
                bad.append((r["id"], "pattern or count_source"))
            if not r["symbol"] or not any(r["symbol"] in line for line in lines):
                bad.append((r["id"], "symbol %r not in %s" % (r["symbol"], r["source"])))
        assert bad == [], bad
        by_file = Counter(_span(r["source"])[0] for r in rows)
        choosers = [r for r in rows if r["symbol"] == "FolderChooser("]
        assert len(choosers) == 4, [r["id"] for r in choosers]
        assert len([r for r in rows if r["kind"] == "repeated"]) >= 3, ids
        no_id = {name: len([o for o in ET.parse(UI / name).getroot().iter("object")
                            if not o.get("id")]) for name in FILES}
        assert {name: n for name, n in no_id.items() if n} == NO_ID, no_id
        want = {"variety/data/ui/" + name: n + (2 if name == "AboutVarietyDialog.ui" else 0)
                for name, n in no_id.items()}
        cited = {rel: by_file[rel] for rel in want}
        assert cited == want, (cited, want)
        return
    sites = gtk_sites()
    assert len(sites) == SITES, sites
    assert all(x["reason"] for x in hand["excluded_sites"])
    assert uncovered_sites(hand) == []
    victim = next(r for r in rows if r["symbol"] == "FolderChooser(")
    path, first, last = _span(victim["source"])
    left = uncovered_sites(dict(hand, rows=[r for r in rows if r is not victim]))
    assert left and all(_span(s)[0] == path and first <= _span(s)[1] <= last for s in left), left


# ---- GM-05 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["sensitivity", "visibility"])
def test_gm05_state_lists(case):
    """GM-05 [sensitivity] the manifest list equals the AST's 23 live `set_sensitive` calls
    line for line (24 text hits; `:1224` is a comment); each entry has its kind, a dependent
    id and at least one controller id that resolve in the Preferences entries or the hand
    file, and cases that hold every combination of its controllers' states once. For the 15
    entries whose expression is `self.ui.<X>.get_active()` (`:816` and the 14 of
    `:1167`-`:1252`), `X` is a controller; where it is the only one, each case's `enabled`
    equals `when[X]`. [visibility] the list equals the AST's 13
    `set_visible` calls."""
    manifest = _json(MANIFEST)
    if case == "visibility":
        assert _call_lines(PREFS, "set_visible") == VISIBLE
        assert [v["line"] for v in manifest["visibility"]] == VISIBLE
        assert all(v["id"] and v["expression"] for v in manifest["visibility"])
        return
    source = upstream_text.text(PREFS).splitlines()
    hits = [n for n, line in enumerate(source, 1) if "set_sensitive(" in line]
    assert len(hits) == 24 and source[1223].lstrip().startswith("#"), hits
    assert _call_lines(PREFS, "set_sensitive") == SENSITIVE
    listed = manifest["sensitivity"]
    assert [s["line"] for s in listed] == SENSITIVE, [s["line"] for s in listed]
    known = {e["id"] for e in manifest["entries"] if e["file"] == PREFS_UI}
    known |= {r["id"] for r in _json(HAND)["rows"]}
    bad, direct = [], 0
    for s in listed:
        controllers = s["controllers"]
        if s["id"] not in known:
            bad.append((s["line"], "dependent %r does not resolve" % s["id"]))
        m = GET_ACTIVE.match(s["expression"] or "")
        if m:
            direct += 1
            if m.group(1) not in controllers:
                bad.append((s["line"], "%s is no controller" % m.group(1)))
            elif list(controllers) == [m.group(1)] and not all(
                    c["enabled"] is c["when"].get(m.group(1)) for c in s["cases"]):
                bad.append((s["line"], "enabled differs from %s" % m.group(1)))
        if s["kind"] != KINDS.get(s["line"], "widget"):
            bad.append((s["line"], "kind %r" % s["kind"]))
        if not s["id"] or not s["expression"]:
            bad.append((s["line"], "id or expression"))
        if not set(controllers) & known:
            bad.append((s["line"], "no controller resolves: %r" % sorted(controllers)))
        if any(len(states) < 2 for states in controllers.values()):
            bad.append((s["line"], "a controller with fewer than 2 states"))
        names = sorted(controllers)
        want = sorted(itertools.product(*[[json.dumps(v) for v in controllers[n]]
                                          for n in names]))
        got = sorted(tuple(json.dumps(c["when"].get(n)) for n in names) for c in s["cases"])
        if got != want or not all(isinstance(c["enabled"], bool) for c in s["cases"]):
            bad.append((s["line"], "cases %r, want %r" % (got, want)))
    assert bad == [], bad
    assert direct == 15, direct


# ---- GW-01 ------------------------------------------------------------------------------------

def waiver_rows(path=WAIVERS):
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def stale_code_rows(path=WAIVERS, root=QT):
    """The `variety/qt/<file>:<line>:<call>` ids of the waiver file that waive no finding of
    the boundary scans over `root` (QB-03, QB-04, QB-05)."""
    findings = boundary.waivable(root)
    out = []
    for row in waiver_rows(path)[1]:
        m = boundary.WAIVER_ID.match((row.get("Glade id") or "").strip())
        if m and (m.group(1), int(m.group(2)), m.group(3)) not in findings:
            out.append(row["Glade id"].strip())
    return out


@pytest.mark.parametrize("case", ["rows", "stale"])
def test_gw01_waiver_file(case, tmp_path):
    """GW-01 [rows] the header is the five columns; every row has all five fields; every id
    is a manifest id, a hand id, an `id` of the tray-menu spec
    (`tests/qt/indicator_menu_spec.json`; `scroll_tip` is one) or a
    `variety/qt/<file>:<line>:<call>` id (`boundary.WAIVER_ID`); `scroll_tip` is present.
    [stale] no code row of the committed file is stale; control: a copy with a row
    for `variety/qt/tray.py:1:resize`, a line that holds no such call → that id is named."""
    header, rows = waiver_rows()
    if case == "rows":
        assert header == COLUMNS, header
        assert all((row.get(c) or "").strip() for row in rows for c in COLUMNS), rows
        known = {e["id"] for e in _json(MANIFEST)["entries"]}
        known |= {r["id"] for r in _json(HAND)["rows"]}
        tray = {e["id"] for e in _json(TRAY_SPEC)["entries"] if e["id"]}
        assert "scroll_tip" in tray and "scroll_tip" not in known
        known |= tray
        ids = [row["Glade id"].strip() for row in rows]
        assert "scroll_tip" in ids, ids
        unresolved = [i for i in ids if i not in known and not boundary.WAIVER_ID.match(i)]
        assert unresolved == [], unresolved
        return
    assert stale_code_rows() == []
    copy = tmp_path / "glade_waivers.csv"
    copy.write_text(WAIVERS.read_text(encoding="utf-8").rstrip("\n")
                    + "\nvariety/qt/tray.py:1:resize,r,c,a,7.1c\n", encoding="utf-8")
    assert stale_code_rows(copy) == ["variety/qt/tray.py:1:resize"]
