# -*- mode: python; coding: utf-8 -*-
# PyInstaller spec for the Windows one-folder bundle dist\Variety\ (TP-9.1b SPC-01; D9-2, D9-3).
# Run by packaging\windows\build.py (stage 1); PyInstaller executes this file with Analysis,
# PYZ, EXE, COLLECT and SPECPATH in its namespace.
#
# Two launchers over one _internal folder: Variety.exe (windowed) and variety-cli.exe
# (console: a windowed process has no stdout, so --version and forwarded replies print through
# the console launcher). Both call variety.qt.app.main().
# Data as files on disk: variety\data, the compiled catalogs (variety\locale, written by stage
# 1), and the builtin plugins as .py sources (Jumble walks that folder, jumble/Jumble.py:32-46),
# one tuple per file, without __pycache__ folders or .pyc files (review §S6r P-3).
# Hidden imports: every module of the clone's variety, jumble and variety_lib from a file walk,
# so Analysis follows the imports of the plugin sources (getpass, httplib2; review §S6r P-1).
# collect_submodules is not used: it returns [] when the package is not importable at spec time.
# Excludes: the GTK bindings and setuptools, which enters through the backports alias for
# urllib3's optional backports.zstd import (review §S6r P-4). backports itself is not excluded:
# its pre-safe-import hook aliases the vendored setuptools copy onto it, and an excluded node
# makes Analysis raise (ruling P-6 after STOP S6b).
import os

CLONE = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
APP_ROOTS = ("variety", "jumble", "variety_lib")
PLUGINS = os.path.join(CLONE, "variety", "plugins", "builtin")


def _app_modules():
    out = []
    for root in APP_ROOTS:
        for dirpath, dirnames, filenames in os.walk(os.path.join(CLONE, root)):
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
            rel = os.path.relpath(dirpath, CLONE).split(os.sep)
            for name in sorted(filenames):
                if name.endswith(".py"):
                    stem = name[:-3]
                    out.append(".".join(rel if stem == "__init__" else rel + [stem]))
    return out


def _plugin_datas():
    out = []
    for dirpath, dirnames, filenames in os.walk(PLUGINS):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        dest = os.path.relpath(dirpath, CLONE).replace(os.sep, "/")
        for name in sorted(filenames):
            if not name.endswith(".pyc"):
                out.append((os.path.join(dirpath, name), dest))
    return out


DATAS = [
    (os.path.join(CLONE, "variety", "data"), "variety/data"),
    (os.path.join(CLONE, "variety", "locale"), "variety/locale"),
] + _plugin_datas()
HIDDEN = _app_modules()
EXCLUDES = ["gi", "cairo", "dbus", "setuptools", "pkg_resources", "_distutils_hack", "distutils"]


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
