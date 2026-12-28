"""The Preferences dialog of the Qt shell (upstream `variety/PreferencesVarietyDialog.py`
and `variety/data/ui/PreferencesVarietyDialog.ui`).

`bindings.py`: the binding table, the sensitivity rows and the `Binder` that loads
the controls from a fresh `Options` read and applies them after a delay. `dialog.py`:
`PreferencesDialog`, the notebook and its pages; the Wallpaper page is bound.
Inside `variety/qt` the dialog is constructed in `shell.py` only; every widget's
`objectName` is its Glade id or its hand-row id (GT-02).
"""
