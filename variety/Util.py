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
import base64
import codecs
import datetime
import functools
import gettext
import hashlib
import importlib.resources
import io
import json
import logging
import ntpath
import os
import random
import re
import shutil
import string
import subprocess
import sys
import threading
import time
import urllib.parse
from itertools import cycle

import bs4
import requests
from PIL import Image, features

from variety.core import fontspec as _fontspec
from variety.core import metadata as _metadata
from variety.core import scheduler as _scheduler
from variety.platform import PlatformUnsupported, get_platform
from variety_lib import get_version

# Optional image formats this Pillow decodes (TP-2.4b; replaces GdkPixbuf's loader set).
_IMAGE_FORMATS = {f for f in ("webp", "avif") if features.check(f)}

USER_AGENT = "Variety Wallpaper Changer " + get_version()

random.seed()
logger = logging.getLogger("variety")

def _bind_gettext():
    localedir = importlib.resources.files('variety') / 'locale'
    if not localedir.exists():
        localedir = None  # use default gettext location, for package installs
    gettext.bindtextdomain("variety", localedir=localedir)
    gettext.textdomain("variety")
_bind_gettext()


def _(text):
    """Returns the translated form of text."""
    if not text or not text.strip():
        return text
    return gettext.gettext(text)


def debounce(seconds):
    """Decorator that will postpone a functions execution until after wait seconds
    have elapsed since the last time it was invoked."""

    def decorator(fn):
        def debounced(*args, **kwargs):
            def call_it():
                fn(*args, **kwargs)

            try:
                debounced.t.cancel()
            except (AttributeError):
                pass
            debounced.t = threading.Timer(seconds, call_it)
            debounced.t.start()

        return debounced

    return decorator


