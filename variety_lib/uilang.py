r"""Windows UI language for the bundled catalogs (TP-9.1b ULG-01; review §S8 F-6, FIX-S8-3;
W2-SE1 F-6).

`gettext` selects a catalog from `LANGUAGE`, `LC_ALL`, `LC_MESSAGES` and `LANG` only
(`variety/Util.py:57-63` binds the catalog folder); a Windows session sets none of them. The
frozen entry scripts (`packaging/windows/entry_gui.py`, `entry_cli.py`) call `apply()` before
they import the app. Source runs read the variables as upstream does (DD-1).
"""

import locale
import os

LOCALE_VARS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")


def user_ui_langid():
    """`GetUserDefaultUILanguage()` (Kernel32): the user's UI language id."""
    import ctypes

    return int(ctypes.windll.kernel32.GetUserDefaultUILanguage())


def apply(environ=os.environ, ui_langid=None):
    """Set `environ["LANGUAGE"]` to the POSIX name of the Windows UI language when none of
    `LOCALE_VARS` is set (non-empty, as `gettext` reads them) and `locale.windows_locale`
    maps the id; else leave `environ` unchanged. `ui_langid=None` reads
    `user_ui_langid()`. Returns the name set, or None. Never raises."""
    try:
        if any(environ.get(name) for name in LOCALE_VARS):
            return None
        if ui_langid is None:
            ui_langid = user_ui_langid()
        name = locale.windows_locale.get(int(ui_langid))
        if not name:
            return None
        environ["LANGUAGE"] = name
        return name
    except Exception:  # noqa: BLE001  (a start-up helper: no language is better than no start)
        return None
