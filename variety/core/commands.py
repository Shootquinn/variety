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

"""CommandsMixin: the command surface of VarietyEngine and its platform routing.

`class VarietyEngine(ImagingMixin, CommandsMixin)`. The CSV
`core/commands` methods (`tests/core/method_allocation.csv`) come from the
GTK window with their bodies and run with the engine as `self`: the 13 Platform-routed
commands and `get_desktop_wallpaper` / `set_desktop_wallpaper`. Named edits: `xdg-open` →
`self.platform.open_path`; `webbrowser.open_new_tab` → `self.platform.open_url`;
`Gio.File.trash` → `self.platform.trash`; the thumbs view through
`self.ui_port.thumbs_remove`; the config dialog through `self.ui_port.alert`
and `gedit` → `self.platform.edit_file` on a worker, `reload_config` posted
to the owner (CM-08); the autostart desktop file → `self.platform.set_autostart`;
the slideshow runs `tool_path("variety-slideshow")` only when it is found and
`capabilities().slideshow` is True; the wallpaper hook and backend live in
`Platform.set_wallpaper` / `get_wallpaper` / `set_lock_screen`.
`process_command` is split into `query` (read-only, any thread) and `dispatch` (mutations
through the Scheduler); `on_pause_resume`, `on_quotes_pause_resume`,
`disable_quotes`, `process_urls`, `process_variety_url` live here too. Named edits: the
window toggles → `self.ui_port.thumbs_toggle(kind)`, Preferences →
`self.ui_port.show_preferences()`, the Preferences checkboxes →
`self.ui_port.options_changed()`, `preferences_dialog.add_sources` and
`delayed_apply` → `self.ui_port.add_sources`, `thumbs_manager.mark_active` →
`self.ui_port.thumbs_mark_active` posted to the owner; `current_scheduler()` →
`self.scheduler`; the fetch thread through `self._start_thread`.

Mixin bodies read engine fields (`options`, `platform`, `scheduler`, ...); the
class name matches pylint's default `mixin-class-rgx`, and CM-09
checks that each `self.<name>(...)` call names an engine member.
This module does not import `variety.core.engine`.
"""

import json
import logging
import os
import subprocess
import threading
import urllib.parse
import urllib.request

from variety.ImageFetcher import ImageFetcher
from variety.Options import Options
from variety.profile import get_profile_path
from variety.Util import Util, _
from variety.VarietyOptionParser import parse_options

logger = logging.getLogger("variety")


