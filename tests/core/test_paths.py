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

"""FI-01: `Util.file_in` case-insensitive with a separator boundary.
`file_in` = `normcase(normpath(file))` equals or starts with `join(normcase(normpath(folder)), "")`.

PH-01, PH-02, OD-01, CT-01: the shipped `variety.conf` holds `${profile}`
and `${system_wallpapers}` tokens that `prepare_config_folder` resolves through the profile
path and the platform; the Options default source and the "Default" copyto folder come from
`known_folders()`.
"""

import re

import pytest

from variety.Util import Util

FI01 = {
    "case": ("C:\\A\\b.jpg", "c:\\a", True),
    "sibling": ("C:\\f2\\x.jpg", "C:\\f", False),
    "equal": ("C:\\f", "C:\\f\\", True),
    "nested": ("C:\\f\\g\\x.jpg", "C:/f", True),
}


@pytest.mark.parametrize("case", sorted(FI01))
def test_fi01_file_in(case):
    """FI-01: [case] True; [sibling] `C:\\f2\\x.jpg` not in `C:\\f`; [equal] a folder is in
    itself; [nested] mixed separators."""
    file, folder, want = FI01[case]
    assert Util.file_in(file, folder) is want


# ------------------------------------------------------------------ profile and system tokens

PROFILE_LINES = [
    r"^# .*scripts/set_wallpaper$",
    r"^# .*scripts/get_wallpaper$",
    r"^set_wallpaper_script = ",
    r"^get_wallpaper_script = ",
    r"^download_folder = ",
    r"^favorites_folder = ",
    r"^fetched_folder = ",
    r"^quotes_favorites_file = ",
]
SRC5 = r"^src5 = True\|folder\|"


def _conf_lines(text):
    return text.splitlines()


def _matching(lines, pattern):
    return [ln for ln in lines if re.search(pattern, ln)]


def test_ph01_shipped_conf_placeholders():
    """PH-01: the shipped `variety.conf` has no `~/.config` and no `/usr/share` line;
    `${profile}` on each of the eight profile lines; `${system_wallpapers}` on `src5`."""
    from variety_lib import varietyconfig

    with open(varietyconfig.get_data_file("config", "variety.conf"), encoding="utf8") as f:
        lines = _conf_lines(f.read())
    assert [ln for ln in lines if "~/.config" in ln or "/usr/share" in ln] == []
    for pattern in PROFILE_LINES:
        hits = _matching(lines, pattern)
        assert len(hits) == 1 and "${profile}" in hits[0], (pattern, hits)
    hits = _matching(lines, SRC5)
    assert len(hits) == 1 and hits[0].endswith("|${system_wallpapers}"), hits


def _prepare(tmp_path, monkeypatch):
    from tests.core._engine_support import _engine_cls
    from variety import profile as profile_mod
    from variety.platform.fake import FakePlatform

    for name in ("__profile_path", "__default_path", "__profiles_root"):
        monkeypatch.setattr(profile_mod, name, getattr(profile_mod, name))
    profile_mod.set_profile_path(str(tmp_path / "profile"), default=str(tmp_path / "default"),
                                 profiles=str(tmp_path / "profiles"))
    cls = _engine_cls()
    engine = cls.__new__(cls)
    engine.platform = FakePlatform(tmp_path / "fake")
    engine.prepare_config_folder()
    with open(tmp_path / "profile" / "variety.conf", encoding="utf8") as f:
        lines = _conf_lines(f.read())
    return engine, profile_mod.get_profile_path(expanded=False), lines


@pytest.mark.parametrize("case", ["profile", "system"])
def test_ph02_prepare_config_folder(case, tmp_path, monkeypatch):
    """PH-02: FakePlatform folders in `tmp_path`, empty profile: [profile] the copied
    `variety.conf` has the profile path on the eight lines; [system] `src5` holds
    FakePlatform's `system_wallpapers`."""
    engine, profile, lines = _prepare(tmp_path, monkeypatch)
    assert [ln for ln in lines if "${" in ln] == [], [ln for ln in lines if "${" in ln]
    if case == "profile":
        for pattern in PROFILE_LINES:
            hits = _matching(lines, pattern)
            assert len(hits) == 1 and profile in hits[0], (pattern, profile, hits)
    else:
        hits = _matching(lines, SRC5)
        want = engine.platform.known_folders()["system_wallpapers"]
        assert hits == ["src5 = True|folder|" + want], (hits, want)


def test_od01_options_default_source(tmp_path, monkeypatch):
    """OD-01: `Options.set_defaults()` on FakePlatform → the default folder source is
    FakePlatform `system_wallpapers` (`read()` of a file with no `[sources]` empties the
    list, so the defaults are read before any file)."""
    from tests.core._engine_support import _options
    from variety.Options import Options
    from variety.platform import get_platform

    opts = _options(tmp_path, monkeypatch, "")
    opts.set_defaults()
    folders = [s[2] for s in opts.sources if s[1] == Options.SourceType.FOLDER]
    assert folders == [get_platform().known_folders()["system_wallpapers"]], folders


def test_ct01_copyto_default(tmp_path, monkeypatch, scheduler, ui):
    """CT-01: `copyto_folder = Default` → FakePlatform `pictures`, also with
    `Util.is_home_encrypted` patched True."""
    from tests.core._engine_support import _make_engine
    from variety.platform import get_platform

    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui)
    pictures = get_platform().known_folders()["pictures"]
    got = []
    for encrypted in (False, True):
        monkeypatch.setattr(Util, "is_home_encrypted", staticmethod(lambda e=encrypted: e))
        got.append(engine.get_actual_copyto_folder("Default"))
    assert got == [pictures, pictures], (got, pictures)
