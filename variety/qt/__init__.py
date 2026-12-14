"""Qt shell (TP-6.3a; DR-2): PySide6 widgets on `variety.host.run()`.

`app.main` is the GUI entry (`python -m variety`, `[project.gui-scripts]`). `scheduler.QtScheduler`
runs the engine's owner-thread work on the GUI thread; `ui_port.QtUIPort` is the UIPort. This
package imports PySide6 and `variety`; no ctypes, winrt or win32 binding (TP-6.3b NT-03). This
module imports nothing.
"""
