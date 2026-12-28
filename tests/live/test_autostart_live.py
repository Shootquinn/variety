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

r"""LA-01: live autostart on this host (`live_windows`, --run-live; the Run value holds the
install path, quoted, at most 260 characters).

Each case runs inside `desktop_state` (tests/live/conftest.py), which captures the HKCU Run key
with the desktop, restores it in teardown and verifies. `WindowsPlatform()` is built directly
(live tests bypass the session FakePlatform). The expected data follow AS-02 for this interpreter: `"<pythonw.exe beside
sys.executable, else sys.executable>" -m variety`, plus ` --profile "<normpath>"` for a
non-default profile.
"""

import os
import sys
import winreg

import pytest

pytestmark = pytest.mark.live_windows

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _platform():
    from variety.platform.windows import WindowsPlatform
    return WindowsPlatform()


def _read(name):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        return winreg.QueryValueEx(key, name)


def _expected(profile, default):
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    exe = pythonw if os.path.isfile(pythonw) else sys.executable
    data = '"%s" -m variety' % exe
    if not default:
        data += ' --profile "%s"' % os.path.normpath(profile)
    return data


@pytest.mark.parametrize("case", ["default", "named"])
def test_la01_live_autostart(case, desktop_state, tmp_path):
    """LA-01: [default] `set_autostart(True, known_folders()["config"])` → value `Variety`
    reads back as the AS-02 string, REG_SZ, starting with `"`, at most 260 characters;
    `set_autostart(False, ...)` → FileNotFoundError on read. [named] the same for a `tmp_path`
    profile and value `Variety-<pid>`."""
    from variety.platform.windows import instance

    p = _platform()
    if case == "default":
        profile, name = p.known_folders()["config"], "Variety"
    else:
        profile = str(tmp_path / "profile")
        name = "Variety-" + instance.names(profile)[0].rsplit("-", 1)[1]
    with pytest.raises(FileNotFoundError):
        _read(name)  # absent before the case (the host Run key holds no value starting with Variety)
    p.set_autostart(True, profile)
    try:
        data, kind = _read(name)
        want = _expected(profile, case == "default")
        assert (data, kind) == (want, winreg.REG_SZ), (data, kind, want)
        assert data.startswith('"') and len(data) <= 260, data
        assert p.get_autostart(profile) is True
    finally:
        p.set_autostart(False, profile)
    with pytest.raises(FileNotFoundError):
        _read(name)
    assert p.get_autostart(profile) is False
