"""CommandsMixin: the command surface of VarietyEngine (TP-3.2, DR-2d; [3.2b1] platform routing).

`class VarietyEngine(ImagingMixin, CommandsMixin)` (S6r binding). The CSV
`core/commands` methods (`tests/core/method_allocation.csv`) move here from the
GTK window with their bodies and run with the engine as `self`. [3.2b1] moves
the 13 Platform-routed commands and `get_desktop_wallpaper` /
`set_desktop_wallpaper` (SWE S10, C-35). Named edits: `xdg-open` →
`self.platform.open_path`; `webbrowser.open_new_tab` → `self.platform.open_url`;
`Gio.File.trash` → `self.platform.trash`; the thumbs view through
`self.ui_port.thumbs_remove`; the config dialog through `self.ui_port.alert`
and `gedit` → `self.platform.edit_file` on a worker, `reload_config` posted
to the owner (CM-08); the autostart desktop file → `self.platform.set_autostart`;
the slideshow runs `tool_path("variety-slideshow")` only when it is found and
`capabilities().slideshow` is True; the wallpaper hook and backend live in
`Platform.set_wallpaper` / `get_wallpaper` / `set_lock_screen` (Design Notes,
Hook precedence). [3.2b2] adds `query` / `dispatch`.

Mixin bodies read engine fields (`options`, `platform`, `scheduler`, ...); the
class name matches pylint's default `mixin-class-rgx` (MX-1), and CM-09
checks that each `self.<name>(...)` call names an engine member (S8 F-14).
This module does not import `variety.core.engine`.
"""

import logging
import os
import subprocess
import threading
import urllib.parse

from variety.Options import Options
from variety.profile import get_profile_path
from variety.Util import Util, _

logger = logging.getLogger("variety")


