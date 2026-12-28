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

r"""Hook runners on Windows.
`subprocess` is used by attribute, so tests replace it.

`run_hook(path, args, *, timeout)` never raises:
- `.bat`, `.cmd`: one command string `cmd.exe /d /s /c ""<path>" <E>"`, `<E>` =
  `subprocess.list2cmdline(args)` with `^` before each of `( ) % ! ^ " < > & |`. `/s` and the
  outer quote pair let a hook path with a space run. `"` and `^` arrive intact only
  through the `VARIETY_*` variables.
- `.ps1`: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <path> <args>`; rc not in
  (0, 3) → `Get-ExecutionPolicy -List` once, its output logged at WARNING.
- `.py`: source `[sys.executable, path, *args]`; frozen: the first `py.exe`, else `python.exe`, on
  `PATH` outside `%LOCALAPPDATA%\Microsoft\WindowsApps`; `sys.executable` is never used when
  frozen. None found → WARNING, `HookResult(None, "", False)`.
- Other extensions (`.sh`, none) → WARNING, `HookResult(None, "", False)`.
- Four args → `VARIETY_WALLPAPER`, `VARIETY_AUTO`, `VARIETY_ORIGINAL`, `VARIETY_DISPLAY_MODE` in a
  copy of the environment.
- Every run: `Popen` with pipes, `errors="replace"` (undecodable output in the
  ANSI code page would kill the reader thread) and `CREATE_NO_WINDOW`, `communicate(timeout)`. On timeout the
  tree is killed with `taskkill /F /T /PID` and the pipes drained with a 5 s bound:
  `subprocess.run(timeout=)` waits for grandchildren holding the pipe (11.2 s for a 2 s
  timeout). OSError → WARNING, `HookResult(-1, "", False)`.
"""

import logging
import os
import subprocess
import sys

from variety.platform.base import HOOK_HANDLED, HookResult

logger = logging.getLogger("variety")

ENV_NAMES = ("VARIETY_WALLPAPER", "VARIETY_AUTO", "VARIETY_ORIGINAL", "VARIETY_DISPLAY_MODE")
CMD_META = '()%!^"<>&|'
KILL_TIMEOUT = 5
POLICY_TIMEOUT = 10


def _isfile(path):
    return os.path.isfile(path)


def _cmd_line(path, args):
    escaped = "".join("^" + c if c in CMD_META else c for c in subprocess.list2cmdline(args))
    tail = " " + escaped if escaped else ""
    return 'cmd.exe /d /s /c ""%s"%s"' % (path, tail)


def _frozen_python():
    local = os.environ.get("LOCALAPPDATA", "")
    alias = os.path.normcase(os.path.join(local, "Microsoft", "WindowsApps")) if local else None
    entries = [e for e in os.environ.get("PATH", "").split(os.pathsep) if e]
    entries = [e for e in entries if os.path.normcase(e.rstrip("\\/")) != alias]
    for exe in ("py.exe", "python.exe"):
        for entry in entries:
            candidate = os.path.join(entry, exe)
            if _isfile(candidate):
                return candidate
    return None


def _command(path, args):
    """The command for `path`, or None (logged) when no runner applies."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".bat", ".cmd"):
        return _cmd_line(path, args)
    if ext == ".ps1":
        return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path,
                *args]
    if ext == ".py":
        if not getattr(sys, "frozen", False):
            return [sys.executable, path, *args]
        exe = _frozen_python()
        if exe is None:
            logger.warning("hook %s: no py.exe or python.exe on PATH (frozen build)", path)
            return None
        return [exe, path, *args]
    logger.warning("hook %s: no runner for %r on Windows", path, ext or "(no extension)")
    return None


def _kill_tree(proc):
    try:
        subprocess.run(["taskkill.exe", "/F", "/T", "/PID", str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=KILL_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as e:
        logger.warning("hook: taskkill failed for pid %s: %s", proc.pid, e)
    try:
        proc.communicate(timeout=KILL_TIMEOUT)
    except subprocess.TimeoutExpired:
        pass


def _log_policy():
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                            "Get-ExecutionPolicy -List"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=POLICY_TIMEOUT)
        logger.warning("hook: PowerShell execution policy:\n%s", r.stdout)
    except (OSError, subprocess.SubprocessError) as e:
        logger.warning("hook: Get-ExecutionPolicy -List failed: %s", e)


def run_hook(path, args, *, timeout):
    cmd = _command(path, list(args))
    if cmd is None:
        return HookResult(None, "", False)
    kwargs = {}
    if len(args) == 4:
        env = dict(os.environ)
        env.update(zip(ENV_NAMES, args))
        kwargs["env"] = env
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
                                **kwargs)
    except OSError as e:
        logger.warning("hook %s: cannot start: %s: %s", path, type(e).__name__, e)
        return HookResult(-1, "", False)
    try:
        out, _err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        logger.warning("hook %s: timed out after %s s; killing the process tree", path, timeout)
        _kill_tree(proc)
        return HookResult(None, "", True)
    rc = proc.returncode
    if cmd[0:1] == ["powershell.exe"] and rc not in (0, HOOK_HANDLED):
        _log_policy()
    return HookResult(rc, out or "", False)
