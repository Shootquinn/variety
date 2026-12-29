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

"""Options read and write (13 cases). All INV; DELTAS.md records each change.

Options are built by `_subject.make_options` (configfile under tmp_path; home
`<tmp_path>/home` in forward slashes unless a test calls `set_home` first).
"""

import json
import logging
import os
import re

import pytest
from configobj import ConfigObj

from tests.characterization import _subject
from variety.Options import Options

SHIPPED_CONF = _subject.CLONE / "variety" / "data" / "config" / "variety.conf"
SNAPSHOT = _subject.FIXTURES / "options_snapshot.json"

# md5 is in Options.OUTDATED_HASHES["clock_filter"] (a565a0c3...): the clock filter
# shipped before d112074 (`git show d112074^:data/config/variety.conf`).
OUTDATED_CLOCK_FILTER = (
    "-density 100 -font `fc-match -f '%{file[0]}' '%CLOCK_FONT_NAME'` -pointsize %CLOCK_FONT_SIZE "
    "-gravity SouthEast -fill '#00000044' -annotate 0x0+[%HOFFSET+58]+[%VOFFSET+108] '%H:%M' "
    "-fill white -annotate 0x0+[%HOFFSET+60]+[%VOFFSET+110] '%H:%M' "
    "-font `fc-match -f '%{file[0]}' '%DATE_FONT_NAME'` -pointsize %DATE_FONT_SIZE "
    "-fill '#00000044' -annotate 0x0+[%HOFFSET+58]+[%VOFFSET+58] '%A, %B %d' "
    "-fill white -annotate 0x0+[%HOFFSET+60]+[%VOFFSET+60] '%A, %B %d'"
)

# Keys Options.write() emits (Options.py:766-871), in write order.
WRITTEN_TOP_LEVEL = [
    "change_enabled", "change_on_start", "change_interval", "internet_enabled", "safe_mode",
    "change_lock_screen", "set_wallpaper_script", "get_wallpaper_script", "download_folder",
    "download_preference_ratio", "quota_enabled", "quota_size", "wallhaven_api_key",
    "favorites_folder", "favorites_operations", "wallpaper_auto_rotate", "wallpaper_display_mode",
    "fetched_folder", "clipboard_enabled", "clipboard_use_whitelist", "clipboard_hosts", "icon",
    "text_size_system", "text_size_percent",
    "desired_color_enabled", "desired_color", "min_size_enabled", "min_size",
    "use_landscape_enabled", "lightness_enabled", "lightness_mode", "min_rating_enabled",
    "min_rating", "name_regex_enabled", "name_regex", "smart_notice_shown",
    "smart_register_shown", "stats_notice_shown", "smart_enabled", "sync_enabled",
    "stats_enabled", "copyto_enabled", "copyto_folder", "clock_enabled", "clock_filter",
    "clock_font", "clock_date_font", "quotes_enabled", "quotes_font", "quotes_text_color",
    "quotes_bg_color", "quotes_bg_opacity", "quotes_text_shadow", "quotes_disabled_sources",
    "quotes_tags", "quotes_authors", "quotes_change_enabled", "quotes_change_interval",
    "quotes_width", "quotes_hpos", "quotes_vpos", "quotes_max_length", "quotes_favorites_file",
    "quotes_unix_cmd", "slideshow_sources_enabled", "slideshow_favorites_enabled",
    "slideshow_downloads_enabled", "slideshow_custom_enabled", "slideshow_custom_folder",
    "slideshow_sort_order", "slideshow_monitor", "slideshow_mode", "slideshow_seconds",
    "slideshow_fade", "slideshow_zoom", "slideshow_pan", "sources", "filters",
]


@pytest.fixture(autouse=True)
def _registries():
    _subject.isolate_option_registries()


def _shipped_text():
    """The shipped variety.conf as prepare_config_folder writes it for the default profile on
    upstream's paths. The shipped file holds `${profile}` and `${system_wallpapers}` tokens
    (DL-16); their upstream values give back the text the snapshot was taken from."""
    with open(SHIPPED_CONF, encoding="utf8", newline="") as f:
        text = f.read()
    return text.replace("${profile}", "~/.config/variety/").replace(
        "${system_wallpapers}", "/usr/share/backgrounds")


def _attrs(opts, home=None):
    """vars(opts) as JSON data (tuples -> lists); `home` in strings -> '<HOME>'."""
    data = json.loads(json.dumps(vars(opts)))

    def sub(v):
        if isinstance(v, str):
            return v.replace(home, "<HOME>") if home else v
        if isinstance(v, list):
            return [sub(x) for x in v]
        if isinstance(v, dict):
            return {k: sub(x) for k, x in v.items()}
        return v

    return sub(data)


def _home():
    return os.path.expanduser("~")


# ------------------------------------------------------------------ O-01..O-04


def test_o01_shipped_conf_snapshot():
    opts = _subject.make_options(_shipped_text())
    expected = json.loads(SNAPSHOT.read_text(encoding="utf8"))
    assert _attrs(opts, _home()) == expected


def test_o02_write_read_round_trip():
    first = _subject.make_options(_shipped_text())
    first.write()
    second = _subject.make_options()
    assert _attrs(second) == _attrs(first)


