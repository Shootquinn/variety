# -*- Mode: Python; coding: utf-8; indent-tabs-mode: nil; tab-width: 4 -*-
### BEGIN LICENSE
# Copyright (c) 2012, Peter Levi <peterlevi@peterlevi.com>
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
"""Pillow quote renderer (TP-6.2, `[6.2]`; AC-5; DR-14, DR-17).

`QuoteWriter.make_renderer(platform)` returns the engine's `quote_renderer`
`(quote, author, src, dst, options) -> None` (`variety/core/engine.py`). It runs on the calling
thread (the engine's set-path worker), never touches a UI toolkit and never posts to the
scheduler. Layout follows upstream `write_quote_on_surface` (PangoCairo, `07dab4c`):
- the source is scaled to fill the primary display (`Util.get_scaled_size` at the platform's
  geometry) and the trimmed offsets come from `Util.compute_trimmed_offsets`;
- wrap width `max(200, sw * quotes_width // 100) - 4 * margin`, word wrap, left aligned;
- box width `qwidth + 4 * margin` (`quotes_width` < 98) or `sw`; box height
  `qheight + aheight + 2.5 * margin`; `hpos = trimw + (sw - width) * quotes_hpos // 100`,
  `vpos` likewise; fill `quotes_bg_color` at `quotes_bg_opacity` %;
- quote at `(hpos + (width - qwidth) / 2, vpos + margin)`; author right-aligned to `qwidth`,
  `margin / 2` below the quote; with `quotes_text_shadow` a black 20 % copy at that origin and
  the text 2 px up and left of it.
Font: `options.quotes_font` through `fontspec.parse` and `platform.find_font_file`; size in
pixels `round(points * 96 / 72)` (PangoCairo's default resolution, TP-6.2); no file →
`ImageFont.load_default(size)` and one WARNING. Line height is the font's ascent + descent.
Glyphs use Pillow's BASIC layout (no `raqm` dependency, TP-6.2).
"""

import logging
import math
import os
from dataclasses import dataclass
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

from variety.core import fontspec
from variety.platform import get_platform
from variety.Util import Util

logger = logging.getLogger("variety")

MARGIN = 30
DPI = 96
DEFAULT_FONT = "Serif 30"
SHADOW_ALPHA = 0.2
SHADOW_OFFSET = 2


@dataclass(frozen=True)
class Layout:
    """One quote layout on an image of `size`. `box` is `(x, y, w, h)` of the background
    rectangle; `quote_xy` and `author_xy` are the top-left origins of the text blocks (the
    shadow origin when `quotes_text_shadow` is on)."""

    size: Tuple[int, int]
    font: object
    wrap_width: int
    lines: List[str]
    author_lines: List[str]
    line_height: int
    qwidth: int
    box: Tuple[int, int, int, int]
    quote_xy: Tuple[int, int]
    author_xy: Tuple[int, int]


def font_pixels(points):
    """Pango points → pixels at PangoCairo's default resolution (96 dpi)."""
    return int(round(points * DPI / 72.0))


def load_font(options, platform):
    """`ImageFont` for `options.quotes_font`; WARNING and `load_default(size)` when the
    platform has no file for it."""
    name = getattr(options, "quotes_font", None) or DEFAULT_FONT
    try:
        spec = fontspec.parse(name)
    except ValueError as e:
        logger.warning("quote font %r not usable (%s); using %r", name, e, DEFAULT_FONT)
        name, spec = DEFAULT_FONT, fontspec.parse(DEFAULT_FONT)
    size = font_pixels(spec.size if spec.size else fontspec.parse(DEFAULT_FONT).size)
    path = platform.find_font_file(spec.family, spec.weight, spec.style)
    if path:
        try:
            return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.BASIC)
        except OSError as e:
            logger.warning("quote font %r: cannot load %s (%s); using the default font",
                           name, path, e)
            return ImageFont.load_default(size)
    logger.warning("quote font %r: no font file; using the default font", name)
    return ImageFont.load_default(size)


def _wrap(text, font, width):
    """Greedy word wrap of each paragraph to `width` pixels (Pango WRAP_WORD: a word wider
    than the width stays whole on its own line)."""
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            trial = word if not line else line + " " + word
            if line and font.getlength(trial) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def _block_width(lines, font):
    return int(math.ceil(max((font.getlength(line) for line in lines), default=0)))


def _metrics(font):
    ascent, descent = font.getmetrics()
    return ascent + descent


