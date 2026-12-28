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

"""Writes tests/qt/tray_expected_states.json, the expected tray menu per state.

The rules below are read from upstream: `variety/indicator.py` `create_menu` (I:<line>) and
`VarietyWindow.py` at 07dab4c `update_favorites_menuitems`, `update_indicator` (V:<line>).
Nothing here imports `variety.qt.tray`. States: `defaults`, `all_on` (the tray capture) and
`thumbs_history`: the values of `all_on` with the History
thumbnail window showing, so `history` is checked (V:839) and `selector` and `downloads` are
not (V:849, V:845); the state carries `thumbs_showing`. `thumbs_selector` and
`thumbs_downloads`: the same with the Wallpaper Selector and the Recent
Downloads window, each with its one entry checked.

Usage: py scripts\\qt\\tray_expected_states.py <clone> [--check]
`--check` writes nothing: exit 0 when the committed table equals the output (line endings
aside), else 1.
"""

import json
import os
import sys

clone = sys.argv[1]
spec = json.load(open(os.path.join(clone, "tests", "qt", "indicator_menu_spec.json"),
                      encoding="utf-8"))
OUT = os.path.join(clone, "tests", "qt", "tray_expected_states.json")
FILE_BASENAME = "capture-fixture.jpg"

BOOLS = ["auto_changed", "deleteable", "has_source", "origin_enabled", "can_prev",
         "can_fast_forward", "has_downloaders", "has_downloads", "has_image_url",
         "change_enabled", "quotes_visible", "quote_has_author", "quote_can_prev",
         "quotes_change_enabled", "quote_in_favorites", "quote_favorites_exist",
         "no_effects_visible", "no_effects_active"]
defaults = dict({b: False for b in BOOLS}, file=None, favs_op=None, origin_label=None,
                author_label=None, quote_source_name=None, icon="Light")
all_on = dict({b: True for b in BOOLS}, file="<temp profile>/" + FILE_BASENAME,
              favs_op="both", origin_label="View at Fixture Source",
              author_label="Author: Fixture Author", quote_source_name="Fixture Quotes",
              icon="Light")
all_on["auto_changed"] = False
all_on["quote_in_favorites"] = False

BUILT_DISABLED = {"show_origin": "I:81", "show_author": "I:86", "scroll_tip": "I:131"}
BUILT_CHECK = {"no_effects": "I:152", "history": "I:263", "selector": "I:269",
               "downloads": "I:277"}


def rows(s, showing=None):
    """`showing`: the thumbnail kind whose window shows (`thumbs_manager.is_showing`,
    `ThumbsManager.py:479-480`: one kind at most)."""
    out = []
    for e in spec["entries"]:
        i = e["id"]
        if i is None:
            continue
        line = "I:%d" % e["source"]
        r = {"id": i, "visible": True, "enabled": i not in BUILT_DISABLED,
             "checked": False if i in BUILT_CHECK else None, "label": e["label"]}
        src = {"visible": "I:312", "enabled": BUILT_DISABLED.get(i, line),
               "checked": BUILT_CHECK.get(i), "label": line}

        def put(key, value, cite):
            r[key] = value
            src[key] = cite

        file = s["file"]
        if i in ("prev", "prev_main"):
            put("enabled", s["can_prev"], "V:802" if i == "prev" else "V:804")
        elif i == "fast_forward":
            put("enabled", s["can_fast_forward"], "V:805")
        elif i == "file_label":
            put("visible", bool(file), "V:807")
            put("enabled", bool(file), "V:808")
            put("label", FILE_BASENAME if file else "Unknown", "V:809-811")
        elif i == "focus":
            put("enabled", s["has_source"], "V:813")
        elif i == "trash":
            put("visible", bool(file), "V:816")
            put("enabled", s["deleteable"] and not s["auto_changed"], "V:817")
        elif i in ("copy_to_favorites", "move_to_favorites"):
            copy, op = i == "copy_to_favorites", s["favs_op"]
            if s["auto_changed"]:
                put("enabled", False, "V:698" if copy else "V:699")
            else:
                put("enabled", op in (("copy", "both") if copy else ("move", "both")),
                    "V:701" if copy else "V:702")
            if op is None:
                put("visible", False, "V:704" if copy else "V:705")
            elif op == "favorite":
                put("visible", copy, "V:708" if copy else "V:709")
                if copy:
                    put("label", "Already in Favorites", "V:707")
            else:
                if copy:
                    put("label", "Copy to &Favorites", "V:711")
                    put("visible", op in ("copy", "both"),
                        {"copy": "V:714", "move": "V:717", "both": "V:721"}[op])
                else:
                    put("label", "Move to Favorites" if op == "both" else "Move to &Favorites",
                        "V:720" if op == "both" else "V:712")
                    put("visible", op in ("move", "both"),
                        {"copy": "V:715", "move": "V:718", "both": "V:722"}[op])
        elif i == "show_origin":
            put("visible", bool(s["origin_label"]), "V:821")
            put("enabled", s["origin_enabled"], "V:822")
            if s["origin_label"]:
                put("label", s["origin_label"], "V:823-824")
        elif i == "show_author":
            put("visible", bool(s["author_label"]), "V:830" if s["author_label"] else "V:827")
            put("enabled", bool(s["author_label"]), "V:831" if s["author_label"] else "V:828")
            if s["author_label"]:
                put("label", s["author_label"], "V:832")
        elif i == "rating":
            put("enabled", s["deleteable"], "V:834")
        elif i == "history":
            put("checked", showing == "history", "V:839")
        elif i == "selector":
            put("checked", showing == "selector", "V:849")
        elif i == "downloads":
            put("visible", s["has_downloaders"], "V:842")
            put("enabled", s["has_downloads"], "V:843")
            put("checked", showing == "downloads", "V:845")
        elif i == "google_image":
            put("enabled", s["has_image_url"], "V:852")
        elif i == "pause_resume":
            put("label", "Pause on current" if s["change_enabled"]
                else "Resume regular changes", "V:854-858")
        elif i == "quotes":
            put("visible", s["quotes_visible"], "V:861" if s["quotes_visible"] else "V:893")
        elif i == "no_effects":
            put("visible", s["no_effects_visible"], "V:898")
            put("checked", s["no_effects_active"], "V:900")
        elif i == "scroll_tip":
            put("visible", False, "tests/qt/glade_waivers.csv scroll_tip")
        elif i == "slideshow":
            put("visible", False, "I:283; Capabilities.slideshow False in the capture fixture")
        elif s["quotes_visible"]:
            if i == "google_quote_author":
                put("visible", s["quote_has_author"], "V:862-864")
            elif i == "view_quote":
                put("visible", bool(s["quote_source_name"]),
                    "V:866" if s["quote_source_name"] else "V:871")
                if s["quote_source_name"]:
                    put("label", "View at %s" % s["quote_source_name"], "V:867-869")
            elif i == "prev_quote":
                put("enabled", s["quote_can_prev"], "V:873-874")
            elif i == "quotes_pause_resume":
                put("label", "Pause on current" if s["quotes_change_enabled"]
                    else "Resume regular changes", "V:876-880")
            elif i == "quote_favorite":
                put("enabled", not s["quote_in_favorites"], "V:882")
                put("label", "Already in Favorites" if s["quote_in_favorites"]
                    else "Save to Favorites", "V:883-885")
            elif i == "quote_view_favs":
                put("enabled", s["quote_favorites_exist"], "V:886-888")
            elif i == "quote_clipboard":
                put("enabled", True, "V:890")
        r["source"] = src
        out.append(r)
    return out