def test_o03_written_key_set():
    opts = _subject.make_options()
    opts.write()
    config = ConfigObj(opts.configfile, encoding="utf8")
    assert list(config.keys()) == WRITTEN_TOP_LEVEL
    assert (list(config["sources"].keys()), list(config["filters"].keys())) == (
        ["src%d" % i for i in range(1, len(opts.sources) + 1)],
        ["filter%d" % i for i in range(1, len(opts.filters) + 1)],
    )
    assert (len(opts.sources), len(opts.filters)) == (2, 8)


def test_o04_missing_file_gives_defaults():
    opts = _subject.make_options()
    defaults = _subject.make_options(read=False)
    defaults.set_defaults()
    got, want = _attrs(opts), _attrs(defaults)
    for key in ("sources", "filters"):
        got.pop(key), want.pop(key)
    assert not os.path.exists(opts.configfile)
    assert got == want
    assert opts.sources == [[False, "favorites", "The Favorites folder"], [True, "fetched", "The Fetched folder"]]


# ------------------------------------------------------------------ O-05..O-08


def test_o05_change_interval_clamped():
    assert _subject.make_options("change_interval = 3\n").change_interval == 5


def test_o06_change_interval_non_integer_default_kept():
    assert _subject.make_options("change_interval = soon\n").change_interval == 300


def test_o07_favorites_operations_parsed():
    opts = _subject.make_options("favorites_operations = a:copy;b:move\n")
    assert opts.favorites_operations == [["a", "copy"], ["b", "move"]]


def test_o08_favorites_operations_drive_colon_kept():
    """INV (DL-11): the pair splits at its last colon only."""
    opts = _subject.make_options("favorites_operations = C:\\x:copy\n")
    assert opts.favorites_operations == [["C:\\x", "copy"]]


# ------------------------------------------------------------------ O-09 (2)


def test_o09_parse_source_and_filter():
    assert (
        Options.parse_source("True|folder|C:/pics"),
        Options.parse_source(" off|image|C:/a.jpg "),
        Options.parse_filter("yes|Grayscale|-type Grayscale"),
        Options.parse_filter("False|Keep original|"),
    ) == (
        [True, "folder", "C:/pics"],
        [False, "image", "C:/a.jpg"],
        [True, "Grayscale", "-type Grayscale"],
        [False, "Keep original", ""],
    )


def test_o09_parse_autosources_skips_present_type():
    opts = _subject.make_options(read=False)
    opts.sources = [[True, "favorites", "custom location"]]
    opts.parse_autosources()
    assert opts.sources == [[True, "favorites", "custom location"], [True, "fetched", "The Fetched folder"]]


# ------------------------------------------------------------------ O-10, O-11


def test_o10_fix_outdated_deletes_outdated_value():
    opts = _subject.make_options(read=False)
    config = {"clock_filter": OUTDATED_CLOCK_FILTER, "clock_font": "Serif 70"}
    current = {"clock_filter": "-density 100", "clock_font": "Serif 70"}
    assert (opts.fix_outdated(config), config) == (True, {"clock_font": "Serif 70"})
    assert (opts.fix_outdated(current), current) == (False, {"clock_filter": "-density 100", "clock_font": "Serif 70"})


def test_o11_set_options_writes_key_keeps_others():
    opts = _subject.make_options("change_interval = 600\nicon = Dark\n")
    Options.set_options([("icon", "Light")])
    config = ConfigObj(opts.configfile, encoding="utf8")
    assert dict(config) == {"change_interval": "600", "icon": "Light"}


# ------------------------------------------------------------------ O-12 (1)


def test_o12_write_with_native_home_writes(tmp_path, caplog):
    """INV (DL-8; formerly `..._writes_nothing`): with a
    native home `collapseuser` no longer raises inside write()'s try (:766); the file is
    rewritten holding the two changed values and the collapsed download folder, the native
    home appears in neither form, and no ERROR is logged."""
    home = tmp_path / "Users" / "charuser"  # `\\U` broke the unescaped regex before DL-7
    home.mkdir(parents=True)
    _subject.set_home(str(home))
    opts = _subject.make_options("change_interval = 600\n")
    opts.change_interval = 900
    opts.icon = "Dark"
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger="variety"):
        opts.write()
    data = open(opts.configfile, "rb").read()
    lines = data.split(b"\n")
    want = (b"change_interval = 900", b"icon = Dark", b"download_folder = ~/.config/variety/Downloaded")
    assert [w in lines for w in want] == [True, True, True], data
    native = str(home).encode("utf-8")
    assert (native in data, native.replace(b"\\", b"/") in data) == (False, False), data
    # Upstream logs a lambda. SafeLogger (variety/__init__.py) resolves it only if the
    # "variety" logger was created after `import variety`; in a full run another module
    # may create it first, so the lambda is resolved here either way.
    records = [(r.name, r.msg() if callable(r.msg) else r.getMessage(), r.exc_info[0] if r.exc_info else None)
               for r in caplog.records if r.name == "variety" and r.levelno >= logging.ERROR]
    assert records == []