class QuoteWriter:
    @staticmethod
    def scaled_size(image_size, screen_size):
        """Upstream `Util.get_scaled_size` with the screen size given: fill the screen,
        keep the aspect."""
        iw, ih = image_size
        screen_w, screen_h = screen_size
        if float(screen_w) / screen_h > float(iw) / ih:
            return screen_w, int(round(ih * float(screen_w) / iw))
        return int(round(iw * float(screen_h) / ih)), screen_h

    @staticmethod
    def screen_size(platform):
        w, h = platform.display_geometry().primary
        return int(w), int(h)

    @staticmethod
    def layout(size, quote, author, options, platform, *, wrap_width=None, margin=MARGIN):
        sw, sh = QuoteWriter.screen_size(platform)
        trimw, trimh = Util.compute_trimmed_offsets(tuple(size), (sw, sh))
        font = load_font(options, platform)

        width = max(200, sw * options.quotes_width // 100)
        if wrap_width is None:
            wrap_width = width - 4 * margin
        lines = _wrap(quote, font, wrap_width)
        lh = _metrics(font)
        qwidth = _block_width(lines, font)
        qheight = lh * len(lines)
        width = qwidth + 4 * margin if options.quotes_width < 98 else sw

        author_lines = _wrap(author, font, qwidth) if author else []
        aheight = lh * len(author_lines)
        height = qheight + aheight + 2.5 * margin

        hpos = trimw + (sw - width) * options.quotes_hpos // 100
        vpos = trimh + (sh - height) * options.quotes_vpos // 100
        x0 = hpos + (width - qwidth) / 2
        return Layout(
            size=tuple(size),
            font=font,
            wrap_width=int(wrap_width),
            lines=lines,
            author_lines=author_lines,
            line_height=lh,
            qwidth=qwidth,
            box=(int(hpos), int(vpos), int(width), int(round(height))),
            quote_xy=(int(round(x0)), int(round(vpos + margin))),
            author_xy=(int(round(x0)), int(round(vpos + margin + qheight + margin / 2))),
        )

    @staticmethod
    def _text_mask(layout, offset):
        """L mask of the quote and author glyphs, origins moved by `offset`."""
        mask = Image.new("L", layout.size, 0)
        draw = ImageDraw.Draw(mask)
        dx, dy = offset
        qx, qy = layout.quote_xy
        for i, line in enumerate(layout.lines):
            draw.text((qx + dx, qy + dy + i * layout.line_height), line, fill=255,
                      font=layout.font)
        ax, ay = layout.author_xy
        for i, line in enumerate(layout.author_lines):
            right = ax + layout.qwidth - layout.font.getlength(line)
            draw.text((int(round(right)) + dx, ay + dy + i * layout.line_height), line,
                      fill=255, font=layout.font)
        return mask

    @staticmethod
    def _ink(base, mask, rgb, alpha):
        layer = Image.new("RGBA", base.size, tuple(rgb) + (0,))
        if alpha >= 1:
            layer.putalpha(mask)
        else:
            layer.putalpha(mask.point(lambda v: int(round(v * alpha))))
        base.alpha_composite(layer)

    @staticmethod
    def draw(image, layout, options):
        """A new RGB image: `image` with the box, the optional shadow and the text."""
        base = image.convert("RGBA")
        if base.size != layout.size:
            raise ValueError("image size %s != layout size %s" % (base.size, layout.size))
        x, y, w, h = layout.box
        opacity = max(0, min(100, options.quotes_bg_opacity))
        alpha = int(round(255 * opacity / 100.0))
        if alpha and w > 0 and h > 0:
            box = Image.new("RGBA", base.size, (0, 0, 0, 0))
            ImageDraw.Draw(box).rectangle(
                (x, y, x + w - 1, y + h - 1), fill=tuple(options.quotes_bg_color) + (alpha,))
            base.alpha_composite(box)
        offset = (0, 0)
        if options.quotes_text_shadow:
            QuoteWriter._ink(base, QuoteWriter._text_mask(layout, (0, 0)), (0, 0, 0),
                             SHADOW_ALPHA)
            offset = (-SHADOW_OFFSET, -SHADOW_OFFSET)
        QuoteWriter._ink(base, QuoteWriter._text_mask(layout, offset),
                         options.quotes_text_color, 1)
        return base.convert("RGB")

    @staticmethod
    def render(platform, quote, author, src, dst, options):
        """Open `src`, scale it to fill the platform's primary display, draw, save `dst`
        (format by extension; JPEG at quality 100, as upstream)."""
        with Image.open(src) as im:
            image = im.convert("RGB")
        size = QuoteWriter.scaled_size(image.size, QuoteWriter.screen_size(platform))
        if image.size != size:
            image = image.resize(size, Image.Resampling.BILINEAR)
        lay = QuoteWriter.layout(size, quote, author, options, platform)
        out = QuoteWriter.draw(image, lay, options)
        ext = os.path.splitext(dst)[1].lower()
        if ext in (".jpg", ".jpeg"):
            out.save(dst, quality=100)
        else:
            out.save(dst)

    @staticmethod
    def write_quote(quote, author, infile, outfile, options=None):
        """Upstream signature, kept for the GTK window (`VarietyWindow.py:290`): renders on
        the calling thread through `get_platform()`."""
        QuoteWriter.render(get_platform(), quote, author, infile, outfile, options)

    @staticmethod
    def make_renderer(platform):
        """The engine's `quote_renderer` bound to `platform`."""

        def quote_renderer(quote, author, src, dst, options):
            QuoteWriter.render(platform, quote, author, src, dst, options)

        return quote_renderer