class CommandsMixin:
    """Command methods of `VarietyEngine`. Owner thread, except `set_desktop_wallpaper` and
    `get_desktop_wallpaper`, which run on the set-path worker (and once on the start path)."""

    def open_folder(self, file=None):
        if not file:
            file = self.current
        if file:
            self.platform.open_path(os.path.dirname(file))

    def open_file(self, file=None):
        if not file:
            file = self.current
        if file:
            self.platform.open_path(os.path.realpath(file))

    def on_show_origin(self):
        if self.url:
            logger.info(lambda: "Opening url: " + self.url)
            self.platform.open_url(self.url)
        else:
            self.open_folder()

    def on_show_author(self):
        if hasattr(self, "author_url") and self.author_url:
            logger.info(lambda: "Opening url: " + self.author_url)
            self.platform.open_url(self.author_url)

    def move_to_trash(self, file=None, *, manual=False):
        try:
            if not file:
                file = self.current
            if not file:
                return
            if self.url:
                self.ban_url(self.url)

            if not os.access(file, os.W_OK):
                self.show_notification(
                    _("Cannot delete"),
                    _("You don't have permissions to delete %s to Trash.") % file,
                )
            else:
                if self.current == file:
                    self.next_wallpaper(manual=manual)

                self.remove_from_queues(file)
                self.prepare_event.set()

                self.ui_port.thumbs_remove(file)

                def _go():
                    try:
                        ok = self.platform.trash(file)
                    except Exception:
                        logger.exception("Platform.trash failed with exception")
                        ok = False

                    if not ok:
                        logger.error("Platform.trash failed")
                        self.show_notification(
                            _("Cannot delete"),
                            _("Deleting to trash failed, check variety.log for more information."),
                        )

                self.scheduler.call_soon(_go)
        except Exception:
            logger.exception(lambda: "Exception in move_to_trash")

    def edit_prefs_file(self):
        self.ui_port.alert(
            "Edit config file",
            _(
                "I will open an editor with the config file and apply the changes after you save and close the editor."
            ),
        )

        def _edit():
            self.platform.edit_file(os.path.join(self.config_folder, "variety.conf"))
            self.scheduler.call_soon(self.reload_config)

        self._start_thread(threading.Thread(target=_edit, name="edit_prefs_file", daemon=True))

    def get_desktop_wallpaper(self):
        try:
            file = self.platform.get_wallpaper(script=self.options.get_wallpaper_script)

            if not file:
                return None

            if file[0] == file[-1] == "'" or file[0] == file[-1] == '"':
                file = file[1:-1]

            file = file.replace("file://", "")
            return file
        except Exception:
            logger.exception(lambda: "Could not get current wallpaper")
            return None

    def set_desktop_wallpaper(self, wallpaper, original_file, refresh_level, display_mode, lock_screen=False):
        script = self.options.set_lock_screen_script if lock_screen else self.options.set_wallpaper_script
        auto = (
            "manual"
            if not self.auto_changed
            else ("auto" if refresh_level == self.RefreshLevel.ALL else "refresh")
        )
        logger.debug(
            lambda: "Setting wallpaper with parameters: %s, %s, %s, %s"
            % (wallpaper, auto, original_file, display_mode)
        )
        try:
            if lock_screen:
                self.platform.set_lock_screen(
                    wallpaper, display_mode, auto=auto, original=original_file, script=script
                )
            else:
                self.platform.set_wallpaper(
                    wallpaper, display_mode, auto=auto, original=original_file, script=script
                )
        except ValueError:
            logger.exception(lambda: "Could not apply wallpaper with display mode %s" % display_mode)

    def quote_view_favorites(self):
        if os.path.isfile(self.options.quotes_favorites_file):
            self.platform.open_path(self.options.quotes_favorites_file)

    def view_quote(self):
        if self.quote and self.quote.get("link", None):
            self.platform.open_url(self.quote["link"])

    def google_quote_text(self):
        if self.quote and self.quote["quote"]:
            url = "https://google.com/search?q=" + urllib.parse.quote_plus(
                self.quote["quote"].encode("utf8")
            )
            self.platform.open_url(url)

    def google_quote_author(self):
        if self.quote and self.quote["author"]:
            url = "https://google.com/search?q=" + urllib.parse.quote_plus(
                self.quote["author"].encode("utf8")
            )
            self.platform.open_url(url)

    def google_image_search(self):
        if self.image_url:
            url = (
                "https://www.google.com/searchbyimage?safe=off&image_url="
                + urllib.parse.quote_plus(self.image_url.encode("utf8"))
            )
            self.platform.open_url(url)

    def create_autostart_entry(self):
        try:
            profile = get_profile_path()
            should_notify = not self.platform.get_autostart(profile)

            self.platform.set_autostart(True, profile)

            if should_notify:
                self.show_notification(
                    _("Variety: Created autostart desktop entry"),
                    _(
                        "We created a new desktop entry in ~/.config/autostart. "
                        "Variety should start automatically on next login."
                    ),
                )
        except Exception:
            logger.exception(lambda: "Error while creating autostart desktop entry")
            self.show_notification(
                _("Could not create autostart entry"),
                _(
                    "An error occurred while creating the autostart desktop entry\n"
                    "Please run from a terminal with the -v flag and try again."
                ),
            )

    def on_start_slideshow(self):
        slideshow = self.platform.tool_path("variety-slideshow")
        if not slideshow or not self.platform.capabilities().slideshow:
            logger.info(lambda: "Slideshow is not available on this platform")
            return
        kwargs = self.platform.subprocess_kwargs()

        def _go():
            try:
                if self.options.slideshow_mode.lower() != "window":
                    subprocess.call(["killall", "-9", "variety-slideshow"], **kwargs)

                args = [slideshow]
                args += ["--seconds", str(self.options.slideshow_seconds)]
                args += ["--fade", str(self.options.slideshow_fade)]
                args += ["--zoom", str(self.options.slideshow_zoom)]
                args += ["--pan", str(self.options.slideshow_pan)]
                if "," in self.options.slideshow_sort_order.lower():
                    sort = self.options.slideshow_sort_order.lower().split(",")[0]
                    order = self.options.slideshow_sort_order.lower().split(",")[1]
                else:
                    sort = self.options.slideshow_sort_order.lower()
                    order = "asc"
                args += ["--sort", sort]
                args += ["--order", order]
                args += ["--mode", self.options.slideshow_mode.lower()]

                images = []
                folders = []
                if self.options.slideshow_sources_enabled:
                    for source in self.options.sources:
                        if source[0]:
                            type = source[1]
                            if type not in Options.get_all_supported_source_types():
                                continue
                            location = source[2]

                            if type == Options.SourceType.IMAGE:
                                images.append(location)
                            else:
                                folder = self.get_folder_of_source(source)
                                if folder:
                                    folders.append(folder)

                if self.options.slideshow_favorites_enabled:
                    folders.append(self.options.favorites_folder)
                if self.options.slideshow_downloads_enabled:
                    folders.append(self.options.download_folder)
                if self.options.slideshow_custom_enabled and os.path.isdir(
                    self.options.slideshow_custom_folder
                ):
                    folders.append(self.options.slideshow_custom_folder)

                if not images and not folders:
                    folders.append(self.options.favorites_folder)

                if not list(
                    Util.list_files(
                        files=images,
                        folders=folders,
                        filter_func=Util.is_image,
                        max_files=1,
                        randomize=False,
                    )
                ):
                    self.show_notification(
                        _("No images"), _("There are no images in the slideshow folders")
                    )
                    return

                args += images
                args += folders

                if self.options.slideshow_monitor.lower() != "all":
                    try:
                        args += ["--monitor", str(int(self.options.slideshow_monitor))]
                    except Exception:
                        pass
                # "all": upstream started one process per Gdk monitor; the Platform seam has no
                # monitor count, so one process starts without --monitor (C-38, S12 rules).
                subprocess.Popen(args, **kwargs)
            except Exception:
                logger.exception("Could not start slideshow:")

        self._start_thread(threading.Thread(target=_go))