class throttle(object):
    """
    Decorator that prevents a function from being called more than once every time period. Allows for a trailing call.

    To create a function that cannot be called more than once a minute:

        @throttle(seconds=1)
        def my_fun():
            pass
    """

    def __init__(self, seconds=0, trailing_call=False):
        """
        seconds - throttle interval in seconds
        trailing - if True, there will always be a call seconds after the last call
        """
        self.seconds = seconds
        self.trailing_call = trailing_call
        self.time_of_last_call = 0
        self.timer = None

    def __call__(self, fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                self.timer.cancel()
            except:
                pass

            def call_it():
                self.time_of_last_call = time.time()
                return fn(*args, **kwargs)

            seconds_since_last_call = time.time() - self.time_of_last_call
            if seconds_since_last_call >= self.seconds:
                return call_it()
            elif self.trailing_call:
                self.timer = threading.Timer(self.seconds - seconds_since_last_call, call_it)
                self.timer.start()

        return wrapper


def cache(ttl_seconds=100 * 365 * 24 * 3600, debug=False):
    """
    caching decorator with TTL. Keep in mind the cache is per-process.
    TODO: There is no process for cache invalidation now. Introduce memcached and use it instead.
    :param ttl_seconds: TTL in seconds before the cache entry expires
    :param debug: use True to log cache hits (with DEBUG level)
    """

    def decorate(f):
        _cache = {}

        @functools.wraps(f)
        def decorated(*args):
            cached = _cache.get(args)
            if not cached or cached["timestamp"] < datetime.datetime.now() - datetime.timedelta(
                seconds=ttl_seconds
            ):
                cached = {"timestamp": datetime.datetime.now(), "result": f(*args)}
                _cache[args] = cached
            elif debug:
                logger.debug(lambda: "@cache hit for %s" % str(args))
            return cached["result"]

        return decorated

    return decorate


class ModuleProfiler:
    # How deep in other modules' code we should profile
    MAX_NONTARGET_DEPTH = 1

    def __init__(self):
        """
        Initializes the module profiler.
        """
        self.target_paths = []

        # Track how far deep we are in functions outside our target packages
        # The intent is to only log the first call to outside methods without following them further
        self.nontarget_depths = {}

    def log_class(self, cls):
        """
        Adds the given class' module to the list of modules to be profiled.
        """
        modulename = cls.__module__
        if modulename not in sys.modules:
            logger.error(
                "ModuleProfiler: Could not add module %r (class %s) to the list of modules to trace - "
                "has it been imported entirely?",
                modulename,
                cls,
            )
            return

        module = sys.modules[modulename]

        self.log_module(module, request=cls)

    def log_module(self, module, request=None):
        """
        Adds the given module to the list of modules to be profiled.
        """
        self.log_path(module.__file__, request=request)

    def log_path(self, path, request=None):
        """
        Adds the given module path to the list of profile targets.
        """
        self.target_paths.append(path)

        logger.info(
            "ModuleProfiler: added path %s to list of profile targets (request=%s)", path, request
        )

    @functools.lru_cache(maxsize=2048)
    def is_target_path(self, path):
        """
        Returns whether the given path matches one of our modules to be profiled.
        """
        for target in self.target_paths:
            if os.path.isdir(target) and path.startswith(target + os.path.sep):
                return True
            elif path == target:
                return True
        return False

    def start(self):
        """
        Starts the module profiler for all future threads.
        """
        threading.setprofile(self.profiler)

    def stop(self):
        """
        Removes the module profiler globally and from future threads.
        """
        if sys.getprofile() != self.profiler:
            logger.warning(
                "ModuleProfiler: The currently enabled profile function was not ours - unbinding anyways"
            )
        threading.setprofile(None)
        sys.setprofile(None)

    def profiler(self, frame, event, arg):
        filename = frame.f_code.co_filename

        tid = threading.get_ident()

        if not self.is_target_path(filename):
            if tid not in self.nontarget_depths:
                # Pick up where the main thread left off
                self.nontarget_depths[tid] = self.nontarget_depths.get(
                    threading.main_thread().ident, 1
                )
            else:
                self.nontarget_depths[tid] += 1
        else:
            self.nontarget_depths[tid] = 0

        tname = threading.current_thread().name

        if event == "call":
            if self.nontarget_depths[tid] > self.MAX_NONTARGET_DEPTH:
                # Don't log past our max depth for packages that we're not tracking
                return
            else:
                # In order: function name, line number, filename
                s = "[%s] -> Entering function: %s\t(line %s in %s)" % (
                    tname,
                    frame.f_code.co_name,
                    frame.f_lineno,
                    filename,
                )
                if self.nontarget_depths[tid] == self.MAX_NONTARGET_DEPTH:
                    s += (
                        " - not tracing further because MAX_NONTARGET_DEPTH=%s"
                        % self.MAX_NONTARGET_DEPTH
                    )
                logger.debug(s)

        elif event == "return":
            if self.nontarget_depths[tid] > self.MAX_NONTARGET_DEPTH:
                return

            logger.debug(
                "[%s] -> Leaving function:  %s\t(line %s in %s)"
                % (tname, frame.f_code.co_name, frame.f_lineno, filename)
            )


class InternetDisabledError(Exception):
    pass


class Util:
    internet_enabled = True

    # MAX_PATH limits (FC-26; LongPathsEnabled 0 on the reference host, probe 5j): a path holds
    # at most 259 characters, a directory at most MAX_PATH - 12. PARTIAL_RESERVE keeps room for
    # the files written next to "<path>.partial" before the rename (S16 FIX-16): the metadata
    # temp file "<path>.partial.<8 chars>.tmp" (21) and the JSON fallback
    # "<path>.partial.metadata.json" (22; MEASURED S17).
    MAX_PATH_LEN = 259
    MAX_DIR_LEN = 248
    PARTIAL_RESERVE = len(".partial.metadata.json")

    @staticmethod
    def sanitize_filename(filename):
        """Upstream character filter, then trailing dots and spaces stripped (empty → "_"),
        then "_" prefixed to a reserved device name (ntpath.isreserved: CON, NUL.tar.gz,
        com1.jpg; the same rule on every OS, TP-5.4b)."""
        valid_chars = " ,.!-+@()_%s%s" % (string.ascii_letters, string.digits)
        name = "".join(c if c in valid_chars else "_" for c in filename)
        name = name.rstrip(". ") or "_"
        if ntpath.isreserved(name):
            name = "_" + name
        return name

    @staticmethod
    def fit_filename(folder, name, reserve=0):
        """`name`, its stem cut so `join(folder, name)` holds at most MAX_PATH_LEN - reserve
        characters; the extension is kept. ValueError when `folder` is longer than MAX_DIR_LEN
        or no stem character fits."""
        if len(folder) > Util.MAX_DIR_LEN:
            raise ValueError("folder longer than %d characters: %s" % (Util.MAX_DIR_LEN, folder))
        over = len(os.path.join(folder, name)) - (Util.MAX_PATH_LEN - reserve)
        if over <= 0:
            return name
        stem, ext = os.path.splitext(name)
        if over >= len(stem):
            raise ValueError("no room for %r in %s" % (name, folder))
        return stem[: len(stem) - over] + ext

    @staticmethod
    def get_local_name(url, ensure_image=True):
        filename = url[url.rfind("/") + 1 :]
        index = filename.find("?")
        if index > 0:
            filename = filename[:index]
        index = filename.find("#")
        if index > 0:
            filename = filename[:index]

        filename = urllib.parse.unquote_plus(filename)

        filename = Util.sanitize_filename(filename)

        if len(filename) > 200:
            filename = filename[:190] + filename[-10:]

        if ensure_image and not Util.is_image(filename):
            filename += ".jpg"

        return filename

    @staticmethod
    def split(s, seps=(",", " ")):
        result = s.split()
        for sep in seps:
            result = [x.strip() for y in result for x in y.split(sep) if x.strip()]
        return result

    @staticmethod
    def makedirs(path):
        try:
            if not os.path.isdir(path):
                logger.info(lambda: "Creating folder %s" % path)
                os.makedirs(path)
        except OSError:
            logger.exception(lambda: "Could not makedirs for %s" % path)

    @staticmethod
    def is_image(filename, check_contents=False):
        ext = os.path.splitext(filename)[1].lower()

        if ext == '.webp' and 'webp' not in _IMAGE_FORMATS:
            logger.warning(lambda: "Skipping %s - this Pillow has no WebP support" % filename)
            return False

        if ext == '.avif' and 'avif' not in _IMAGE_FORMATS:
            logger.warning(lambda: "Skipping %s - this Pillow has no AVIF support" % filename)
            return False

        if Util.is_animated_gif(filename):
            return False

        if not check_contents:
            return ext in (".jpg", ".jpeg", ".jxl", ".gif", ".png", ".tiff", ".svg", ".bmp", ".avif", ".webp")
        else:
            try:
                with Image.open(filename) as im:
                    return bool(im.format)
            except Exception:
                return False

    @staticmethod
    def is_animated_gif(filename):
        if not filename.lower().endswith(".gif"):
            return False

        gif = Image.open(filename)
        try:
            gif.seek(1)
        except EOFError:
            return False
        else:
            return True

    @staticmethod
    def list_files(
        files=(), folders=(), filter_func=(lambda f: True), max_files=10000, randomize=True
    ):
        class NextFolderException(Exception):
            pass

        count = 0
        for filepath in files:
            logger.debug(
                lambda: "checking file %s against filter_func %s" % (filepath, filter_func)
            )
            if filter_func(filepath) and os.access(filepath, os.R_OK):
                count += 1
                yield filepath

        folders = list(folders)
        if randomize:
            random.shuffle(folders)

        for folder in folders:
            folder_quota = max(20, int(max_files / len(folders)))
            if not os.path.isdir(folder):
                continue
            try:
                count_in_folder = 0
                for root, subfolders, files in os.walk(folder, followlinks=True):
                    subfolder_quota = max(10, int(folder_quota / (1 + len(subfolders))))
                    if randomize:
                        random.shuffle(files)
                        random.shuffle(subfolders)
                    for filename in files[:subfolder_quota]:
                        logger.debug(
                            lambda: "checking file %s against filter_func %s (root=%s)"
                            % (filename, filter_func, root)
                        )
                        path = os.path.join(root, filename)
                        if filter_func(path):
                            count += 1
                            if count > max_files:
                                logger.info(
                                    lambda: "More than %d files in the folders, stop listing"
                                    % max_files
                                )
                                return
                            yield path
                            count_in_folder += 1
                            if count_in_folder > folder_quota:
                                raise NextFolderException
            except NextFolderException:
                continue
            except Exception:
                logger.exception(lambda: "Could not walk folder " + folder)

    @staticmethod
    def start_force_exit_thread(delay):
        def force_exit():
            time.sleep(delay)
            print("Exiting takes too long. Calling os.kill.")
            os.kill(os.getpid(), 9)

        force_exit_thread = threading.Thread(target=force_exit)
        force_exit_thread.daemon = True
        force_exit_thread.start()

    @staticmethod
    def write_metadata(filename, info):
        if _metadata.write(filename, info):
            return True
        # could not write metadata inside file, use json instead
        logger.warning(
            lambda: "Could not write metadata directly in file, trying json metadata: " + filename
        )
        try:
            with open(filename + ".metadata.json", "w", encoding="utf8") as f:
                f.write(json.dumps(info, indent=4, ensure_ascii=False, sort_keys=True))
                return True
        except Exception as e:
            logger.exception(lambda: "Could not write metadata for file " + filename)
            return False

    @staticmethod
    def read_metadata(filename):
        try:
            return _metadata.read(filename)
        except Exception as e:
            # could not read metadata inside file, try reading json metadata instead
            try:
                with open(filename + ".metadata.json", encoding="utf8") as f:
                    return json.loads(f.read())

            except Exception:
                return None

    @staticmethod
    def set_rating(filename, rating):
        _metadata.set_rating(filename, rating)

    @staticmethod
    def get_rating(filename):
        return _metadata.get_rating(filename)

    @staticmethod
    def get_size(image):
        try:
            with Image.open(image) as im:
                return im.size
        except Exception as e:
            raise Exception("Not an image or unsupported image format") from e

    @staticmethod
    def get_primary_display_size(hidpi_scaled=True):
        """Primary monitor size in physical pixels; `hidpi_scaled=False` → logical (÷ scale)."""
        geometry = get_platform().display_geometry()
        w, h = geometry.primary
        if hidpi_scaled:
            return int(w), int(h)
        return int(round(w / geometry.scale)), int(round(h / geometry.scale))

    @staticmethod
    def get_multimonitor_display_size():
        w, h = get_platform().display_geometry().virtual
        return int(w), int(h)

    @staticmethod
    def subprocess_kwargs():
        """`subprocess` keyword arguments for plugin child processes (no console window on
        Windows; W2-SE2 N-5, TP-6.1b): the platform's `subprocess_kwargs()`."""
        return get_platform().subprocess_kwargs()

    @staticmethod
    def tool_path(name):
        """The path of the external tool `name` for a plugin, or None when the platform
        has none (TP-7.3 FT-01; N-2): the platform's `tool_path(name)`."""
        return get_platform().tool_path(name)

    @staticmethod
    def find_unique_name(filename, max_len=None):
        """`filename`, or `<stem>_<i><ext>` for the first i that does not exist; the stem is
        cut so the result stays within `max_len` characters (default MAX_PATH_LEN; S16)."""
        if max_len is None:
            max_len = Util.MAX_PATH_LEN
        index = filename.rfind(".")
        if index < 0:
            index = len(filename)
        before_extension = filename[:index]
        extension = filename[index:]
        i = 1
        f = filename
        while os.path.exists(f):
            suffix = "_" + str(i) + extension
            over = len(before_extension) + len(suffix) - max_len
            stem = before_extension[: len(before_extension) - over] if over > 0 else before_extension
            f = stem + suffix
            i += 1
        return f

    @staticmethod
    def request(url, data=None, stream=False, method=None, timeout=30, headers=None):
        if not Util.internet_enabled:
            raise InternetDisabledError("Internet access in Variety is currently disabled")

        logger.debug("Request URL: %s" % url)

        if url.startswith("//"):
            url = "http:" + url
        headers = headers or {}
        headers = {"User-Agent": USER_AGENT, "Cache-Control": "max-age=0", **headers}
        method = method if method else "POST" if data else "GET"
        try:
            r = requests.request(
                method=method,
                url=url,
                data=data,
                headers=headers,
                stream=stream,
                allow_redirects=True,
                timeout=timeout,
            )
            r.raise_for_status()
            return r
        except requests.exceptions.SSLError:
            logger.exception("SSL Error for url %s:" % url)
            raise

    @staticmethod
    def request_write_to(r, f):
        for chunk in r.iter_content(1024):
            f.write(chunk)

    @staticmethod
    def fetch(url, data=None, **request_kwargs):
        return Util.request(url, data, **request_kwargs).text

    @staticmethod
    def fetch_bytes(url, data=None, **request_kwargs):
        return Util.request(url, data, **request_kwargs).content

    @staticmethod
    def fetch_json(url, data=None, **request_kwargs):
        return Util.request(url, data, **request_kwargs).json()

    @staticmethod
    def html_soup(url, data=None, **request_kwargs):
        return bs4.BeautifulSoup(Util.fetch(url, data, **request_kwargs), "lxml")

    @staticmethod
    def xml_soup(url, data=None, **request_kwargs):
        return bs4.BeautifulSoup(Util.fetch(url, data, **request_kwargs), "xml")

    @staticmethod
    def unxor(text, key):
        ciphertext = base64.decodebytes(text)
        return "".join(chr(x ^ ord(y)) for (x, y) in zip(ciphertext, cycle(key)))

    @staticmethod
    def folderpath(folder):
        return os.path.join(os.path.normcase(os.path.normpath(folder)), "")

    @staticmethod
    def compute_trimmed_offsets(image_size, screen_size):
        """Computes what width or height of the wallpaper image will be trimmed on each side, as it is zoomed in to fill
        the whole screen. Returns a tuple (h, v, scale_ratio) in which h or v will be zero. The other one is the pixel
        width or height that will be trimmed on each one of the sides of the image (top and down or left and right)."""
        iw, ih = image_size
        screen_w, screen_h = screen_size
        screen_ratio = float(screen_w) / screen_h
        hoffset = voffset = 0
        if (
            screen_ratio > float(iw) / ih
        ):  # image is "taller" than the screen ratio - need to offset vertically
            scaledw = float(screen_w)
            scaledh = ih * scaledw / iw
            voffset = int((scaledh - float(scaledw) / screen_ratio) / 2)
        else:  # image is "wider" than the screen ratio - need to offset horizontally
            scaledh = float(screen_h)
            scaledw = iw * scaledh / ih
            hoffset = int((scaledw - float(scaledh) * screen_ratio) / 2)

        logger.info(
            lambda: "Trimmed offsets debug info: w:%d, h:%d, ratio:%f, iw:%d, ih:%d, scw:%d, sch:%d, ho:%d, vo:%d"
            % (screen_w, screen_h, screen_ratio, iw, ih, scaledw, scaledh, hoffset, voffset)
        )
        return hoffset, voffset

    @staticmethod
    def get_scaled_size(image):
        """Computes the size to which the image is scaled to fit the screen: original_size * scale_ratio = scaled_size"""
        iw, ih = Util.get_size(image)
        screen_w, screen_h = Util.get_primary_display_size()
        screen_ratio = float(screen_w) / screen_h
        if (
            screen_ratio > float(iw) / ih
        ):  # image is "taller" than the screen ratio - need to offset vertically
            return screen_w, int(round(ih * float(screen_w) / iw))
        else:  # image is "wider" than the screen ratio - need to offset horizontally
            return int(round(iw * float(screen_h) / ih)), screen_h

    @staticmethod
    def gtk_to_fcmatch_font(gtk_font_name):
        family = _fontspec.parse(gtk_font_name).family
        size = gtk_font_name[gtk_font_name.rindex(" ") :].strip()
        rest = gtk_font_name.replace(family, "").strip().replace(" ", ":")
        return family + ":" + rest, size

    @staticmethod
    def file_in(file, folder):
        f = os.path.normcase(os.path.normpath(file))
        d = os.path.normcase(os.path.normpath(folder))
        return f == d or f.startswith(os.path.join(d, ""))

    @staticmethod
    def same_file_paths(f1, f2):
        return os.path.normpath(f1) == os.path.normpath(f2)

    @staticmethod
    def collapseuser(path):
        # M5 (D-13-1/2): the home is escaped and matched with either separator; the
        # separator after it is kept. A path equal to the home, or one whose prefix only
        # resembles it, comes back unchanged (upstream requires the separator).
        home = os.path.expanduser("~").rstrip("/\\")
        parts = re.split(r"[\\/]", home)
        pattern = "^" + r"[\\/]".join(re.escape(p) for p in parts) + r"([\\/])"
        return re.sub(pattern, lambda m: "~" + m.group(1), path)

    @staticmethod
    def compare_versions(v1, v2):
        try:
            from packaging.version import parse as parse_version
        except ImportError:
            from pkg_resources import parse_version

        pv1 = parse_version(v1)
        pv2 = parse_version(v2)

        if pv1 == pv2:
            return 0
        else:
            return -1 if pv1 < pv2 else 1

    @staticmethod
    def md5(s):
        if isinstance(s, str):
            s = s.encode("utf-8")
        return hashlib.md5(s).hexdigest()

    @staticmethod
    def md5file(file):
        with open(file, mode="rb") as f:
            return Util.md5(f.read())

    @staticmethod
    def random_hash():
        try:
            return codecs.encode(os.urandom(16), "hex_codec").decode("utf8")
        except Exception:
            return "".join(random.choice(string.hexdigits) for _ in range(32)).lower()

    @staticmethod
    def get_file_icon_name(path):
        return "folder"

    @staticmethod
    def is_home_encrypted():
        return os.path.isdir(os.path.expanduser("~").replace("/home/", "/home/.ecryptfs/"))

    @staticmethod
    def get_xdg_pictures_folder():
        return get_platform().known_folders()["pictures"]

    @staticmethod
    def superuser_exec(*command_args):
        if sys.platform == "win32":
            raise PlatformUnsupported("superuser_exec: no pkexec on Windows: %s" % (command_args,))
        logger.warning(lambda: "Executing as superuser: %s" % command_args)
        subprocess.check_call(["pkexec"] + list(command_args))

    @staticmethod
    def safe_map(f, l):
        for element in l:
            try:
                yield f(element)
            except Exception:
                continue

    @staticmethod
    def get_thumbnail_data(image, width, height):
        # GdkPixbuf new_from_file_at_size: fit inside width x height, aspect kept, up or down.
        with Image.open(image) as im:
            iw, ih = im.size
            scale = min(float(width) / iw, float(height) / ih)
            size = (max(1, int(round(iw * scale))), max(1, int(round(ih * scale))))
            thumb = im.convert("RGB").resize(size, Image.LANCZOS)
        buf = io.BytesIO()
        thumb.save(buf, "JPEG")
        return buf.getvalue()

    @staticmethod
    def is_alive_and_image(url):
        try:
            r = Util.request(url, method="head")
            return r.headers.get("content-type", "").startswith("image/")
        except Exception:
            return False

    @staticmethod
    def is_dead_or_not_image(url):
        if not url:
            return True

        try:
            host = urllib.parse.urlparse(url).netloc
            if host.startswith("interfacelift.com"):
                return False

            if "wallbase.cc" in host or "ns223506.ovh.net" in host:
                return True
        except:
            return True

        try:
            r = Util.request(url, method="head")
            return not r.headers.get("content-type", "").startswith("image/")
        except requests.exceptions.RequestException:
            return True
        except:
            return False

    # makes the owner thread of the current Scheduler execute the given callback
    # (upstream name, kept for plugin code; TP-2.2b). `variety/host.py` sets the Scheduler.
    @staticmethod
    def add_mainloop_task(callback, *args):
        _scheduler.current().call_soon(callback, *args)

    @staticmethod
    def is_unity():
        return os.getenv("XDG_CURRENT_DESKTOP", "").lower() == "unity"

    @staticmethod
    def start_daemon(target):
        daemon_thread = threading.Thread(target=target)
        daemon_thread.daemon = True
        daemon_thread.start()
        return daemon_thread

    @staticmethod
    def check_variety_slideshow_present():
        return bool(shutil.which("variety-slideshow"))

    @staticmethod
    def convert_to_filename(url):
        url = re.sub(r"http://", "", url)
        url = re.sub(r"https://", "", url)
        valid_chars = "_%s%s" % (string.ascii_letters, string.digits)
        return "".join(c if c in valid_chars else "_" for c in url)

    @staticmethod
    def safe_unlink(filepath):
        try:
            os.unlink(filepath)
        except Exception:
            logger.exception(lambda: "Could not delete {}, ignoring".format(filepath))

    @staticmethod
    def copy_with_replace(from_path, to_path, search_replace_map):
        with open(from_path, "r") as file:
            data = file.read()
        for search, replace in search_replace_map.items():
            data = data.replace(search, replace)
        with open(to_path + ".partial", "w") as file:
            file.write(data)
            file.flush()
        os.replace(to_path + ".partial", to_path)

    @staticmethod
    def get_exec_path():
        return os.path.abspath(sys.argv[0])

    @staticmethod
    def get_folder_size(start_path):
        total_size = 0
        for dirpath, dirnames, filenames in os.walk(start_path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                if not os.path.islink(fp):
                    total_size += os.path.getsize(fp)
        return total_size


def on_gtk(f):
    @functools.wraps(f)
    def wrapped(*args):
        Util.add_mainloop_task(f, *args)

    return wrapped


def safe_print(text, ascii_text=None, file=sys.stdout):
    """
    Python's print throws UnicodeEncodeError if the terminal encoding is borked. This version tries print, then logging, then printing the ascii text when one is present.
    If does not throw exceptions even if it fails.
    :param text: Text to print, str or unicode, possibly with non-ascii symbols in it
    :param ascii_text: optional. Original untranslated ascii version of the text when present.
    """
    try:
        print(text, file=file)
    except:  # UnicodeEncodeError can happen here if the terminal is strangely configured, but we are playing safe and catching everything
        try:
            logging.getLogger("variety").error(
                "Error printing non-ascii text, terminal encoding is %s" % sys.stdout.encoding
            )
            if ascii_text:
                try:
                    print(ascii_text)
                    return
                except:
                    pass
            logging.getLogger("variety").warning(text)
        except:
            pass
