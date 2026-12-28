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

"""RH-01: hook resolution edge cases.
Base `resolve_hook`, run on FakePlatform."""

import logging

import pytest


@pytest.mark.parametrize("case", ["empty", "blank", "two"])
def test_rh01_resolve_hook(case, tmp_path, monkeypatch, caplog):
    """RH-01: cwd = a `tmp_path` holding a file named `.bat`: [empty] `script=""` → None;
    [blank] `script="  "` → None (no working-directory search); [two] `<tmp>\\s\\set_wallpaper.bat`
    and `.ps1` present, `script=<tmp>\\s\\set_wallpaper` → the `.bat` path and one WARNING
    naming both files (known-bad)."""
    from variety.platform.fake import FakePlatform

    (tmp_path / ".bat").write_text("@echo off\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    p = FakePlatform(tmp_path / "fake")
    if case == "two":
        s = tmp_path / "s"
        s.mkdir()
        for ext in (".bat", ".ps1"):
            (s / ("set_wallpaper" + ext)).write_text("x\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING):
            got = p.resolve_hook("set_wallpaper", script=str(s / "set_wallpaper"))
        assert got == str(s / "set_wallpaper.bat"), got
        warns = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warns) == 1, warns
        assert "set_wallpaper.bat" in warns[0] and "set_wallpaper.ps1" in warns[0], warns
        return
    script = "" if case == "empty" else "  "
    assert p.resolve_hook("set_wallpaper", script=script) is None
