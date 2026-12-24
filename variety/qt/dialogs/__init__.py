"""The dialogs of the Qt shell (TP-7.1d; upstream `variety/*Dialog.py`, `variety/FolderChooser.py`
and the `.ui` files of `variety/data/ui`).

Every widget's `objectName` is its Glade id (or its hand-row id in
`tests/qt/glade_manifest_hand.json`); a widget with no Glade origin has no name (GT-02). A
top-level window class (`about`, `welcome`, `privacy`) is constructed in `variety/qt/shell.py`
only (QB-02); a child dialog is constructed in its parent's module with the parent passed.
No module here calls a blocking Qt call: a modal dialog runs through `Shell.run_modal` and a
native dialog through `variety.qt._blocking` (DL-09).
"""
