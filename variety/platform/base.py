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

"""The Platform seam: what the core asks of the operating system (21 abstract members and
`skipped_plugins`).

Records are in physical pixels and plain types. A backend subclasses
`Platform` and implements every abstract member. Stdlib only: no toolkit, no
Windows bindings.

Hook precedence. The hook base is
the configured script path (the `*_script` option, passed as `script=`) or,
when none is given, `<known_folders()["config"]>/scripts/<name>`. The core
passes the option on every call, and its default is `<current profile>/scripts/<name>`
(`Options.set_defaults`); `script=None` resolves under the default profile, for
callers without options.
`resolve_hook` returns the base itself when its extension is one of `.bat`,
`.cmd`, `.ps1`, `.py`, else the first of base + those extensions that exists;
an extensionless file (upstream's bash script) is never a hook. A configured
script path is authoritative: no fallback to the default folder (upstream
`VarietyWindow.py:2735, :2785`). `set_wallpaper` runs the `set_wallpaper` hook with upstream's argv
`[path, auto, original, mode]` (`VarietyWindow.py:2797`; `original=None` →
`path`), timeout 10 s, then applies through the backend unless the hook
exited 3 ("handled"); rc 1 and a timeout still apply. The hook receives the
display mode unchanged (upstream passed any plugin string to the script); the
backend apply refuses a mode outside `MODES` with `ValueError`, raised after
the hook ran. `get_wallpaper`: a hook
with exit 0 and non-empty stdout wins (stripped); otherwise the backend reads.
`set_lock_screen` follows the set rule when `capabilities().lock_screen` is
True; with it False the hook alone runs, and with no hook nothing runs and it
returns False.

The rule is implemented once, in this class: `set_wallpaper`, `get_wallpaper`
and `set_lock_screen` are abstract and carry the rule here; each backend
overrides them with `return super().<name>(...)` and implements the protected
hooks `_apply_wallpaper`, `_read_wallpaper`, `_apply_lock_screen`.

Profiles. `profile` arguments are profile directory paths
(`variety.profile.get_profile_path()`); backends key instances, IPC servers
and autostart on `profile_key(profile)`. The default profile is the one whose
key equals `profile_key(known_folders()["config"])`.

Threading. Members may be called from any thread.
`set_wallpaper`, `get_wallpaper`, `set_lock_screen`, `run_hook`, `edit_file`
and `trash` block (hooks up to `HOOK_TIMEOUT` seconds) and are not called on
the thread that owns the Scheduler, except on the start path (`VarietyEngine.start`
→ `reload_config` → `load_history` → `get_wallpaper`, once, bounded by
`HOOK_TIMEOUT`) and the quit path. An `ipc_serve` handler runs on
a backend thread, runs only `engine.query`, and posts `engine.dispatch` through
`Scheduler.call_soon`.
"""

import abc
import logging
import os
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

__all__ = ["Platform", "DisplayGeometry", "Capabilities", "HookResult", "NoInstance",
           "PlatformUnsupported", "MODES", "HOOK_EXTS", "HOOK_TIMEOUT", "profile_key"]

MODES = frozenset({"os", "zoom", "centered", "scaled", "stretched", "spanned", "wallpaper"})
HOOK_EXTS = (".bat", ".cmd", ".ps1", ".py")
HOOK_TIMEOUT = 10
HOOK_HANDLED = 3
# Top of the OS text factor and of the program's own text size. The Windows read, the
# `Options` clamp, the Preferences slider and the capture script read this one constant.
TEXT_SCALE_MAX = 2.25


class NoInstance(Exception):
    """`ipc_send` found no running instance for the profile."""


class PlatformUnsupported(RuntimeError):
    """No backend for this host (Windows only), or a member this host cannot provide."""


@dataclass(frozen=True)
class DisplayGeometry:
    """Primary monitor and virtual desktop sizes in physical pixels; primary scale."""
    primary: Tuple[int, int]
    virtual: Tuple[int, int]
    scale: float


@dataclass(frozen=True)
class Capabilities:
    lock_screen: bool
    slideshow: bool
    fortune: bool
    trash: bool


@dataclass(frozen=True)
class HookResult:
    """A hook run: `rc` is the exit code, or None when `timed_out`."""
    rc: Optional[int]
    stdout: str
    timed_out: bool


