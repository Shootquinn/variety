"""AX-01: accessible name and role of every interactive widget (TP-7.1d; [Q-24] C8; standing
row Names; `qaccessiblewidget.cpp:322-333`, `:43-53` at Qt `v6.12.1`; probe 7l).

`ax_failures(top, ids)` (DECLARED, red stage S10e2; 7.2 and 7.3 call it per page): over the
widgets of `top` whose class is one of `CLASSES` and that are in the row's set, one line per
widget whose `QAccessible` interface is missing, gives an empty `text(Name)` or gives a role
other than the one of `ROLES` for its class; a class outside `ROLES` passes on any role but
`NoRole` and `Client`. The set: a widget whose `objectName` is in `ids` (the dialog's
manifest ids), a button of a `QDialogButtonBox`, each `QTabBar`. Outside it: a `QScrollBar`,
a widget whose name starts with `qt_`, and the line edit inside a spin box or a combo box.
The dialogs are built and never shown.
"""

import pytest

from tests.qt import _dialogs
from tests.qt._util import watchdog  # noqa: F401 (fixture)

ROLES = {"QCheckBox": "CheckBox", "QPushButton": "Button", "QLineEdit": "EditableText",
         "QComboBox": "ComboBox", "QSpinBox": "SpinBox", "QSlider": "Slider",
         "QTabBar": "PageTabList", "QTableView": "Table"}
REFUSED = ("NoRole", "Client")


@pytest.fixture
def rig(tmp_path, watchdog):  # noqa: F811
    from tests.qt import _builder

    r = _builder.build(tmp_path / "profile")
    yield r
    r.close()


def _classes():
    from PySide6 import QtWidgets as W

    return (W.QAbstractButton, W.QLineEdit, W.QComboBox, W.QSlider, W.QAbstractSpinBox,
            W.QAbstractItemView, W.QTabBar, W.QPlainTextEdit, W.QTextEdit)


def _in_set(widget, ids):
    from PySide6.QtWidgets import (QAbstractSpinBox, QComboBox, QDialogButtonBox, QScrollBar,
                                   QTabBar)

    parent = widget.parentWidget()
    if isinstance(widget, QTabBar):  # named `qt_tabwidget_tabbar` inside a `QTabWidget`
        return True
    if isinstance(widget, QScrollBar) or widget.objectName().startswith("qt_"):
        return False
    if isinstance(parent, (QAbstractSpinBox, QComboBox)):
        return False
    return widget.objectName() in ids or isinstance(parent, QDialogButtonBox)


def ax_failures(top, ids, seen=None):
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QWidget

    out = []
    for widget in top.findChildren(QWidget):
        if not isinstance(widget, _classes()) or not _in_set(widget, ids):
            continue
        text = getattr(widget, "text", None)
        label = "%s (%s)" % (widget.objectName() or (text() if callable(text) else ""),
                             _dialogs.qt_class(widget))
        interface = QAccessible.queryAccessibleInterface(widget)
        if interface is None:
            out.append("%s: no interface" % label)
            continue
        role = interface.role().name
        if seen is not None:
            seen.append((label, role, interface.text(QAccessible.Text.Name)))
        want = ROLES.get(_dialogs.qt_class(widget))
        if not interface.text(QAccessible.Text.Name).strip():
            out.append("%s: empty name" % label)
        if (want is not None and role != want) or role in REFUSED:
            out.append("%s: role %s, expected %s" % (label, role, want or "a role"))
    return out


def _ids(name):
    return {row["id"] for row in _dialogs.entries(name)}


