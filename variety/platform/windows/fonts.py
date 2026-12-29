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

r"""Windows `find_font_file`.

`find_font_file(family, weight, style)`: `family` passes through `fontspec.windows_family`
(`serif` → Times New Roman, `sans` → Segoe UI, `monospace` → Consolas). Candidates come from
the `Fonts` value lists of HKCU, then HKLM (`SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts`;
read only: `OpenKey`, `EnumValue`). A value name matches when, with its trailing parenthesized
technology tag (`(TrueType)`, `(OpenType)`) removed and case folded, it (or one of its faces
joined by ` & `) equals the family plus the face words: the weight word is the `fontspec`
weight with hyphens removed (`semi-bold` → `semibold`), none or `Regular` for `normal`; then
`Italic` for style `italic` or `oblique`. Value data: an absolute path is used as is; a bare
file name is joined to `%LOCALAPPDATA%\Microsoft\Windows\Fonts` (HKCU) or `%WINDIR%\Fonts`
(HKLM). The first candidate whose file exists wins; no match → None.

A hive whose `Fonts` key is absent (`FileNotFoundError` from `OpenKey`) is skipped with no log
(Windows creates the HKCU key only for a per-user font). Any other registry `OSError` → one
WARNING and None at once. `EnumValue` raising `OSError` ends that hive's list. Never raises.

`winreg` and `os.path.isfile` are read through their modules at call time, so tests replace
them by attribute.
"""

import logging
import os
import re
import winreg

from variety.core import fontspec

logger = logging.getLogger("variety.platform.windows.fonts")

FONTS_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
DEFAULT_WINDIR = "C:\\Windows"
_TAG = re.compile(r"\s*\([^()]*\)\s*$")


class _RegistryError(Exception):
    pass


def _fold(s):
    return " ".join(s.split()).casefold()


def _targets(family, weight, style):
    fam = _fold(family)
    w = "" if weight in ("normal", "regular") else weight.replace("-", "").casefold()
    italic = style in ("italic", "oblique")
    words = [x for x in (w, "italic" if italic else "") if x]
    out = {" ".join([fam] + words)}
    if not words:
        out.add(fam + " regular")
    return out


def _faces(value_name):
    return [_fold(f) for f in _TAG.sub("", value_name).split(" & ") if f.strip()]


def _bases():
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or DEFAULT_WINDIR
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    return {winreg.HKEY_CURRENT_USER: os.path.join(local, "Microsoft", "Windows", "Fonts"),
            winreg.HKEY_LOCAL_MACHINE: os.path.join(windir, "Fonts")}


def _values(hive):
    """(name, data) pairs of one hive's `Fonts` key; [] when the key is absent."""
    try:
        key = winreg.OpenKey(hive, FONTS_KEY)
    except FileNotFoundError:
        return []
    except OSError as e:
        raise _RegistryError(e) from e
    out = []
    with key:
        i = 0
        while True:
            try:
                name, data, _kind = winreg.EnumValue(key, i)
            except OSError:
                break
            out.append((name, data))
            i += 1
    return out


def find_font_file(family, weight, style):
    """Font file path for `(family, weight, style)`, or None. Never raises: no match or a
    registry error returns None."""
    try:
        targets = _targets(fontspec.windows_family(family), weight or "normal",
                           style or "normal")
        bases = _bases()
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for name, data in _values(hive):
                if not isinstance(data, str) or not data.strip():
                    continue
                if not targets.intersection(_faces(name)):
                    continue
                path = data if os.path.isabs(data) else os.path.join(bases[hive], data)
                if os.path.isfile(path):
                    return path
        return None
    except _RegistryError as e:
        logger.warning("find_font_file(%r, %r, %r): registry read failed: %s",
                       family, weight, style, e.__cause__)
        return None
    except (OSError, ValueError, TypeError, AttributeError) as e:
        logger.warning("find_font_file(%r, %r, %r): %s", family, weight, style, e)
        return None
