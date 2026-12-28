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

"""ImagingMixin: the imaging pipeline of VarietyEngine.

`class VarietyEngine(ImagingMixin, ...)`. The CSV `core/imaging`
methods (`tests/core/method_allocation.csv`) come from the GTK window
with their bodies and run with the engine as `self`. Named edits:
ImageMagick from `self.platform.tool_path("magick")`;
None runs no magick command and logs one WARNING per call
(DL-17); `self.platform.subprocess_kwargs()`
on each of the four magick runs; clock font files from
`self.platform.find_font_file`, keyed by `fontspec.parse` of the GTK font
option; a font placeholder with no file means no clock command and no run
(DL-3); display geometry and the Pictures folder from `self.platform`;
filter placeholders replaced inside each token after
`shlex.split` (DL-19); quotes drawn by the injected `self.quote_renderer`, one
WARNING per engine when it is None.

Mixin bodies read engine fields (`options`, `platform`, `filters`, ...); the
class name matches pylint's default `mixin-class-rgx`, and IM-04
checks that each `self.<name>(...)` call names an engine member.
This module does not import `variety.core.engine`.
"""

import logging
import os
import random
import re
import shlex
import shutil
import subprocess
import time
from typing import List

from variety.core import fontspec
from variety.plugins.IDisplayModesPlugin import DisplayMode, IDisplayModesPlugin
from variety.Util import Util

logger = logging.getLogger("variety")


