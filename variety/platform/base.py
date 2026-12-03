"""The Platform seam: what the core asks of the operating system (TP-2.3; frozen at S10, 20 members).

Records are in physical pixels and plain types. A backend subclasses
`Platform` and implements every abstract member; an addition needs an SWE
ruling logged in Process Learning. Stdlib only: no toolkit, no Windows
bindings (TP-2.3 PS-08; Design Notes, Core boundary).

Hook precedence (DR-12, DR-4, DR-5; SE F-2; Design Notes). Hook scripts live
in `<known_folders()["config"]>/scripts/<name><ext>`; `resolve_hook` takes the
first of `.bat`, `.cmd`, `.ps1`, `.py` (an extensionless bash script is not a
hook). `set_wallpaper` runs the `set_wallpaper` hook with upstream's argv
`[path, auto, original, mode]` (`VarietyWindow.py:2797`; `original=None` →
`path`), timeout 10 s, then applies through the backend unless the hook
exited 3 ("handled"); rc 1 and a timeout still apply. `get_wallpaper`: a hook
with exit 0 and non-empty stdout wins (stripped); otherwise the backend reads.
`set_lock_screen` follows the set rule when `capabilities().lock_screen` is
True; with it False the hook alone runs, and with no hook nothing runs and it
returns False.

The rule is implemented once, in this class: `set_wallpaper`, `get_wallpaper`
and `set_lock_screen` are abstract and carry the rule here; each backend
overrides them with `return super().<name>(...)` and implements the protected
hooks `_apply_wallpaper`, `_read_wallpaper`, `_apply_lock_screen` (S10 ruling a).
"""

import abc
import os
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

__all__ = ["Platform", "DisplayGeometry", "Capabilities", "HookResult", "NoInstance",
           "PlatformUnsupported", "MODES", "HOOK_EXTS", "HOOK_TIMEOUT"]

MODES = frozenset({"os", "zoom", "centered", "scaled", "stretched", "spanned", "wallpaper"})
HOOK_EXTS = (".bat", ".cmd", ".ps1", ".py")
HOOK_TIMEOUT = 10
HOOK_HANDLED = 3


class NoInstance(Exception):
    """`ipc_send` found no running instance for the profile."""


class PlatformUnsupported(RuntimeError):
    """No backend for this host (NR-1: Windows only), or a member this host cannot provide."""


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


def _check_mode(mode):
    if mode not in MODES:
        raise ValueError("display mode %r not in %s" % (mode, sorted(MODES)))


class Platform(abc.ABC):
    """Operating-system services for the core. See the module docstring for hook precedence."""

    # ------------------------------------------------------------ wallpaper (precedence here)

    @abc.abstractmethod
    def set_wallpaper(self, path: str, mode: str, *, auto: str = "manual",
                      original: Optional[str] = None) -> None:
        _check_mode(mode)
        hook = self.resolve_hook("set_wallpaper")
        if hook is not None:
            r = self.run_hook(hook, [path, auto, path if original is None else original, mode],
                              timeout=HOOK_TIMEOUT)
            if not r.timed_out and r.rc == HOOK_HANDLED:
                return None
        self._apply_wallpaper(path, mode)
        return None

    @abc.abstractmethod
    def get_wallpaper(self) -> Optional[str]:
        hook = self.resolve_hook("get_wallpaper")
        if hook is not None:
            r = self.run_hook(hook, [], timeout=HOOK_TIMEOUT)
            out = (r.stdout or "").strip()
            if not r.timed_out and r.rc == 0 and out:
                return out
        return self._read_wallpaper()

    @abc.abstractmethod
    def set_lock_screen(self, path: str, mode: str, *, auto: str = "manual",
                        original: Optional[str] = None) -> bool:
        _check_mode(mode)
        can_apply = self.capabilities().lock_screen
        hook = self.resolve_hook("set_lock_screen")
        if hook is None and not can_apply:
            return False
        if hook is not None:
            r = self.run_hook(hook, [path, auto, path if original is None else original, mode],
                              timeout=HOOK_TIMEOUT)
            if not can_apply or (not r.timed_out and r.rc == HOOK_HANDLED):
                return True
        self._apply_lock_screen(path, mode)
        return True

    @abc.abstractmethod
    def resolve_hook(self, name: str) -> Optional[str]:
        """The hook script for `name`, by extension order, or None. Backends may call super()."""
        scripts = os.path.join(self.known_folders()["config"], "scripts")
        for ext in HOOK_EXTS:
            candidate = os.path.join(scripts, name + ext)
            if os.path.isfile(candidate):
                return candidate
        return None

    @abc.abstractmethod
    def run_hook(self, path: str, args: List[str], *, timeout: float = HOOK_TIMEOUT) -> HookResult:
        """Run a hook script with `args`; never raises on rc ≠ 0 or timeout."""

    # Protected backend hooks: not members, not abstract.

    def _apply_wallpaper(self, path: str, mode: str) -> None:
        raise NotImplementedError("%s._apply_wallpaper" % type(self).__name__)

    def _read_wallpaper(self) -> Optional[str]:
        raise NotImplementedError("%s._read_wallpaper" % type(self).__name__)

    def _apply_lock_screen(self, path: str, mode: str) -> None:
        raise NotImplementedError("%s._apply_lock_screen" % type(self).__name__)

    # ------------------------------------------------------------ instance, IPC

    @abc.abstractmethod
    def acquire_instance(self, profile_id: str):
        """A lock object with `release()`, or None when another instance holds the profile."""

    @abc.abstractmethod
    def ipc_serve(self, profile_id: str, handler: Callable[[List[str]], Optional[str]]):
        """Serve `handler(argv) -> str | None` for the profile; returns an object with `close()`."""

    @abc.abstractmethod
    def ipc_send(self, profile_id: str, argv: List[str]) -> str:
        """Send argv to the running instance; its reply, "" for None. Raises NoInstance."""

    # ------------------------------------------------------------ shell actions

    @abc.abstractmethod
    def get_autostart(self) -> bool: ...

    @abc.abstractmethod
    def set_autostart(self, enabled: bool) -> None: ...

    @abc.abstractmethod
    def open_path(self, path: str) -> None: ...

    @abc.abstractmethod
    def open_url(self, url: str) -> None: ...

    @abc.abstractmethod
    def edit_file(self, path: str) -> None: ...

    @abc.abstractmethod
    def trash(self, path: str) -> bool:
        """Move a file to the trash: True when done, False when it does not exist or cannot be moved."""

    # ------------------------------------------------------------ locations, tools, geometry

    @abc.abstractmethod
    def known_folders(self) -> Dict[str, str]:
        """Absolute paths for `config`, `cache`, `pictures`, `system_wallpapers`."""

    @abc.abstractmethod
    def tool_path(self, name: str) -> Optional[str]:
        """Path of an external tool (`magick`, `variety-slideshow`, ...), or None."""

    @abc.abstractmethod
    def subprocess_kwargs(self) -> dict:
        """Extra keyword arguments for every subprocess the core starts."""

    @abc.abstractmethod
    def display_geometry(self) -> DisplayGeometry: ...

    @abc.abstractmethod
    def find_font_file(self, family: str, weight: str, style: str) -> Optional[str]: ...

    @abc.abstractmethod
    def capabilities(self) -> Capabilities: ...