def dump():
    head = {
        "about": "Expected tray state table. "
                 "Per 6.4 capture state, one row per indicator_menu_spec.json id: visible, "
                 "enabled, checked (null: not checkable), label (the text shown in that state), "
                 "and under source the upstream line that sets each: I:<n> = "
                 "variety/indicator.py, V:<n> = variety/VarietyWindow.py at 07dab4c "
                 "(I:312 is menu.show_all()). Written from upstream by "
                 "scripts/qt/tray_expected_states.py, never from the built tray. "
                 "enabled is the upstream set_sensitive value; Qt reports a hidden QAction "
                 "disabled, and a sidecar lists visible entries only. rating is kind submenu "
                 "when deleteable (V:835-836). not_captured: submenus whose parent entry is "
                 "hidden in that state.",
        "spec": "tests/qt/indicator_menu_spec.json",
        "file_basename": FILE_BASENAME,
    }
    lines = ["{"]
    for k, v in head.items():
        lines.append(" %s: %s," % (json.dumps(k), json.dumps(v, ensure_ascii=False)))
    lines.append(' "states": {')
    # `thumbs_history`: the values of `all_on` with the
    # History window showing; `thumbs_showing` is no `TrayState` field
    # `thumbs_selector`, `thumbs_downloads`: the same values
    # with the other two windows, one at a time (`ThumbsManager.py:479-480`)
    states = [("defaults", defaults, [{"menu": "&Quote", "rule": "V:892-893"}], None),
              ("all_on", all_on, [], None),
              ("thumbs_history", all_on, [], "history"),
              ("thumbs_selector", all_on, [], "selector"),
              ("thumbs_downloads", all_on, [], "downloads")]
    for n, (name, s, skipped, showing) in enumerate(states):
        lines.append("  %s: {" % json.dumps(name))
        lines.append('   "state_values": %s,' % json.dumps(s))
        if showing is not None:
            lines.append('   "thumbs_showing": %s,' % json.dumps(showing))
        lines.append('   "not_captured": %s,' % json.dumps(skipped))
        lines.append('   "rows": [')
        rs = rows(s, showing)
        for k, r in enumerate(rs):
            lines.append("    %s%s" % (json.dumps(r, ensure_ascii=False),
                                       "," if k < len(rs) - 1 else ""))
        lines.append("   ]")
        lines.append("  }%s" % ("," if n < len(states) - 1 else ""))
    lines.append(" }")
    lines.append("}")
    return "\n".join(lines) + "\n"


text = dump()
json.loads(text)
if "--check" in sys.argv:
    sys.exit(0 if open(OUT, encoding="utf-8").read() == text else 1)
open(OUT, "w", encoding="utf-8", newline="").write(text)
print("rows per state:", len(rows(defaults)), "bytes:", len(text.encode("utf-8")))