def profile_key(profile: str) -> str:
    """The key a backend stores per profile: `normcase(abspath(expanduser(profile)))`."""
    return os.path.normcase(os.path.abspath(os.path.expanduser(profile)))


def _check_mode(mode):
    if mode not in MODES:
        raise ValueError("display mode %r not in %s" % (mode, sorted(MODES)))


class Platform(abc.ABC):
    """Operating-system services for the core. See the module docstring for hook precedence."""

    # ------------------------------------------------------------ wallpaper (precedence here)

    @abc.abstractmethod
    def set_wallpaper(self, path: str, mode: str, *, auto: str = "manual",
                      original: Optional[str] = None, script: Optional[str] = None) -> None:
        """Run the hook (`script` = the `set_wallpaper_script` option), then apply unless it exited 3.

        Raises ValueError for a mode outside `MODES` (after the hook ran), OSError when the backend apply fails; an exception from `run_hook` propagates."""
        hook = self.resolve_hook("set_wallpaper", script=script)
        if hook is not None:
            r = self.run_hook(hook, [path, auto, path if original is None else original, mode],
                              timeout=HOOK_TIMEOUT)
            if not r.timed_out and r.rc == HOOK_HANDLED:
                return None
        _check_mode(mode)
        self._apply_wallpaper(path, mode)
        return None

    @abc.abstractmethod
    def get_wallpaper(self, *, script: Optional[str] = None) -> Optional[str]:
        """The hook's stripped stdout on rc 0 (`script` = the `get_wallpaper_script` option), else the backend's read.

        Never raises for a failed read: the backend returns None. An exception from `run_hook` propagates."""
        hook = self.resolve_hook("get_wallpaper", script=script)
        if hook is not None:
            r = self.run_hook(hook, [], timeout=HOOK_TIMEOUT)
            out = (r.stdout or "").strip()
            if not r.timed_out and r.rc == 0 and out:
                return out
        return self._read_wallpaper()

    @abc.abstractmethod
    def set_lock_screen(self, path: str, mode: str, *, auto: str = "manual",
                        original: Optional[str] = None, script: Optional[str] = None) -> bool:
        """The set rule gated on `capabilities().lock_screen` (`script` = the `set_lock_screen_script` option).

        Raises ValueError for a mode outside `MODES` when the backend applies; an exception from `run_hook` or the backend apply propagates.
        """
        can_apply = self.capabilities().lock_screen
        hook = self.resolve_hook("set_lock_screen", script=script)
        if hook is None and not can_apply:
            return False
        if hook is not None:
            r = self.run_hook(hook, [path, auto, path if original is None else original, mode],
                              timeout=HOOK_TIMEOUT)
            if not can_apply or (not r.timed_out and r.rc == HOOK_HANDLED):
                return True
        _check_mode(mode)
        self._apply_lock_screen(path, mode)
        return True

    @abc.abstractmethod
    def resolve_hook(self, name: str, *, script: Optional[str] = None) -> Optional[str]:
        """The hook script for `name`, or None. Backends may call super().

        Base `b` = `script`, or `<config>/scripts/<name>` when `script` is None.
        `b` itself when its suffix (case-insensitive) is in `HOOK_EXTS` and it
        is a file; else the first file `b + ext`, `ext` in `HOOK_EXTS` order.
        A configured `script` is authoritative: no fallback to the default folder.
        An empty or whitespace-only `script` means no hook. More than one
        `b + ext` file → the first, and one WARNING naming all of them.

        Never raises.
        """
        if script is None:
            base = os.path.join(self.known_folders()["config"], "scripts", name)
        elif not script.strip():
            return None
        else:
            base = script
        if os.path.splitext(base)[1].lower() in HOOK_EXTS and os.path.isfile(base):
            return base
        found = [base + ext for ext in HOOK_EXTS if os.path.isfile(base + ext)]
        if len(found) > 1:
            logging.getLogger("variety").warning(
                "Hook %s: %d scripts found, running the first: %s", name, len(found),
                ", ".join(found))
        return found[0] if found else None

    @abc.abstractmethod
    def run_hook(self, path: str, args: List[str], *, timeout: float = HOOK_TIMEOUT) -> HookResult:
        """Run a hook script with `args`; the result carries rc ≠ 0 and timeouts.

        Never raises.
        """

    # Protected backend hooks: not members, not abstract.

    def _apply_wallpaper(self, path: str, mode: str) -> None:
        raise NotImplementedError("%s._apply_wallpaper" % type(self).__name__)

    def _read_wallpaper(self) -> Optional[str]:
        raise NotImplementedError("%s._read_wallpaper" % type(self).__name__)

    def _apply_lock_screen(self, path: str, mode: str) -> None:
        raise NotImplementedError("%s._apply_lock_screen" % type(self).__name__)

    # ------------------------------------------------------------ instance, IPC

    @abc.abstractmethod
    def acquire_instance(self, profile: str):
        """A lock object with `release()`, or None when another instance holds the profile.

        Raises OSError when the mutex cannot be created.
        """

    @abc.abstractmethod
    def ipc_serve(self, profile: str, handler: Callable[[List[str]], Optional[str]]):
        """Serve `handler(argv) -> str | None` for the profile; returns an object with `close()`.

        `handler` runs on a backend thread, runs only `engine.query`, and posts
        `engine.dispatch` through `Scheduler.call_soon`.
        Raises OSError or ValueError (key file).
        """

    @abc.abstractmethod
    def ipc_send(self, profile: str, argv: List[str]) -> str:
        """Send argv to the running instance; its reply, "" for None.

        Raises NoInstance; ValueError (key file); OSError (refused, no reply, SID lookup).
        """

    # ------------------------------------------------------------ shell actions

    @abc.abstractmethod
    def get_autostart(self, profile: str) -> bool:
        """Whether Variety starts at logon with `profile`.

        Never raises: a read failure is logged and reported as False.
        """

    @abc.abstractmethod
    def set_autostart(self, enabled: bool, profile: str) -> None:
        """Start (or stop starting) Variety at logon with `profile`.

        Raises OSError; ValueError (the Windows Run value over 260 characters).
        """

    @abc.abstractmethod
    def open_path(self, path: str) -> None:
        """Open `path` with its associated application.

        Raises OSError.
        """

    @abc.abstractmethod
    def open_url(self, url: str) -> None:
        """Open an http or https `url` in the default browser.

        Raises OSError; ValueError (any other scheme).
        """

    @abc.abstractmethod
    def edit_file(self, path: str) -> None:
        """Open `path` in an editor and return after the editor process exits.

        Blocks: callers run it off the owner thread and schedule any reload back
        onto the owner.

        Never raises: a failure to start the editor is logged.
        """

    @abc.abstractmethod
    def trash(self, path: str) -> bool:
        """Move a file to the trash: True when done, False when it does not exist or cannot be moved.

        Never raises.
        """

    # ------------------------------------------------------------ locations, tools, geometry

    @abc.abstractmethod
    def known_folders(self) -> Dict[str, str]:
        """Absolute paths for `config` (the default profile directory), `cache`, `pictures`,
        `system_wallpapers` and `profiles` (the parent of named profiles).

        Never raises: a failed lookup falls back (`Options.set_defaults` reads it on every load)."""

    @abc.abstractmethod
    def tool_path(self, name: str) -> Optional[str]:
        """Path of an external tool (`magick`, `variety-slideshow`, ...), or None.

        Never raises: a failed lookup returns None."""

    @abc.abstractmethod
    def subprocess_kwargs(self) -> dict:
        """Extra keyword arguments for every subprocess the core starts.

        Never raises."""

    @abc.abstractmethod
    def display_geometry(self) -> DisplayGeometry:
        """Primary and virtual sizes in physical pixels. Raises OSError on any API failure."""

    @abc.abstractmethod
    def find_font_file(self, family: str, weight: str, style: str) -> Optional[str]:
        """Font file for a `fontspec` family, weight and style, or None.

        Never raises: no match or a registry error returns None."""

    @abc.abstractmethod
    def text_scale(self) -> float:
        """The OS text factor (Windows "Text size"), 1.0 to `TEXT_SCALE_MAX`.

        Never raises: a failed read returns 1.0. Not cached: the Qt shell polls it."""

    @abc.abstractmethod
    def capabilities(self) -> Capabilities:
        """What this backend can do. Never raises."""

    def skipped_plugins(self) -> frozenset:
        """Class names of the plugins the engine does not load on this backend; empty here.
        Not abstract. Never raises."""
        return frozenset()
