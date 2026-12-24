"""Pango-free GTK font strings (TP-2.4b; SE F-11; API frozen at S17).

`parse(s)` reads the grammar of `pango_font_description_from_string`
from the end: an optional size, then Pango option words, case-insensitive;
the rest, stripped of a trailing comma, is the family list. `format(spec)`
writes a spec back. `windows_family(family)` maps the generic families of
the Variety defaults to installed Windows families.

Option words copied from https://docs.gtk.org/Pango/type_func.FontDescription.from_string.html
(accessed 2026-12-03). Grammar there:
`[FAMILY-LIST] [STYLE-OPTIONS] [SIZE] [VARIATIONS] [FEATURES]`; SIZE is a
decimal number (points) or a number followed by `px` (absolute size).
Not handled here: the color words (`With-Color`, `Without-Color`),
VARIATIONS (`@axis=value`) and FEATURES (`#feature=value`); they stay in
the family.
"""

import re
from dataclasses import dataclass
from typing import Optional, Tuple, Union

__all__ = ["FontSpec", "parse", "format", "windows_family"]

STYLES = ("Normal", "Roman", "Oblique", "Italic")
VARIANTS = ("Small-Caps", "All-Small-Caps", "Petite-Caps", "All-Petite-Caps", "Unicase",
            "Title-Caps")
WEIGHTS = ("Thin", "Ultra-Light", "Extra-Light", "Light", "Semi-Light", "Demi-Light", "Book",
           "Regular", "Medium", "Semi-Bold", "Demi-Bold", "Bold", "Ultra-Bold", "Extra-Bold",
           "Heavy", "Black", "Ultra-Black", "Extra-Black")
STRETCHES = ("Ultra-Condensed", "Extra-Condensed", "Condensed", "Semi-Condensed",
             "Semi-Expanded", "Expanded", "Extra-Expanded", "Ultra-Expanded")
GRAVITIES = ("Not-Rotated", "South", "Upside-Down", "North", "Rotated-Left", "East",
             "Rotated-Right", "West")

_STYLES = {w.lower() for w in STYLES}
_WEIGHTS = {w.lower() for w in WEIGHTS}
_EXTRA = {w.lower() for w in VARIANTS + STRETCHES + GRAVITIES}
_SIZE = re.compile(r"^(\d+(?:\.\d*)?|\.\d+)(px)?$", re.IGNORECASE)

_WINDOWS_FAMILIES = {"serif": "Times New Roman", "sans": "Segoe UI", "monospace": "Consolas"}


@dataclass(frozen=True)
class FontSpec:
    family: str
    weight: str
    style: str
    size: Optional[Union[int, float]]
    extra: Tuple[str, ...] = ()


def _size(word):
    m = _SIZE.match(word)
    if not m:
        return False, None
    if m.group(2):
        raise ValueError("absolute (px) font size not supported: %r" % word)
    value = float(m.group(1))
    return True, int(value) if value.is_integer() else value


def parse(s):
    """A Pango font string → FontSpec. `ValueError` on an empty string or a `px` size."""
    words = (s or "").split()
    if not words:
        raise ValueError("empty font string")
    weight, style, size, extra = "normal", "normal", None, []

    is_size, value = _size(words[-1])
    if is_size:
        size = value
        words.pop()

    while words:
        low = words[-1].lower()
        if low in _STYLES:
            if low in ("oblique", "italic"):
                style = low
        elif low in _WEIGHTS:
            weight = "normal" if low == "regular" else low
        elif low in _EXTRA:
            extra.insert(0, words[-1])
        else:
            break
        words.pop()

    family = " ".join(words)
    if family.endswith(","):
        family = family[:-1].rstrip()
    return FontSpec(family, weight, style, size, tuple(extra))


def format(spec):
    """FontSpec → Pango font string; normal weight and style and a None size are omitted.

    The family gets Pango's trailing comma (`pango_font_description_to_string`,
    `pango/fonts.c:1744-1757` at tag 1.56.3) when its last word is an option word, or reads
    as a size while no option word and no size follow: `Times New Roman, 8`, `Univers 45,`.
    `parse` drops the comma."""
    parts = [spec.family] if spec.family else []
    last = spec.family.split()[-1].lower() if spec.family.split() else ""
    if last in _STYLES or last in _WEIGHTS or last in _EXTRA or (
            _SIZE.match(last) and spec.weight == "normal" and spec.style == "normal"
            and not spec.extra and spec.size is None):
        parts[0] += ","
    if spec.weight != "normal":
        parts.append(spec.weight.title())
    if spec.style != "normal":
        parts.append(spec.style.title())
    parts.extend(spec.extra)
    if spec.size is not None:
        parts.append("%g" % spec.size)
    return " ".join(parts)


def windows_family(family):
    """Generic family (Serif, Sans, Monospace; case-insensitive) → installed Windows family."""
    return _WINDOWS_FAMILIES.get(family.strip().lower(), family)