class CommandsMixin:
    """Command methods of `VarietyEngine`. Owner thread, except `set_desktop_wallpaper` and
    `get_desktop_wallpaper`, which run on the set-path worker (and once on the start path),
    and `query` / `dispatch`, which any thread may call (an `ipc_serve` handler)."""

    # Class-level `position`: `process_urls` reads and `+=`s `self.position`; pylint infers the
    # field on the mixin from that augmented assignment alone and reports E1101 on every
    # use (the mixin exemption does not cover a field the class itself assigns). `start`
    # (`load_history`) sets the instance value before any command runs, as upstream.
    position = 0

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

                # Platform.trash blocks (SHFileOperationW): a worker thread;
                # show_notification goes through call_soon.
                self._start_thread(threading.Thread(target=_go, name="move_to_trash", daemon=True))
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

            if file.startswith("file:"):
                file = urllib.request.url2pathname(file, require_scheme=True)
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
                    _("Variety will start automatically when you sign in."),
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
                # stop this engine's last slideshow, never a process by name.
                previous = getattr(self, "_slideshow_proc", None)
                if (self.options.slideshow_mode.lower() != "window" and previous is not None
                        and previous.poll() is None):
                    previous.terminate()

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
                # monitor count, so one process starts without --monitor.
                self._slideshow_proc = subprocess.Popen(args, **kwargs)
            except Exception:
                logger.exception("Could not start slideshow:")

        self._start_thread(threading.Thread(target=_go))

    def on_pause_resume(self, *, change_enabled=None):
        if change_enabled is None:
            self.options.change_enabled = not self.options.change_enabled
        else:
            self.options.change_enabled = change_enabled

        self.ui_port.options_changed()

        self.options.write()
        self.update_indicator(auto_changed=False)
        self.change_event.set()

    def query(self, argv) -> str:
        """Read-only half of upstream `process_command`.
        Any thread: parses argv, writes nothing, calls no Scheduler or UIPort member.
        `""` for `--quit`; JSON of the current image's metadata for `--meta` (`""` when the
        read raises); `current` for `--get` / `--current`; else `""`."""
        try:
            arguments = [str(arg) for arg in argv]
            options, args = parse_options(arguments, report_errors=False)

            if options.quit:
                return ""

            if options.show_meta:
                try:
                    return json.dumps(Util.read_metadata(self.current))
                except Exception:
                    logger.exception(lambda: "Could not retrieve metadata for current wallpaper")
                    return ""

            return self.current if options.show_current else ""
        except Exception:
            logger.exception(lambda: "Could not process passed command")
            return ""

    def dispatch(self, argv, initial_run):
        """Mutating half of upstream `process_command`.
        Any thread. `--quit` posts `on_quit` and nothing else. With `initial_run` False
        nothing runs on the calling thread except argv parsing: free args, `--set-option`
        with `reload_config`, then the command closure (1 ms) reach the owner through the
        Scheduler, in upstream order. With `initial_run` True (engine `start`, on the owner)
        `--set-option` writes synchronously, free args at 5 s, the closure at 3 s."""
        try:
            arguments = [str(arg) for arg in argv]
            logger.info(lambda: "Received command: " + str(arguments))

            options, args = parse_options(arguments, report_errors=False)

            if options.quit:
                self.scheduler.call_soon(self.on_quit)
                return

            if args:
                logger.info(lambda: "Treating free arguments as urls: " + str(args))

                def _process_urls():
                    self.process_urls(args)

                if not initial_run:
                    self.scheduler.call_soon(_process_urls)
                else:
                    self.scheduler.call_later(5000, _process_urls)

            if options.set_options:

                def _set_options():
                    try:
                        Options.set_options(options.set_options)
                        if not initial_run:
                            self.reload_config()
                    except Exception:
                        logger.exception(lambda: "Could not read/write configuration:")

                if not initial_run:
                    self.scheduler.call_soon(_set_options)
                else:
                    _set_options()

            def _process_command():
                if not initial_run:
                    if options.trash:
                        self.move_to_trash()
                    elif options.favorite:
                        self.copy_to_favorites()
                    elif options.movefavorite:
                        self.move_to_favorites()

                if options.set_wallpaper:
                    self.set_wallpaper(options.set_wallpaper)
                elif options.fast_forward:
                    self.next_wallpaper(bypass_history=True)
                elif options.next:
                    self.next_wallpaper()
                elif options.previous:
                    self.prev_wallpaper()

                if options.pause:
                    self.on_pause_resume(change_enabled=False)
                elif options.resume:
                    self.on_pause_resume(change_enabled=True)
                elif options.toggle_pause:
                    self.on_pause_resume()

                if options.toggle_no_effects:
                    self.toggle_no_effects(not bool(self.no_effects_on))

                if options.history:
                    self.ui_port.thumbs_toggle("history")
                if options.downloads:
                    self.ui_port.thumbs_toggle("downloads")
                if options.selector:
                    self.ui_port.thumbs_toggle("selector")
                if options.preferences:
                    self.ui_port.show_preferences()

                if options.quotes_fast_forward:
                    self.next_quote(bypass_history=True)
                elif options.quotes_next:
                    self.next_quote()
                elif options.quotes_previous:
                    self.prev_quote()

                if options.quotes_toggle_pause:
                    self.on_quotes_pause_resume()

                if options.quotes_save_favorite:
                    self.quote_save_to_favorites()

            self.scheduler.call_later(3000 if initial_run else 1, _process_command)
        except Exception:
            logger.exception(lambda: "Could not process passed command")

    def process_urls(self, urls, verbose=True):
        def fetch():
            try:
                Util.makedirs(self.options.fetched_folder)

                for url in urls:
                    if not self.running:
                        return

                    if url.startswith(("variety://", "vrty://")):
                        self.process_variety_url(url)
                        continue

                    is_local = os.path.exists(url)

                    if is_local:
                        if not (os.path.isfile(url) and Util.is_image(url)):
                            self.show_notification(_("Not an image"), url)
                            continue

                        file = url
                        local_name = os.path.basename(file)
                        self.show_notification(
                            _("Added to queue"),
                            local_name + "\n" + _("Press Next to see it"),
                            icon=file,
                        )
                    else:
                        file = ImageFetcher.fetch(
                            url,
                            self.options.fetched_folder,
                            progress_reporter=self.show_notification,
                            verbose=verbose,
                        )
                        if file:
                            self.show_notification(
                                _("Fetched"),
                                os.path.basename(file) + "\n" + _("Press Next to see it"),
                                icon=file,
                            )

                    if file:
                        self.register_downloaded_file(file)
                        with self.prepared_lock:
                            logger.info(
                                lambda: "Adding fetched file %s to used queue immediately after current file"
                                % file
                            )

                            try:
                                if self.used[self.position] != file and (
                                    self.position <= 0 or self.used[self.position - 1] != file
                                ):
                                    at_front = self.position == 0
                                    self.used.insert(self.position, file)
                                    self.position += 1
                                    self.scheduler.call_soon(
                                        self.ui_port.thumbs_mark_active,
                                        self.used[self.position],
                                        self.position,
                                    )
                                    self.refresh_thumbs_history(file, at_front)
                            except IndexError:
                                self.used.insert(self.position, file)
                                self.position += 1

            except Exception:
                logger.exception(lambda: "Exception in process_urls")

        self._start_thread(threading.Thread(target=fetch, daemon=True))

    def process_variety_url(self, url):
        try:
            logger.info(lambda: "Processing variety url %s" % url)

            # make the url urlparse-friendly:
            url = url.replace("variety://", "http://")
            url = url.replace("vrty://", "http://")

            parts = urllib.parse.urlparse(url)
            command = parts.netloc
            args = urllib.parse.parse_qs(parts.query)

            if command == "add-source":
                source_type = args["type"][0].lower()
                if not source_type in Options.get_all_supported_source_types():
                    self.show_notification(
                        _("Unsupported source type"),
                        _("Are you running the most recent version of Variety?"),
                    )
                    return

                def _add():
                    newly_added = self.ui_port.add_sources(source_type, [args["location"][0]])
                    if newly_added == 1:
                        self.show_notification(_("New image source added"))
                    else:
                        self.show_notification(_("Image source already exists, enabling it"))

                self.scheduler.call_soon(_add)

            elif command == "set-wallpaper":
                image_url = args["image_url"][0]
                origin_url = args["origin_url"][0]
                source_type = args.get("source_type", [None])[0]
                source_location = args.get("source_location", [None])[0]
                source_name = args.get("source_name", [None])[0]
                extra_metadata = {}

                image = ImageFetcher.fetch(
                    image_url,
                    self.options.fetched_folder,
                    origin_url=origin_url,
                    source_type=source_type,
                    source_location=source_location,
                    source_name=source_name,
                    extra_metadata=extra_metadata,
                    progress_reporter=self.show_notification,
                    verbose=True,
                )
                if image:
                    self.register_downloaded_file(image)
                    self.show_notification(
                        _("Fetched and applied"), os.path.basename(image), icon=image
                    )
                    self.set_wallpaper(image, False)

            elif command == "test-variety-link":
                self.show_notification(_("It works!"), _("Yay, Variety links work. Great!"))

            else:
                self.show_notification(
                    _("Unsupported command"),
                    _("Are you running the most recent version of Variety?"),
                )
        except Exception:
            self.show_notification(
                _("Could not process the given variety:// URL"),
                _("Run with logging enabled to see details"),
            )
            logger.exception(lambda: "Exception in process_variety_url")

    def disable_quotes(self):
        self.options.quotes_enabled = False
        self.quote = None

        self.ui_port.options_changed()

        self.options.write()
        self.update_indicator(auto_changed=False)
        if self.quotes_engine:
            self.quotes_engine.stop()

    def on_quotes_pause_resume(self, *, change_enabled=None):
        if change_enabled is None:
            self.options.quotes_change_enabled = not self.options.quotes_change_enabled
        else:
            self.options.quotes_change_enabled = change_enabled

        self.ui_port.options_changed()

        self.options.write()
        self.update_indicator(auto_changed=False)
        if self.quotes_engine:
            self.quotes_engine.on_options_updated(False)