@pytest.mark.parametrize("case", ["d1", "known_bad", "d2"])
def test_ax01_names_and_roles(case, rig):
    """AX-01 (RED-B). [known_bad] a fixture dialog: a `QLineEdit` with no buddy and no
    accessible name is the one line; with `setAccessibleName` it passes; a `QLineEdit` with
    a buddy label, a `QCheckBox` and a button-box button and the tab bar of a `QTabWidget` (role
    `PageTabList`, named by its current tab) pass; the `QTabWidget` itself is outside the
    classes. [d1] About, Welcome, Privacy Notice: no line, and each dialog gives at
    least one widget to the row. [d2] Add Configurable, Add Wallhaven, Edit Favorite
    Operations: the same; a `FolderChooser` button has a name and the role `Button` before
    and after `set_folder`. Each node prints the name and role it met per widget."""
    from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                                   QLineEdit, QPushButton, QTabWidget)

    if case == "known_bad":
        top = QDialog()
        layout = QFormLayout(top)
        named, plain, check = QLineEdit(top), QLineEdit(top), QCheckBox("&Enable", top)
        label = QLabel("&Name:", top)
        label.setBuddy(named)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, top)
        tabs = QTabWidget(top)
        tabs.addTab(QLabel("page"), "Page")
        for widget, name in ((named, "named_edit"), (plain, "plain_edit"), (check, "check"),
                             (tabs, "tabs")):
            widget.setObjectName(name)
        layout.addRow(label, named)
        for widget in (plain, check, tabs, box):
            layout.addRow(widget)
        ids = {"named_edit", "plain_edit", "check", "tabs"}
        seen = []
        assert ax_failures(top, ids, seen) == ["plain_edit (QLineEdit): empty name"], seen
        assert len(seen) == 5 and any(row[1:] == ("PageTabList", "Page") for row in seen), seen
        plain.setAccessibleName("Plain")
        assert ax_failures(top, ids) == []
        assert ax_failures(top, ids - {"plain_edit"} | {"x"}) == []
        top.deleteLater()
        return
    names = _dialogs.D1 if case == "d1" else _dialogs.D2
    failures, counts = {}, {}
    for name in names:
        top = _dialogs.make(name, rig)
        try:
            seen = []
            failures[name] = ax_failures(top, _ids(name), seen)
            counts[name] = len(seen)
            for row in seen:
                print("AX-01 %s: %s role %s name %r" % ((name,) + row))
        finally:
            top.deleteLater()
    assert failures == {name: [] for name in names}, failures
    assert all(count >= 1 for count in counts.values()), counts
    if case == "d2":
        from variety.qt.dialogs.folder_chooser import FolderChooser

        top = QDialog()
        button = QPushButton(top)
        button.setObjectName("favorites_folder_chooser")
        chooser = FolderChooser(button)
        assert ax_failures(top, {"favorites_folder_chooser"}) == []
        chooser.set_folder(str(rig.profile))
        seen = []
        assert ax_failures(top, {"favorites_folder_chooser"}, seen) == [], seen
        assert len(seen) == 1 and seen[0][1] == "Button", seen
        top.deleteLater()


# ---- AX-01, Preferences shell and Wallpaper tab (TP-7.2a, `[7.2a2]`) ----------------------------


def test_ax01_preferences(tmp_path, watchdog):  # noqa: F811
    """AX-01 (RED-B; [Q-24] C8), on the built, unshown Preferences dialog with the
    Wallpaper page current: no line from `ax_failures` over the ids of
    `_prefs.entries(DONE_TABS)` with one id per filter check box; the row met the tab bar
    of `notebook` as `PageTabList` named "Wallpaper", `save` as `Button` named "Close",
    `wallpaper_auto_rotate` as `CheckBox`, `wallpaper_display_mode` as `ComboBox` with a
    name, and every filter check box as `CheckBox` with a name."""
    from tests.qt import _prefs
    from variety.core.scheduler import ManualScheduler

    rig = _prefs.rig(tmp_path / "profile", scheduler=ManualScheduler(), slideshow=True)
    try:
        from variety.qt.preferences import bindings

        top = rig.prefs
        top.select_page("effects_box")
        filters = ["filter_" + f[1] for f in _prefs.file_options().filters]
        ids = {row["id"] for row in _prefs.entries(bindings.DONE_TABS)} | set(filters)
        seen = []
        failures = ax_failures(top, ids, seen)
        for row in seen:
            print("AX-01 preferences: %s role %s name %r" % row)
        assert failures == [], failures
        met = {label.split(" (")[0]: (role, name) for label, role, name in seen}
        assert ("PageTabList", "Wallpaper") in [(r, n.replace("&", "")) for r, n in met.values()]
        assert (met["save"][0], met["save"][1].replace("&", "")) == ("Button", "Close"), met
        assert met["wallpaper_auto_rotate"][0] == "CheckBox"
        assert met["wallpaper_display_mode"][0] == "ComboBox"
        assert all(met[name][0] == "CheckBox" and met[name][1] for name in filters), met
        assert len(filters) >= 7
    finally:
        rig.close()
