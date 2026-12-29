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

"""Wallpaper argument contract (WP-01..WP-06). All INV; DELTAS.md records each change.

Source: variety/VarietyWindow.py set_desktop_wallpaper (:2784-2810) and
get_desktop_wallpaper (:2733-2765). The scripts are never run: `subprocess`
in the VarietyWindow module is a recorder and the executable bit comes from
`patch_executable`.
"""

import subprocess

import pytest

from tests.characterization import _subject


@pytest.fixture(autouse=True)
def _no_spawn():
    _subject.patch_subprocess()
    _subject.patch_executable([])


def _set_subject(auto_changed=True, lock_screen=False):
    s = _subject.make_engine_subject(auto_changed=auto_changed)
    script = s.options.set_lock_screen_script if lock_screen else s.options.set_wallpaper_script
    _subject.patch_executable([script])
    return s, script


@pytest.mark.parametrize("auto_changed,level,expected", [
    pytest.param(False, "ALL", "manual", id="manual"),
    pytest.param(True, "ALL", "auto", id="auto"),
    pytest.param(True, "FILTERS_AND_TEXTS", "refresh", id="refresh"),
])
def test_wp01_argv(auto_changed, level, expected):
    """WP-01 (INV): [script, wallpaper, auto, original_file, display_mode], timeout 10."""
    s, script = _set_subject(auto_changed=auto_changed)
    rec = _subject.patch_subprocess()
    s.set_desktop_wallpaper(r"C:\wp\shown.jpg", r"C:\img\orig.jpg",
                            getattr(_subject.REFRESH_LEVEL, level), "zoom")
    assert rec.calls == [("check_call", ([script, r"C:\wp\shown.jpg", expected, r"C:\img\orig.jpg", "zoom"],),
                          {"timeout": 10})]


def test_wp02_display_mode_passthrough():
    """WP-02 (INV): display_mode reaches argv[4] unchanged."""
    s, script = _set_subject()
    rec = _subject.patch_subprocess()
    s.set_desktop_wallpaper("a.jpg", "b.jpg", _subject.REFRESH_LEVEL.TEXTS, "Spanned Mode / x")
    assert rec.calls[0].args[0][4] == "Spanned Mode / x"
    assert rec.calls[0].args[0][:4] == [script, "a.jpg", "refresh", "b.jpg"]


def test_wp03_lock_screen_script():
    """WP-03 (INV): lock_screen=True runs set_lock_screen_script."""
    s, script = _set_subject(lock_screen=True)
    assert script != s.options.set_wallpaper_script
    rec = _subject.patch_subprocess()
    s.set_desktop_wallpaper("a.jpg", "b.jpg", _subject.REFRESH_LEVEL.ALL, "os", lock_screen=True)
    assert rec.calls == [("check_call", ([script, "a.jpg", "auto", "b.jpg", "os"],), {"timeout": 10})]


def test_wp04_not_executable_no_gsettings():
    """WP-04 (INV): script not executable → no subprocess; gsettings None → no-op."""
    s = _subject.make_engine_subject()
    rec = _subject.patch_subprocess()
    assert s.gsettings is None
    assert s.set_desktop_wallpaper("a.jpg", "b.jpg", _subject.REFRESH_LEVEL.ALL, "os") is None
    assert rec.calls == []


@pytest.mark.parametrize("exc", [
    pytest.param(subprocess.TimeoutExpired(["set_wallpaper"], 10), id="timeout"),
    pytest.param(subprocess.CalledProcessError(3, ["set_wallpaper"]), id="called_process_error"),
])
def test_wp05_errors_swallowed(exc):
    """WP-05 (INV): TimeoutExpired and CalledProcessError are swallowed."""
    s, _script = _set_subject()
    rec = _subject.patch_subprocess(raises=exc)
    assert s.set_desktop_wallpaper("a.jpg", "b.jpg", _subject.REFRESH_LEVEL.ALL, "os") is None
    assert [c.name for c in rec.calls] == ["check_call"]


@pytest.mark.parametrize("output,expected", [
    pytest.param(b"C:/wp/current.jpg\r\n", "C:/wp/current.jpg", id="stdout"),
    pytest.param(b"  'C:/wp/current.jpg'\n", "C:/wp/current.jpg", id="quoted"),
    pytest.param(b"  \r\n", None, id="empty"),
])
def test_wp06_get_desktop_wallpaper(output, expected):
    """WP-06 (INV): script stdout stripped and unquoted; empty and no gsettings → None."""
    s = _subject.make_engine_subject()
    script = s.options.get_wallpaper_script
    _subject.patch_executable([script])
    rec = _subject.patch_subprocess(output=output)
    assert s.get_desktop_wallpaper() == expected
    assert rec.calls == [("check_output", (script,), {})]


def test_wp06_file_uri():
    """WP-06[file] (INV, DL-10): a
    `file:` URI is parsed with `url2pathname(..., require_scheme=True)`, so
    `file:///C:/wp/current.jpg` → `C:\\wp\\current.jpg`."""
    s = _subject.make_engine_subject()
    script = s.options.get_wallpaper_script
    _subject.patch_executable([script])
    rec = _subject.patch_subprocess(output=b"file:///C:/wp/current.jpg\n")
    assert s.get_desktop_wallpaper() == "C:\\wp\\current.jpg"
    assert rec.calls == [("check_output", (script,), {})]


def test_wp06_get_not_executable():
    """WP-06 (INV): get_wallpaper script not executable (gsettings None) → None, no subprocess."""
    s = _subject.make_engine_subject()
    rec = _subject.patch_subprocess(output=b"C:/wp/current.jpg")
    assert s.get_desktop_wallpaper() is None
    assert rec.calls == []
