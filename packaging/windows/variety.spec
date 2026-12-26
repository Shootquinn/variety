# -*- mode: python; coding: utf-8 -*-
# PyInstaller spec for the Windows one-folder bundle dist\Variety\ (TP-9.1b SPC-01; D9-2, D9-3).
# Run by packaging\windows\build.py (stage 1); PyInstaller executes this file with Analysis,
# PYZ, EXE, COLLECT and SPECPATH in its namespace.
#
# Two launchers over one _internal folder: Variety.exe (windowed) and variety-cli.exe
# (console: a windowed process has no stdout, so --version and forwarded replies print through
# the console launcher). Both call variety.qt.app.main().
# Data as files on disk: variety\data, the compiled catalogs (variety\locale, written by stage
# 1), and the builtin plugins as .py sources (Jumble walks that folder, jumble/Jumble.py:32-46).
import os

from PyInstaller.utils.hooks import collect_submodules

CLONE = os.path.abspath(os.path.join(SPECPATH, "..", ".."))

DATAS = [
    (os.path.join(CLONE, "variety", "data"), "variety/data"),
    (os.path.join(CLONE, "variety", "locale"), "variety/locale"),
    (os.path.join(CLONE, "variety", "plugins", "builtin"), "variety/plugins/builtin"),
]
HIDDEN = collect_submodules("variety") + collect_submodules("jumble")
EXCLUDES = ["gi", "cairo", "dbus"]


def _analysis(script):
    return Analysis(
        [os.path.join(SPECPATH, script)],
        pathex=[CLONE],
        datas=DATAS,
        hiddenimports=HIDDEN,
        excludes=EXCLUDES,
        optimize=0,
    )


def _exe(a, name, console):
    return EXE(
        PYZ(a.pure),
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        debug=False,
        strip=False,
        upx=False,
        console=console,
    )


a_gui = _analysis("entry_gui.py")
a_cli = _analysis("entry_cli.py")
exe_gui = _exe(a_gui, "Variety", False)
exe_cli = _exe(a_cli, "variety-cli", True)

coll = COLLECT(
    exe_gui,
    a_gui.binaries,
    a_gui.datas,
    exe_cli,
    a_cli.binaries,
    a_cli.datas,
    name="Variety",
    strip=False,
    upx=False,
)