class ImagingMixin:
    """Imaging methods of `VarietyEngine` (filters, clock, display mode, auto-rotate,
    quote, copy-to). Owner thread or the set-path worker, as upstream."""

    def get_magick_cmd(self):
        """Path of ImageMagick's `magick` from the platform, or None with one WARNING
        (DL-17: no `convert` fallback; on Windows it is System32's FAT-to-NTFS tool)."""
        magick = self.platform.tool_path("magick")
        if magick is None:
            logger.warning("ImageMagick not found: no magick command runs")
        return magick

    def build_imagemagick_filter_cmd(self, filename, target_file):
        if not self.filters:
            return None

        filter_str = random.choice(self.filters).strip()
        if not filter_str:
            return None
        magick = self.get_magick_cmd()
        if magick is None:
            return None

        w, h = self.platform.display_geometry().primary
        args = [magick, filename, "-scale", f"{w}x{h}^"]

        logger.info(lambda: f"Applying filter: {filter_str}")
        # Placeholders replaced inside each token AFTER the split (DL-19): a path with
        # backslashes or spaces stays one token, verbatim
        basename = os.path.basename(filename)
        args.extend(
            token.replace("%FILEPATH%", filename).replace("%FILENAME%", basename)
            for token in shlex.split(filter_str)
        )

        args.append(target_file)

        logger.info(lambda: f"ImageMagick args: {args}")
        return args

    def build_imagemagick_clock_cmd(self, filename, target_file):
        if not (self.options.clock_enabled and self.options.clock_filter.strip()):
            return None
        magick = self.get_magick_cmd()
        if magick is None:
            return None

        w, h = self.platform.display_geometry().primary

        cmd = [magick, filename, "-scale", f"{w}x{h}^"]

        hoffset, voffset = Util.compute_trimmed_offsets(Util.get_size(filename), (w, h))
        clock_filter = self.options.clock_filter
        clock_filter = ImagingMixin.replace_clock_filter_offsets(clock_filter, hoffset, voffset)
        clock_filter = self.replace_clock_filter_fonts(clock_filter)
        if clock_filter is None:
            return None
        # this should always be called last to keep the clock as close as possible to real time
        clock_filter = time.strftime(clock_filter, time.localtime())

        logger.info(lambda: f"Applying clock filter: {clock_filter}")
        cmd.extend(shlex.split(clock_filter))
        cmd.append(target_file)

        logger.info(lambda: f"ImageMagick clock args: {cmd}")
        return cmd

    def resolve_font_path(self, font_name):
        spec = fontspec.parse(font_name)
        font_file = self.platform.find_font_file(spec.family, spec.weight, spec.style)
        if font_file is None:
            logger.warning(lambda: f"Could not find font {font_name!r}.")
        return font_file

    def replace_clock_filter_fonts(self, clock_filter):
        _clock_font_name, clock_font_size = Util.gtk_to_fcmatch_font(self.options.clock_font)
        clock_font_file = self.resolve_font_path(self.options.clock_font)
        _date_font_name, date_font_size = Util.gtk_to_fcmatch_font(self.options.clock_date_font)
        date_font_file = self.resolve_font_path(self.options.clock_date_font)
        if (clock_font_file is None and "%CLOCK_FONT_FILE" in clock_filter) or (
            date_font_file is None and "%DATE_FONT_FILE" in clock_filter
        ):
            return None
        clock_filter = clock_filter.replace("%CLOCK_FONT_FILE", clock_font_file or "")
        clock_filter = clock_filter.replace("%CLOCK_FONT_SIZE", clock_font_size)
        clock_filter = clock_filter.replace("%DATE_FONT_FILE", date_font_file or "")
        clock_filter = clock_filter.replace("%DATE_FONT_SIZE", date_font_size)
        return clock_filter

    @staticmethod
    def replace_clock_filter_offsets(filter, hoffset, voffset):
        def hrepl(m):
            return str(hoffset + int(m.group(1)))

        def vrepl(m):
            return str(voffset + int(m.group(1)))

        # Accept signed offsets ([%HOFFSET+58], [%HOFFSET-3]): anything left
        # unmatched here reaches time.strftime(), which eats the "%H"/"%V" and
        # silently corrupts the filter (e.g. "[15OFFSET-3]" at 15:00).
        filter = re.sub(r"\[\%HOFFSET([+-]\d+)\]", hrepl, filter)
        filter = re.sub(r"\[\%VOFFSET([+-]\d+)\]", vrepl, filter)
        return filter

    def write_filtered_wallpaper_origin(self, filename):
        if not filename:
            return
        try:
            with open(
                os.path.join(self.wallpaper_folder, "wallpaper.jpg.txt"), "w", encoding="utf8"
            ) as f:
                f.write(filename)
        except Exception:
            logger.exception(lambda: "Cannot write wallpaper.jpg.txt")

    def apply_filters(self, to_set, refresh_level):
        try:
            if self.filters:
                # don't run the filter command when the refresh level is clock or quotes only,
                # use the previous filtered image otherwise
                if (
                    refresh_level
                    in [
                        self.RefreshLevel.ALL,
                        self.RefreshLevel.FILTERS_AND_TEXTS,
                    ]
                    or not self.post_filter_filename
                ):
                    self.post_filter_filename = to_set
                    target_file = os.path.join(
                        self.wallpaper_folder, f"wallpaper-filter-{Util.random_hash()}.jpg"
                    )

                    cmd = self.build_imagemagick_filter_cmd(to_set, target_file)
                    if cmd:
                        result = subprocess.run(cmd, check=False, **self.platform.subprocess_kwargs())
                        if result.returncode == 0:
                            to_set = target_file
                            self.post_filter_filename = to_set
                        else:
                            logger.warning(
                                lambda: "Could not execute filter magick command. "
                                f"Missing ImageMagick or bad filter defined? Exit code: {result.returncode}"
                            )

                else:
                    to_set = self.post_filter_filename
            return to_set
        except Exception:
            logger.exception(lambda: "Could not apply filters:")
            return to_set

    def apply_auto_rotate(self, to_set):
        try:
            if self.options.wallpaper_auto_rotate:
                magick = self.get_magick_cmd()
                if magick is None:
                    return to_set
                target_file = os.path.join(
                    self.wallpaper_folder, "wallpaper-auto-rotated-%s.jpg" % Util.random_hash()
                )
                cmd = [magick, to_set, "-auto-orient", target_file]
                logger.info(lambda: f"ImageMagick auto-rotate cmd: {cmd}")

                result = subprocess.run(cmd, check=False, **self.platform.subprocess_kwargs())
                if result.returncode == 0:
                    to_set = target_file
                else:
                    logger.warning(
                        lambda: "Could not execute auto-orient magick command. "
                        f"Missing ImageMagick? Exit code: {result.returncode}"
                    )
            return to_set
        except Exception:
            logger.exception(lambda: "Could not apply auto-orient:")
            return to_set

    def get_display_modes(self) -> List[DisplayMode]:
        if not hasattr(self, "display_modes_cache"):
            modes = []
            for plugin in self.jumble.get_plugins(clazz=IDisplayModesPlugin):
                for m in plugin["plugin"].display_modes():
                    modes.append((m, plugin["plugin"].order()))
            modes.sort(key=lambda m: m[1])
            self.display_modes_cache = [m[0] for m in modes]
        return getattr(self, "display_modes_cache")

    def apply_display_mode(self, to_set):
        try:
            mode = "os"
            modes = [
                x for x in self.get_display_modes() if x.id == self.options.wallpaper_display_mode
            ]
            if modes:
                mode_data = modes[0].fn(to_set)
                if mode_data.fixed_image_path:
                    return mode_data.fixed_image_path, mode_data.set_wallpaper_param
                if not mode_data.imagemagick_cmd:
                    return to_set, mode_data.set_wallpaper_param
                magick = self.get_magick_cmd()
                if magick is None:
                    return to_set, "os"
                target_file = os.path.join(
                    self.wallpaper_folder, "wallpaper-zoomed-%s.jpg" % Util.random_hash()
                )
                cmd = [magick, to_set, *shlex.split(mode_data.imagemagick_cmd), target_file]
                logger.info(lambda: f"ImageMagick display mode cmd: {cmd}")

                result = subprocess.run(cmd, check=False, **self.platform.subprocess_kwargs())
                if result.returncode == 0:
                    return target_file, mode
                logger.warning(
                    lambda: "Could not execute auto-orient magick command. "
                    f"Missing ImageMagick? Exit code: {result.returncode}"
                )
                return to_set, "os"
            return to_set, mode
        except Exception:
            logger.exception(lambda: "Could not apply display mode logic:")
            return to_set, "os"

    def apply_quote(self, to_set):
        try:
            if self.options.quotes_enabled and self.quote:
                if self.quote_renderer is None:
                    if not self._quote_renderer_warned:
                        self._quote_renderer_warned = True
                        logger.warning(lambda: "no quote renderer; quotes are not drawn")
                    return to_set
                quote_outfile = os.path.join(
                    self.wallpaper_folder, "wallpaper-quote-%s.jpg" % Util.random_hash()
                )
                self.quote_renderer(
                    self.quote["quote"],
                    self.quote.get("author", None),
                    to_set,
                    quote_outfile,
                    self.options,
                )
                to_set = quote_outfile
            return to_set
        except Exception:
            logger.exception(lambda: "Could not apply quote:")
            return to_set

    def apply_clock(self, to_set):
        try:
            if self.options.clock_enabled:
                target_file = os.path.join(
                    self.wallpaper_folder, "wallpaper-clock-%s.jpg" % Util.random_hash()
                )
                cmd = self.build_imagemagick_clock_cmd(to_set, target_file)
                if cmd is None:
                    return to_set
                result = subprocess.run(cmd, check=False, **self.platform.subprocess_kwargs())
                if result.returncode == 0:
                    to_set = target_file
                else:
                    logger.warning(
                        lambda: "Could not execute clock magick command. "
                        f"Missing ImageMagick or bad filter defined? Exit code: {result.returncode}"
                    )
            return to_set
        except Exception:
            logger.exception(lambda: "Could not apply clock:")
            return to_set

    def apply_copyto_operation(self, to_set):
        if self.options.copyto_enabled:
            folder = self.get_actual_copyto_folder()
            target_fname = "variety-copied-wallpaper-%s%s" % (
                Util.random_hash(),
                os.path.splitext(to_set)[1],
            )
            target_file = os.path.join(folder, target_fname)
            self.cleanup_old_wallpapers(folder, "variety-copied-wallpaper")
            try:
                shutil.copy(to_set, target_file)
                os.chmod(
                    target_file, 0o644
                )  # Read permissions for everyone, write - for the current user
                to_set = target_file
            except Exception:
                logger.exception(
                    lambda: "Could not copy file %s to copyto folder %s. "
                    "Using it from original locations, so LightDM might not be able to use it."
                    % (to_set, folder)
                )
        return to_set

    def get_actual_copyto_folder(self, option=None):
        option = option or self.options.copyto_folder
        if option == "Default":
            # the pictures folder (known_folders()["pictures"]); the upstream
            # is_home_encrypted -> /usr/share/backgrounds branch is removed
            return self.platform.known_folders()["pictures"]
        else:
            return os.path.normpath(option)
