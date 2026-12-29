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

"""Glade trace: manifest entries against the widgets of a Qt dialog (GT-01). No PySide6
import: the widgets are sidecar-shaped dicts (`objectName`, `class`), the list `scripts/qt/capture_screens.py` `sidecar_widgets` writes.

`trace(entries, widgets, waivers, names=None) -> (missing, extra, wrong_class)`.
- `entries`: entries of `tests/qt/glade_manifest.json` and rows of
  `tests/qt/glade_manifest_hand.json` for one dialog (`id`, `class`). A hand row of kind
  `repeated` stands for one widget per name in `names[id]`, each named by the row's `pattern`
  with `<name>` replaced. A `repeated` entry whose id is no key of `names` raises `ValueError`
  naming the id: a trace that forgot the names does not read the row as zero widgets.
- `widgets`: a widget with an empty `objectName` is no element.
- `waivers`: the ids of `tests/qt/glade_waivers.csv`.
- `missing`: sorted ids of entries that need a widget and have none and no waiver (forward
  trace, "no removed features"). An entry needs no widget when its class is a non-widget class
  or it carries `tab_label` true (Qt draws a notebook tab label as `QTabBar` text).
- `extra`: sorted `objectName`s with no entry and no waiver (reverse trace, "no added
  features").
- `wrong_class`: sorted `(id, Gtk class, Qt class)` of the widgets whose Qt class is not in
  `A7[Gtk class]`, the entry not waived.

`A7` is the one copy of the Gtk-to-Qt substitution table: Gtk class → the Qt classes
allowed without a waiver. `SIGNALS` maps a Gtk signal
to the Qt signal GT-02 [handlers] expects; a dict gives it by Qt class. `NON_WIDGET` holds the
classes that need no widget; `needs_widget(cls)` also takes `GtkCellRenderer*` by prefix.
"""

DIALOG = ("QDialog",)
A7 = {
    # the seven top-level classes
    "AboutVarietyDialog": DIALOG, "WelcomeDialog": DIALOG, "PrivacyNoticeDialog": DIALOG,
    "AddConfigurableDialog": DIALOG, "AddWallhavenDialog": DIALOG,
    "EditFavoriteOperationsDialog": DIALOG, "PreferencesVarietyDialog": DIALOG,
    # one for one
    "GtkLabel": ("QLabel",),
    "GtkButton": ("QPushButton", "QToolButton"),
    "GtkCheckButton": ("QCheckBox",),
    "GtkComboBox": ("QComboBox",),
    "GtkComboBoxText": ("QComboBox",),
    "GtkEntry": ("QLineEdit",),
    "GtkImage": ("QLabel",),
    "GtkNotebook": ("QTabWidget",),
    "GtkScrolledWindow": ("QScrollArea", "QFrame", "QWidget"),
    "GtkSeparator": ("QFrame",),
    "GtkSpinButton": ("QSpinBox", "QDoubleSpinBox"),
    "GtkTextView": ("QPlainTextEdit", "QTextEdit", "QTextBrowser"),
    "GtkTreeView": ("QTreeView", "QTreeWidget", "QTableView", "QTableWidget"),
    "GtkMenu": ("QMenu",),
    "GtkMenuItem": ("QAction",),
    "GtkSeparatorMenuItem": ("QAction",),
    # Gtk classes with no direct Qt equivalent and their substitutes
    "GtkSwitch": ("QCheckBox",),
    "GtkFileChooserButton": ("QLineEdit",),  # with a "Browse…" button
    "GtkColorButton": ("QPushButton",),  # a swatch that opens `QColorDialog`
    "GtkFontButton": ("QPushButton",),  # shows the font, opens `QFontDialog`
    "GtkScale": ("QSlider",),  # with a value label
    "GtkLinkButton": ("QLabel",),  # a link label
    "GtkSpinner": ("QProgressBar",),  # busy indicator
    "GtkButtonBox": ("QDialogButtonBox", "QWidget"),  # Windows button order
}
NON_WIDGET = frozenset({
    "GtkListStore", "GtkSizeGroup", "GtkTreeSelection", "GtkTreeViewColumn", "GtkCellRenderer",
    "GtkAdjustment", "GtkTextBuffer", "GtkBox", "GtkGrid", "GtkAlignment", "GtkFileFilter",
    # `variety/FolderChooser.py`: a Python object that fills a `.ui` button with an icon and
    # the folder text; in Qt these are the button's icon and text
    "FolderChooser",
})
SIGNALS = {
    "clicked": "clicked(bool)",
    "toggled": "toggled(bool)",
    "state-set": "toggled(bool)",  # GtkSwitch → QCheckBox
    "changed": {"QLineEdit": "textChanged(QString)", "QComboBox": "currentIndexChanged(int)",
                "QPlainTextEdit": "textChanged()", "QTextEdit": "textChanged()",
                "QItemSelectionModel": "selectionChanged(QItemSelection,QItemSelection)"},
    "value-changed": "valueChanged(int)",
    "color-set": "clicked(bool)",  # the swatch button; the handler runs when a color is taken
    "font-set": "clicked(bool)",
    "selection-changed": "textChanged(QString)",  # GtkFileChooserButton → QLineEdit
    "focus-out-event": "editingFinished()",
    "row-activated": "doubleClicked(QModelIndex)",
    "row-changed": "dataChanged(QModelIndex,QModelIndex,QList<int>)",
    "row-inserted": "rowsInserted(QModelIndex,int,int)",
    "row-deleted": "rowsRemoved(QModelIndex,int,int)",
    "destroy": "finished(int)",
}


def needs_widget(cls):
    return cls not in NON_WIDGET and not cls.startswith("GtkCellRenderer")


def expected(entries, names=None):
    """`{widget name: (Gtk class, needs a widget)}` of the entries, `repeated` rows expanded."""
    out = {}
    for entry in entries:
        needs = needs_widget(entry["class"]) and not entry.get("tab_label")
        if entry.get("kind") != "repeated":
            out[entry["id"]] = (entry["class"], needs)
            continue
        if names is None or entry["id"] not in names:
            raise ValueError("repeated entry %r: no names passed for it" % entry["id"])
        for name in names[entry["id"]]:
            out[entry["pattern"].replace("<name>", name)] = (entry["class"], needs)
    return out


def trace(entries, widgets, waivers, names=None):
    want = expected(entries, names)
    found = {w["objectName"]: w["class"] for w in widgets if w.get("objectName")}
    missing = sorted(name for name, (_cls, needs) in want.items()
                     if needs and name not in found and name not in waivers)
    extra = sorted(name for name in found if name not in want and name not in waivers)
    wrong = sorted((name, cls, found[name]) for name, (cls, needs) in want.items()
                   if needs and name in found and name not in waivers
                   and found[name] not in A7.get(cls, ()))
    return missing, extra, wrong
