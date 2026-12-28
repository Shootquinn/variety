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

r"""Start at logon through the HKCU Run key.

Value under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, REG_SZ:
- name `Variety` for the default profile (`profile_key(profile) == profile_key(default)`), else
  `Variety-<pid>` with `<pid>` = `instance.profile_id(profile)` (no SID lookup);
- data `"<dirname(sys.executable)>\Variety.exe"` when frozen; from source
  `"<pythonw.exe beside sys.executable, if it exists, else sys.executable>" -m variety`; plus ` --profile "<os.path.abspath(profile)>"`
  for a non-default profile (absolute: logon starts in another folder). Over 260 characters → `RunValueTooLong`.

A source-run value needs `variety` importable by that interpreter (after
`pip install -e .`); the frozen build is the supported path. `winreg` is used by attribute, so
tests replace it.
"""

import logging
import os
import sys
import winreg

from variety.platform.base import profile_key
from variety.platform.windows import instance

logger = logging.getLogger("variety")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
MAX_DATA = 260


class RunValueTooLong(ValueError):
    """Run value data longer than 260 characters."""


def _isfile(path):
    return os.path.isfile(path)


def value_name(profile, default):
    if profile_key(profile) == profile_key(default):
        return "Variety"
    return "Variety-" + instance.profile_id(profile)


def value_data(profile, default):
    if getattr(sys, "frozen", False):
        # Both frozen launchers (Variety.exe, variety-cli.exe) share one folder; the Run value
        # always names the windowed one.
        data = '"%s"' % os.path.join(os.path.dirname(sys.executable), "Variety.exe")
    else:
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        data = '"%s" -m variety' % (pythonw if _isfile(pythonw) else sys.executable)
    if profile_key(profile) != profile_key(default):
        data += ' --profile "%s"' % os.path.abspath(profile)
    if len(data) > MAX_DATA:
        raise RunValueTooLong("Run value data is %d characters; at most %d allowed"
                              % (len(data), MAX_DATA))
    return data


def _query(name):
    """The value's data, or None when absent. Raises OSError other than FileNotFoundError."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
        try:
            return winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            return None


def get_autostart(profile, default):
    """True when the Run value exists. Never raises: an OSError is logged at WARNING → False."""
    try:
        return _query(value_name(profile, default)) is not None
    except FileNotFoundError:
        return False
    except OSError as e:
        logger.warning("autostart: cannot read the Run key: %s: %s", type(e).__name__, e)
        return False


def set_autostart(enabled, profile, default):
    """Write or delete the Run value. A present value with the same data is left alone; a
    present value with other data (a moved venv) is rewritten. Raises OSError,
    RunValueTooLong."""
    name = value_name(profile, default)
    data = value_data(profile, default) if enabled else None
    current = _query(name)
    if enabled and current == data:
        return
    if not enabled and current is None:
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, data)
        else:
            winreg.DeleteValue(key, name)
