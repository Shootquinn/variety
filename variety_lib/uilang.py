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

r"""Windows UI language for the bundled catalogs.

`gettext` selects a catalog from `LANGUAGE`, `LC_ALL`, `LC_MESSAGES` and `LANG` only
(`variety/Util.py:57-63` binds the catalog folder); a Windows session sets none of them. The
frozen entry scripts (`packaging/windows/entry_gui.py`, `entry_cli.py`) call `apply()` before
they import the app. Source runs read the variables as upstream does.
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
