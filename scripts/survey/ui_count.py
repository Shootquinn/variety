"""Count controls per GtkNotebook tab in Glade files. Usage: py -3.14 -I ui_count.py <ui files...>"""
import sys
import xml.etree.ElementTree as ET
from collections import Counter

CONTROLS = {
    "GtkCheckButton", "GtkSwitch", "GtkComboBox", "GtkComboBoxText", "GtkSpinButton", "GtkScale",
    "GtkEntry", "GtkFileChooserButton", "GtkColorButton", "GtkFontButton", "GtkRadioButton", "GtkButton",
    "GtkTreeView", "GtkTextView", "GtkToggleButton", "GtkLinkButton", "GtkMenuButton",
}


def controls_in(obj):
    c = Counter()
    for o in obj.iter("object"):
        if o.get("class") in CONTROLS:
            c[o.get("class")] += 1
    return c


def label_text(child):
    for o in child.iter("object"):
        for p in o.findall("property"):
            if p.get("name") == "label":
                return (p.text or "").strip()
    return "?"


for path in sys.argv[1:]:
    root = ET.parse(path).getroot()
    total = controls_in(root)
    print(f"## {path.split('/')[-1]}: {sum(total.values())} controls; toplevel objects={len(root.findall('object'))}")
    print("   ", dict(total))
    for nb in root.iter("object"):
        if nb.get("class") != "GtkNotebook":
            continue
        print(f"  notebook id={nb.get('id')}")
        children = nb.findall("child")
        page = None
        for ch in children:
            if ch.get("type") == "tab":
                if page is not None:
                    c = controls_in(page)
                    print(f"    tab '{label_text(ch)}': {sum(c.values())} controls {dict(c)}")
                page = None
            else:
                page = ch
