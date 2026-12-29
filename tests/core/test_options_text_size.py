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

"""OPT-TS: the two text-size options (`variety/Options.py:215-222`, `:373-377`,
`:692`, `:815`; `variety/data/config/variety.conf:76-77`).

Interface this suite fixes:
- `Options.text_size_system` (bool, default True): follow the Windows "Text size" setting.
  `Options.text_size_percent` (int, default 100): the program's own text size, used when
  `text_size_system` is False. `set_defaults()` sets both.
- `read()` takes `text_size_system` as the other booleans and `text_size_percent` as an
  integer clamped to 100..`TEXT_SCALE_MAX` × 100 (225; `variety/platform/base.py`
  `TEXT_SCALE_MAX`); a value that is no integer keeps the default.
- `write()` writes both keys directly after `icon`, in that order.
- The shipped `variety/data/config/variety.conf` holds `text_size_system = True` and
  `text_size_percent = 100` after `icon = Light`.
"""

from pathlib import Path

import pytest
from configobj import ConfigObj

from tests.core._engine_support import _options
from variety.Options import Options

CLONE = Path(__file__).resolve().parents[2]
SHIPPED = CLONE / "variety" / "data" / "config" / "variety.conf"


def _max_percent():
    from variety.platform.base import TEXT_SCALE_MAX

    assert TEXT_SCALE_MAX == 2.25, TEXT_SCALE_MAX
    return int(TEXT_SCALE_MAX * 100)


@pytest.mark.parametrize("case", ["defaults", "round_trip", "clamp", "bad"])
def test_opt_ts(case, tmp_path, monkeypatch):
    """OPT-TS [defaults] an empty config → True and the int 100, as `set_defaults()`; the
    shipped config holds both keys after `icon`; [round_trip] False and 175 written → read
    back equal, the two keys directly after `icon` in the written file; [clamp] 50 → 100 and
    400 → 225 (through `TEXT_SCALE_MAX`); [bad] `abc` → 100."""
    if case == "defaults":
        opts = _options(tmp_path, monkeypatch)
        assert opts.text_size_system is True
        assert type(opts.text_size_percent) is int and opts.text_size_percent == 100
        fresh = Options()
        fresh.set_defaults()
        assert (fresh.text_size_system, fresh.text_size_percent) == (True, 100)
        lines = [line.strip() for line in SHIPPED.read_text(encoding="utf8").splitlines()]
        at = lines.index("icon = Light")
        assert "text_size_system = True" in lines[at:], "shipped variety.conf"
        assert "text_size_percent = 100" in lines[at:], "shipped variety.conf"
    elif case == "round_trip":
        opts = _options(tmp_path, monkeypatch)
        opts.text_size_system, opts.text_size_percent = False, 175
        opts.write()
        keys = list(ConfigObj(opts.configfile, encoding="utf8").keys())
        at = keys.index("icon")
        assert keys[at + 1:at + 3] == ["text_size_system", "text_size_percent"], keys
        again = Options()
        again.read()
        assert again.text_size_system is False
        assert type(again.text_size_percent) is int and again.text_size_percent == 175
    elif case == "clamp":
        low = _options(tmp_path, monkeypatch, "text_size_percent = 50\n")
        assert low.text_size_percent == 100
        high = _options(tmp_path, monkeypatch, "text_size_percent = 400\n")
        assert high.text_size_percent == _max_percent() == 225
    else:
        opts = _options(tmp_path, monkeypatch, "text_size_percent = abc\n")
        assert opts.text_size_percent == 100
        assert opts.text_size_system is True
