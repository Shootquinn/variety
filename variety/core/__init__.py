"""Toolkit-free core of Variety (Phase 1, DR-2).

Seams frozen at [2.1]: `scheduler.Scheduler`, `ui_port.UIPort`,
`facade.EngineFacade`. Nothing in this package imports gi, dbus, cairo,
PySide6 or shiboken6 (IG-01). This module imports nothing.
"""
