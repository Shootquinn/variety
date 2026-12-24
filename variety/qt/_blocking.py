"""Blocking calls of the Qt shell (TP-7.1a; phase 3 plan harness rule 16).

Production reaches every call that spins a nested event loop through this module, so a test
replaces the name here or drives the dialog by timer. `run_modal(dialog)` returns
`dialog.exec()`. The four static getters land at 7.1d1.
"""


def run_modal(dialog):
    return dialog.exec()
