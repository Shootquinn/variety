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

"""F-01..F-08: `variety.core.fontspec`, the Pango-free GTK font string parser.

API: `FontSpec(family, weight, style, size,
extra=())`, a frozen dataclass. `parse(s) -> FontSpec` reads Pango's grammar
from the end: an optional size, then Pango option words (styles, variants,
weights, stretches, gravities; case-insensitive); the rest, stripped of a
trailing comma, is `family`. `weight` is the Pango weight word lowercased
("regular"/"normal" → "normal"); `style` "normal" | "oblique" | "italic";
`size` int when integral, float when fractional, None when absent; a `px`
size raises `ValueError`; `extra` holds variant, stretch and gravity words as
written. `ValueError` on an empty string. `format(spec) -> str`: family,
weight and style (title case, omitted when normal), `extra`, size (`%g`).
`windows_family(family) -> str`: generic names to installed Windows families.
`Util.gtk_to_fcmatch_font` keeps its upstream signature and output (family
from `parse`, the rest of the string verbatim).

Imports are inside each test so a missing module fails each case.
"""

import pytest


def _fs():
    import importlib
    return importlib.import_module("variety.core.fontspec")


def test_f01_parse_default():
    """F-01: "Serif 70" → Serif, normal weight and style, size 70."""
    spec = _fs().parse("Serif 70")
    assert (spec.family, spec.weight, spec.style, spec.size) == ("Serif", "normal", "normal", 70)


def test_f02_style_words():
    """F-02: "Bitstream Charter Bold Italic 10" → family "Bitstream Charter", bold, italic, 10."""
    spec = _fs().parse("Bitstream Charter Bold Italic 10")
    assert (spec.family, spec.weight, spec.style, spec.size) == (
        "Bitstream Charter", "bold", "italic", 10)


@pytest.mark.parametrize("s", ["Serif 70", "Serif 30", "Bitstream Charter Bold Italic 10",
                               "Sans Bold 12"])
def test_f03_round_trip(s):
    """F-03: `format(parse(s)) == s`."""
    fs = _fs()
    assert fs.format(fs.parse(s)) == s


@pytest.mark.parametrize("family, expected", [
    ("Serif", "Times New Roman"), ("Sans", "Segoe UI"), ("Monospace", "Consolas"),
    ("Arial", "Arial")])
def test_f04_windows_family(family, expected):
    """F-04: generic family map; a concrete family passes through."""
    assert _fs().windows_family(family) == expected


def test_f05_upstream_gtk_to_fcmatch_font():
    """F-05: `Util.gtk_to_fcmatch_font` output unchanged."""
    from variety.Util import Util
    assert Util.gtk_to_fcmatch_font("Bitstream Charter Bold Italic 10") == (
        "Bitstream Charter:Bold:Italic:10", "10")


def test_f06_regular_no_size():
    """F-06: "Monospace Regular" → Monospace, normal, size None; format "Monospace"; lower case parses the same."""
    fs = _fs()
    spec = fs.parse("Monospace Regular")
    assert (spec.family, spec.weight, spec.style, spec.size) == (
        "Monospace", "normal", "normal", None)
    assert fs.format(spec) == "Monospace"
    lower = fs.parse("monospace regular")
    assert (lower.weight, lower.style, lower.size) == ("normal", "normal", None)
    assert lower.family.lower() == "monospace"


def test_f07_malformed():
    """F-07: "" → ValueError."""
    with pytest.raises(ValueError):
        _fs().parse("")


@pytest.mark.parametrize("case", ["light", "compat", "fractional"])
def test_f08_option_words_and_fractional_size(case):
    """F-08: Pango option words outside bold/italic; fractional size."""
    if case == "compat":
        from variety.Util import Util
        assert Util.gtk_to_fcmatch_font("Sans Semi-Bold Condensed 12") == (
            "Sans:Semi-Bold:Condensed:12", "12")
        return
    fs = _fs()
    if case == "light":
        spec = fs.parse("Sans Light 12")
        assert (spec.family, spec.weight, spec.style, spec.size) == ("Sans", "light", "normal", 12)
        assert fs.format(spec) == "Sans Light 12"
    else:
        spec = fs.parse("Serif 10.5")
        assert spec.size == 10.5
        assert fs.format(spec) == "Serif 10.5"


def test_fs03_producer_grammar():
    """FS-03: the strings the Qt font control
    writes (`tests/qt/test_font_control.py` FS-02 [every_written]). For the families
    `Segoe UI`, `Arial`, `Times New Roman` × the styles regular, `Bold`, `Italic`,
    `Bold Italic` × the sizes 8, 30, 70, with `s = format(spec)`: `parse(s) == spec` and
    `format(parse(s)) == s`; `s` is `<family>[ Bold][ Italic] <size>` for the first two
    families and carries Pango's comma after `Times New Roman`, whose last word is a style
    word (`pango/fonts.c:1152`, `:1744-1757` at tag `1.56.3`). `Times New Roman 8` reads as
    the family `Times New`, as Pango reads it (`:1526-1536`). A family that ends in a number
    gets the comma when no option word and no size follow. Control: `Sans 12px` raises
    `ValueError`."""
    fs = _fs()
    count, wrong = 0, []
    for family in ("Segoe UI", "Arial", "Times New Roman"):
        comma = "," if family == "Times New Roman" else ""
        for weight, style, words in (("normal", "normal", ""), ("bold", "normal", " Bold"),
                                     ("normal", "italic", " Italic"),
                                     ("bold", "italic", " Bold Italic")):
            for size in (8, 30, 70):
                spec = fs.FontSpec(family, weight, style, size)
                s = fs.format(spec)
                count += 1
                if (s != "%s%s%s %d" % (family, comma, words, size) or fs.parse(s) != spec
                        or fs.format(fs.parse(s)) != s):
                    wrong.append(s)
    assert count == 36
    assert wrong == []
    assert fs.format(fs.FontSpec("Times New Roman", "normal", "normal", 8)) == (
        "Times New Roman, 8")
    assert fs.format(fs.FontSpec("Times New Roman", "bold", "italic", 70)) == (
        "Times New Roman, Bold Italic 70")
    spec = fs.parse("Times New Roman 8")
    assert (spec.family, spec.style, spec.size) == ("Times New", "normal", 8)
    assert fs.format(spec) == "Times New 8"
    assert fs.format(fs.FontSpec("Univers 45", "normal", "normal", None)) == "Univers 45,"
    assert fs.parse("Univers 45,") == fs.FontSpec("Univers 45", "normal", "normal", None)
    assert fs.format(fs.FontSpec("Univers 45", "bold", "normal", None)) == "Univers 45 Bold"
    assert fs.format(fs.FontSpec("Univers 45", "normal", "normal", 12)) == "Univers 45 12"
    for plain in ("Serif 70", "Serif 30", "Sans 12", "Segoe UI Semi-Bold 11"):
        assert fs.format(fs.parse(plain)) == plain
    with pytest.raises(ValueError):
        fs.parse("Sans 12px")
