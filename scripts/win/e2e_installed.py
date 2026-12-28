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

r"""End to end on the installed build: install, start, client checks, uninstall, residue.

Usage: e2e_installed.py --installer PATH --run-id ID [--temp-root DIR] [--log-root DIR]
                        [--install-only | --uninstall-only]
                        [--known-bad stopped] [--ac8 [--ac8-source unsplash]]

`--ac8`: install, `ac8_profile` (internet on in this profile only, one Wallhaven source,
`download_folder` = `ac8_folder(run_id)` under the log root), start; A-01 an image in that
folder in 180 s, A-02 `--set` it with `--get` and the SPI read-back, I-01, A-03 the log scan for
held-file lines; after the uninstall A-04 (E-11..E-16) and `NET` (`ac8_net`: URL hosts of the
fetch lines inside `AC8_HOSTS` and `SERVER_OPTIONS_HOST`).

Folders: install `%LOCALAPPDATA%\Programs\VarietyE2E`; profile
`<TEMP_ROOT>\<run id>\e2e_profile`; work `<TEMP_ROOT>\<run id>\e2e_work` (`tmp`, `ipc`, `p2`,
`p3`, install and uninstall logs); record and log copies under `<LOG_ROOT>\<run id>`.
`TEMP_ROOT` defaults to `variety-e2e` in the system temp folder and `LOG_ROOT` to `build\e2e`
in the clone (ignored by git); `--temp-root` and `--log-root` replace them.

Order: E-01 guard (no existing install; refusal → exit 2 before `desktop_guard`, nothing created); inside
`desktop_guard()` (`tests/live/_desktop_state.py` `preserved_desktop_state`): E-02 install,
E-03 uninstall key, E-04 shortcut, E-05 start, E-09 DPI of the running `Variety.exe` (read while
it runs, reported in E order), E-06 rotation, the I-checks (I-02..I-25, I-01 last; E-07 and
E-08 inside I-18), E-10, E-17; then always E-11 uninstall, E-12..E-15 residue, E-16 cleanup.
`--known-bad stopped`: install, no start, I-25, I-09, I-03 through the client, then uninstall.

Every child gets `child_env(work)`: `TEMP`/`TMP` = `<work>\tmp`, `VARIETY_IPC_KEY_DIR` =
`<work>\ipc`, no locale variable, no `QT_QPA_PLATFORM` (native platform), no `VARIETY_PLATFORM`
(a pytest process sets it to `fake`, `tests/conftest.py:13`), no `PIP_NO_INDEX` and no
`VARIETY_TEST_LIFT` (harness variables). Exit 0 when every
check is PASS or SKIPPED, 1 on a FAIL, 2 on a refusal or a desktop refusal on enter.
The full interface is in `tests/checks/test_e2e_installed.py` and
`tests/live/test_e2e_installed.py` (docstrings).
"""

import argparse
import contextlib
import ctypes
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLONE = HERE.parents[1]
if str(CLONE) not in sys.path:
    sys.path.insert(0, str(CLONE))

from variety_lib import varietyconfig  # noqa: E402

TEMP_ROOT = Path(tempfile.gettempdir()) / "variety-e2e"
LOG_ROOT = CLONE / "build" / "e2e"
LIVE_CONF = CLONE / "tests" / "live" / "fixtures" / "live_variety.conf"
FIXTURES = CLONE / "tests" / "fixtures"
QUOTES_DIR = CLONE / "variety" / "plugins" / "builtin" / "quotes"
UIA_PS1 = HERE / "e2e_uia.ps1"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _build():
    spec = importlib.util.spec_from_file_location(
        "e2e_build", CLONE / "packaging" / "windows" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


UNINSTALL_KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + _build().APP_ID + "_is1"
CLIENT_TIMEOUT_S = 30
INSTALL_TIMEOUT_S = 120
START_WAIT_S = 60
EXIT_WAIT_S = 20
WINDOW_WAIT_S = 10
CONF_WAIT_S = 5
POLL_S = 0.25
LOAD_GUARD_S = 1.5
LOCALE_VARS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
# The fake-platform variables `tests/conftest.py` sets in a pytest process.
TEST_ENV_VARS = ("QT_QPA_PLATFORM", "VARIETY_PLATFORM")
# Allow-list: a child gets only these names (compared
# upper-case) from the base, plus `TEMP`, `TMP`, `VARIETY_IPC_KEY_DIR`; a step that needs
# another variable sets it explicitly. Locale, fake-platform and harness variables are outside.
BASE_ENV_VARS = (
    "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATH", "PATHEXT", "OS",
    "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "COMPUTERNAME", "USERNAME", "USERDOMAIN",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
    "ALLUSERSPROFILE", "PUBLIC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "PSMODULEPATH")
# Wallhaven run: the hosts the installed app may name in its log with internet on.
AC8_HOSTS = ("wallhaven.cc", "w.wallhaven.cc")
SERVER_OPTIONS_HOST = "raw.githubusercontent.com"
AC8_WAIT_S = 180
SOURCE_NAME = "variety-e2e-source"
NOTICES = "THIRD_PARTY_NOTICES.txt"
WP_PATTERN = "Calling do_set_wp"
RECEIVED = "Received command"
DPI_LINE = "SetProcessDpiAwarenessContext() failed"
VERDICTS = ("PASS", "FAIL", "SKIPPED")


# ------------------------------------------------------------------ folders (call time)


def install_dir():
    return Path(os.environ["LOCALAPPDATA"]) / "Programs" / "VarietyE2E"


def start_menu_dir():
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Variety"


def default_profile():
    return Path(os.environ["APPDATA"]) / "variety"


def paths(run_id):
    base = Path(TEMP_ROOT) / run_id
    work = base / "e2e_work"
    return {"profile": base / "e2e_profile", "work": work, "p2": work / "p2", "p3": work / "p3",
            "log": Path(LOG_ROOT) / run_id}


# ------------------------------------------------------------------ seams (real host)


def reg_key_exists(sub):
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ))
        return True
    except FileNotFoundError:
        return False


def reg_values(sub):
    out = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ)
    except FileNotFoundError:
        return out
    try:
        i = 0
        while True:
            try:
                name, value, typ = winreg.EnumValue(key, i)
            except OSError:
                break
            out[name] = (value, typ)
            i += 1
    finally:
        winreg.CloseKey(key)
    return out


def run(argv, env, timeout):
    return subprocess.run([str(a) for a in argv], env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL)


def desktop_guard():
    from tests.live._desktop_state import preserved_desktop_state
    return preserved_desktop_state()


def write_source_name(path, name):
    from variety.core import metadata
    if not metadata.write(str(path), {"sourceName": name}):
        raise RuntimeError("sourceName not written: %s" % path)


# ------------------------------------------------------------------ argv and env


def child_env(work, base=None):
    base = os.environ if base is None else base
    env = {name: value for name, value in base.items() if name.upper() in BASE_ENV_VARS}
    work = Path(work)
    env["TEMP"] = env["TMP"] = str(work / "tmp")
    env["VARIETY_IPC_KEY_DIR"] = str(work / "ipc")
    return env


def install_argv(installer, work):
    return [str(installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/DIR=%s" % install_dir(),
            "/LOG=%s" % (Path(work) / "install.log")]


def uninstall_argv(work):
    return [str(install_dir() / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES",
            "/LOG=%s" % (Path(work) / "uninstall.log")]


def client_argv(profile, *args):
    return [str(install_dir() / "variety-cli.exe"), "--profile", str(profile)] + list(args)


def client(profile, work, *args):
    r = run(client_argv(profile, *args), child_env(work), CLIENT_TIMEOUT_S)
    return r.returncode, r.stdout or "", r.stderr or ""


# ------------------------------------------------------------------ install guard


def _parts(p):
    return [x.lower() for x in Path(os.path.abspath(str(p))).parts]


def _inside(p, root, strict=True):
    pp, rp = _parts(p), _parts(root)
    return pp[:len(rp)] == rp and (len(pp) > len(rp) or not strict)


def _names_forbidden(arg, forbidden):
    for piece in [arg] + str(arg).split("="):
        piece = piece.strip().strip('"')
        if not piece or not (":" in piece or piece.startswith("\\")):
            continue
        if any(_inside(piece, f, strict=False) for f in forbidden):
            return True
    return False


def guard(install, profile, work, argv, check_existing=True):
    """Pre-install guard: a refusal text, or None."""
    if _parts(install) != _parts(install_dir()):
        return "install folder %s is not %s" % (install, install_dir())
    for label, p in (("profile", profile), ("work", work)):
        if not _inside(p, TEMP_ROOT):
            return "%s folder %s is not inside %s" % (label, p, TEMP_ROOT)
    forbidden = [Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Variety", default_profile()]
    for arg in argv or []:
        if _names_forbidden(str(arg), forbidden):
            return "argument names a real Variety folder: %s" % arg
    if not check_existing:
        return None
    if install_dir().exists():
        return "install folder exists: %s" % install_dir()
    if reg_key_exists(UNINSTALL_KEY):
        return "uninstall key exists: HKCU\\%s" % UNINSTALL_KEY
    if start_menu_dir().exists():
        return "Start menu folder exists: %s" % start_menu_dir()
    present = sorted(n for n in reg_values(RUN_KEY) if n.startswith("Variety"))
    if present:
        return "Run value exists: %s" % ", ".join(present)
    return None


# ------------------------------------------------------------------ profile


def quote_source_names():
    names = []
    for f in sorted(QUOTES_DIR.glob("*.py")):
        names += re.findall(r'"name":\s*"([^"]+)"', f.read_text(encoding="utf-8"))
    return names


def seed_profile(profile, *, firstrun=True):
    profile = Path(profile)
    images = profile / "images"
    images.mkdir(parents=True, exist_ok=True)
    disabled = "|".join(n for n in quote_source_names() if n != "Local text files")
    lines = []
    for ln in LIVE_CONF.read_text(encoding="utf-8").splitlines():
        if re.match(r"\s*(quotes_enabled|quotes_disabled_sources|internet_enabled)\s*=", ln):
            continue
        lines.append(ln)
    # internet_enabled off: the run allows no network; `server_options_thread`
    # returns when it is off (`variety/core/engine.py:930`).
    lines += ["internet_enabled = False",
              "quotes_enabled = True", "quotes_disabled_sources = %s" % disabled, "",
              "[sources]", "src1 = True|folder|%s" % images,
              "src2 = False|favorites|The Favorites folder",
              "src3 = False|fetched|The Fetched folder", ""]
    (profile / "variety.conf").write_text("\n".join(lines), encoding="utf-8")
    shutil.copyfile(FIXTURES / "wp_a.jpg", images / "wp_a.jpg")
    shutil.copyfile(FIXTURES / "wp_b.jpg", images / "wp_b.jpg")
    shutil.copyfile(FIXTURES / "wp_a.jpg", images / "wp_c.jpg")
    write_source_name(images / "wp_c.jpg", SOURCE_NAME)
    if firstrun:
        (profile / ".firstrun").write_text("", encoding="utf-8")
    (profile / ".version").write_text(varietyconfig.get_version(), encoding="utf-8")
    return profile


# ------------------------------------------------------------------ Wallhaven download run


def ac8_folder(run_id):
    """The download folder under the log root; a log root inside a synced folder (OneDrive)
    keeps the held-file case A-03 scans for."""
    return Path(LOG_ROOT) / run_id / "ac8_downloaded"


def ac8_profile(profile, run_id, *, source="wallhaven"):
    """`seed_profile`, then `internet_enabled = True` (this profile only),
    `download_folder`, the folder source off and one enabled downloader source."""
    profile = seed_profile(profile)
    conf = profile / "variety.conf"
    head = []
    for ln in conf.read_text(encoding="utf-8").splitlines():
        if ln.strip() == "[sources]":
            break
        if re.match(r"\s*(internet_enabled|download_folder)\s*=", ln):
            continue
        head.append(ln)
    line = "True|wallhaven|nature" if source == "wallhaven" else "True|unsplash|Unsplash.com"
    head += ["internet_enabled = True", "download_folder = %s" % ac8_folder(run_id), "",
             "[sources]", "src1 = False|folder|%s" % (profile / "images"),
             "src2 = False|favorites|The Favorites folder",
             "src3 = False|fetched|The Fetched folder", "src4 = %s" % line, ""]
    conf.write_text("\n".join(head), encoding="utf-8")
    return profile


def _is_image(path):
    from variety.Util import Util
    try:
        return bool(Util.is_image(str(path), check_contents=True))
    except Exception:
        return False


def wait_download(folder, *, now=time.monotonic, sleep=time.sleep, limit_s=AC8_WAIT_S,
                  poll_s=5):
    """A-01: the first image file under `folder` (the downloader writes into a subfolder
    named by its source, `variety/plugins/downloaders/Downloader.py:52-55`)."""
    folder = Path(folder)
    t0 = now()
    while True:
        files = sorted(p for p in folder.rglob("*") if p.is_file()
                       and p.suffix.lower() not in (".partial", ".json", ".txt"))
        hit = next((p for p in files if _is_image(p)), None)
        if hit is not None:
            return entry("A-01", "wait for a download in %s" % folder, "an image file",
                         "in %s s" % limit_s, "after %.0f s: %s" % (now() - t0, hit), "PASS")
        if now() - t0 >= limit_s:
            return entry("A-01", "wait for a download in %s" % folder, "an image file",
                         "in %s s" % limit_s, "none in %s s; files %d" % (limit_s, len(files)),
                         "FAIL")
        sleep(poll_s)


_RP2_RE = re.compile(r"PermissionError|WinError 5\b|WinError 32\b")


def scan_log(text):
    """A-03: no held-file line (`PermissionError`, `WinError 5` or `WinError 32`)."""
    hits = [ln for ln in str(text).splitlines() if _RP2_RE.search(ln)]
    return entry("A-03", "variety.log scan", "PermissionError / WinError 5 / WinError 32 lines",
                 "none", ("held-file lines: %d; first: %s" % (len(hits), hits[0].strip()[:300])
                                 if hits else "0 lines"), "FAIL" if hits else "PASS")


_URL_RE = re.compile(r"https?://([^/\s'\"?:#]+)", re.IGNORECASE)


def ac8_net(lines):
    """NET: the hosts of the URLs in the fetch lines; PASS when each is in AC8_HOSTS
    or is SERVER_OPTIONS_HOST (recorded), FAIL naming any other host (a stop)."""
    counts = {}
    for ln in network_lines(lines):
        for host in _URL_RE.findall(ln):
            host = host.lower()
            counts[host] = counts.get(host, 0) + 1
    other = sorted(h for h in counts if h not in AC8_HOSTS and h != SERVER_OPTIONS_HOST)
    found = "hosts %s" % json.dumps(dict(sorted(counts.items())))
    if other:
        found += "; outside the allowed hosts: %s" % ", ".join(other)
    return entry("NET", "variety.log fetch-line hosts", "URL hosts",
                 "%s; %s recorded" % (", ".join(AC8_HOSTS), SERVER_OPTIONS_HOST), found,
                 "FAIL" if other else "PASS")


# ------------------------------------------------------------------ record


def entry(id, command, observable, expected, found, verdict):
    if verdict not in VERDICTS:
        raise ValueError("verdict %r not in %s" % (verdict, VERDICTS))
    return {"id": id, "command": command, "observable": observable, "expected": expected,
            "found": found, "verdict": verdict}


def write_record(path, entries, **extra):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"checks": list(entries)}
    data.update(extra)
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def exit_code(entries):
    return 1 if any(x["verdict"] == "FAIL" for x in entries) else 0


# ------------------------------------------------------------------ I-checks


def _i(n, dest, args, observable, irreversible=False):
    return {"id": "I-%02d" % n, "dest": dest, "args": list(args), "irreversible": irreversible,
            "observable": observable}


I_CHECKS = [
    _i(1, "quit", ["--quit"], "Variety.exe exits in 20 s with code 0"),
    _i(2, "args", ["{profile}\\images\\wp_c.jpg"], "after --next, --get = the queued path"),
    _i(3, "set_options", ["--set-option", "change_interval", "60"],
       "variety.conf change_interval = 60 in 5 s"),
    _i(4, "trash", ["--trash"], "Recycle Bin item (E2T-01)", irreversible=True),
    _i(5, "favorite", ["--favorite"], "<p>\\Favorites\\<current name> exists"),
    _i(6, "movefavorite", ["--move-to-favorites"],
       "after --set <p>\\images\\wp_a.jpg: the current file left <p>\\images and is in "
       "<p>\\Favorites"),
    _i(7, "set_wallpaper", ["--set", "{profile}\\images\\wp_b.jpg"],
       "--get = that path; SPI read-back"),
    _i(8, "fast_forward", ["--fast-forward"], "--get differs from the value before"),
    _i(9, "next", ["--next"], "--get differs"),
    _i(10, "previous", ["--previous"], "--get = the value before I-09"),
    _i(11, "pause", ["--pause"], "variety.conf change_enabled = False in 5 s"),
    _i(12, "resume", ["--resume"], "variety.conf change_enabled = True in 5 s"),
    _i(13, "toggle_pause", ["--toggle-pause"], "variety.conf change_enabled flipped in 5 s"),
    _i(14, "toggle_no_effects", ["--toggle-no-effects"],
       "a Calling do_set_wp line after the call's Received command line in 5 s"),
    _i(15, "history", ["--history"], "a visible window in 10 s; again → hidden in 10 s"),
    _i(16, "downloads", ["--downloads"], "a visible window in 10 s; again → hidden in 10 s"),
    _i(17, "selector", ["--selector"], "a visible window in 10 s; again → hidden in 10 s"),
    _i(18, "preferences", ["--preferences"],
       "Preferences visible in 10 s; WindowPattern.Close → gone in 10 s"),
    _i(19, "quotes_fast_forward", ["--quotes-fast-forward"],
       "a Calling do_set_wp line after the call's Received command line in 5 s"),
    _i(20, "quotes_next", ["--quotes-next"],
       "a Calling do_set_wp line after the call's Received command line in 5 s"),
    _i(21, "quotes_previous", ["--quotes-previous"],
       "a Calling do_set_wp line after the call's Received command line in 5 s"),
    _i(22, "quotes_toggle_pause", ["--quotes-toggle-pause"],
       "variety.conf quotes_change_enabled flipped in 5 s"),
    _i(23, "quotes_save_favorite", ["--quotes-save-favorite"],
       "<p>\\favorite_quotes.txt gains the current quote"),
    _i(24, "show_meta", ["--meta"], "stdout JSON holds the written sourceName"),
    _i(25, "show_current", ["--get"], "stdout = the current path"),
]
_BY_ID = {c["id"]: c for c in I_CHECKS}
RUN_ORDER = ["I-%02d" % n for n in range(2, 26)] + ["I-01"]


# ------------------------------------------------------------------ log window


_NET_RE = re.compile(r"server_options_thread\(\)|https?://")
_NET_SKIP_RE = re.compile(r": (load|_walk_modules|log_options)\(\) ")


def network_lines(lines):
    """The log lines that record an outbound fetch."""
    return [ln for ln in lines if _NET_RE.search(ln) and not _NET_SKIP_RE.search(ln)]


def _count(lines, pattern):
    return sum(1 for ln in lines if pattern in ln)


def wait_log_line(read_log, after, pattern, *, quiet_s=LOAD_GUARD_S, limit_s=CONF_WAIT_S,
                  now=time.monotonic, sleep=time.sleep, poll_s=POLL_S, quiet_cap_s=30.0):
    last, t_quiet = _count(read_log(), pattern), now()
    t_start = t_quiet
    while now() - t_quiet < quiet_s and now() - t_start < quiet_cap_s:
        sleep(poll_s)
        c = _count(read_log(), pattern)
        if c != last:
            last, t_quiet = c, now()
    mark = len(read_log())
    t0 = now()
    rc, _out, _err = after()
    if rc != 0:
        return "FAIL", "exit %s" % rc
    while True:
        lines = read_log()[mark:]
        recv = next((i for i, ln in enumerate(lines) if RECEIVED in ln), None)
        if recv is not None:
            hit = next((ln for ln in lines[recv + 1:] if pattern in ln), None)
            if hit is not None:
                return "PASS", "after %.2f s: %s" % (now() - t0, hit.strip()[:200])
        if now() - t0 >= limit_s:
            return "FAIL", ("no %s line after the Received command line in %s s (Received "
                            "line %s)" % (pattern, limit_s, "seen" if recv is not None else
                                          "absent"))
        sleep(poll_s)


# ------------------------------------------------------------------ windows, UIA, DPI


def windows(pid):
    """Visible top-level windows of `pid`: [(hwnd, title)]."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [proc, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    out = []

    def cb(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            out.append((int(hwnd or 0), buf.value))
        return True

    user32.EnumWindows(proc(cb), 0)
    return out


def uia(action, hwnd=0, path=""):
    argv = ["pwsh.exe", "-NoProfile", "-File", str(UIA_PS1), "-Action", action]
    if hwnd:
        argv += ["-Hwnd", str(int(hwnd))]
    if path:
        argv += ["-Path", str(path)]
    r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    try:
        data = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        data = {"error": (r.stdout + r.stderr).strip()[-300:]}
    data["rc"] = r.returncode
    return data


def _frozen_smoke():
    spec = importlib.util.spec_from_file_location("e2e_frozen_smoke", HERE / "frozen_smoke.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def process_awareness(pid):
    return _frozen_smoke().process_awareness(pid)


def read_wallpaper():
    from tests.live._desktop_state import read_wallpaper as rw
    return rw()


def _image_paths_under(root):
    """[(pid, image path)] of running processes whose image lies under `root`."""
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                               ctypes.POINTER(wintypes.DWORD)]
    arr = (wintypes.DWORD * 4096)()
    needed = wintypes.DWORD()
    psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed))
    out = []
    for pid in arr[:needed.value // ctypes.sizeof(wintypes.DWORD)]:
        h = k32.OpenProcess(0x1000, False, pid)
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                if _inside(buf.value, root):
                    out.append((int(pid), buf.value))
        finally:
            k32.CloseHandle(h)
    return out


def _terminate(pid):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k32.OpenProcess(0x0001, False, pid)
    if h:
        try:
            k32.TerminateProcess(h, 1)
        finally:
            k32.CloseHandle(h)


def end_installed_processes():
    """Terminate every process whose image lies under the install folder; -> their list."""
    found = _image_paths_under(install_dir())
    for pid, _image in found:
        _terminate(pid)
    return found


# ------------------------------------------------------------------ single checks


def check_run_value(profile, install, cid="E-07"):
    from variety.platform.windows import autostart

    name = autostart.value_name(str(profile), str(default_profile()))
    data = '"%s" --profile "%s"' % (Path(install) / "Variety.exe", os.path.abspath(str(profile)))
    values = reg_values(RUN_KEY)
    found = {n: v for n, v in values.items() if n.startswith("Variety")}
    ok = values.get(name) == (data, winreg.REG_SZ) and "Variety" not in values
    return entry(cid, "read HKCU\\%s" % RUN_KEY, "Run value %s" % name,
                 "%s = %s REG_SZ; no value named Variety" % (name, data),
                 json.dumps({n: [v[0], v[1]] for n, v in found.items()}),
                 "PASS" if ok else "FAIL")


def observe_rotation(read, *, now=time.monotonic, sleep=time.sleep, limit_s=150, poll_s=5):
    start = now()
    last = read()
    seen = [last]
    while now() - start < limit_s:
        sleep(poll_s)
        v = read()
        if v != last:
            seen.append(v)
            last = v
            if len(seen) >= 3:
                return entry("E-06", "--get every %s s" % poll_s, "--get value",
                             "two changes in %s s" % limit_s,
                             "changes at %.0f s: %s" % (now() - start, seen), "PASS")
    return entry("E-06", "--get every %s s" % poll_s, "--get value",
                 "two changes in %s s" % limit_s, "%d change(s): %s" % (len(seen) - 1, seen),
                 "FAIL")


def residue_checks():
    run_names = sorted(n for n in reg_values(RUN_KEY) if n.startswith("Variety"))
    out = [entry("E-12", "read HKCU\\" + RUN_KEY, "Variety* values", "none",
                 ", ".join(run_names) or "none", "FAIL" if run_names else "PASS")]
    for cid, label, present in (
            ("E-13", str(install_dir()), install_dir().exists()),
            ("E-14", "HKCU\\" + UNINSTALL_KEY, reg_key_exists(UNINSTALL_KEY)),
            ("E-15", str(start_menu_dir()), start_menu_dir().exists())):
        out.append(entry(cid, "exists %s" % label, label, "absent",
                         "present" if present else "absent", "FAIL" if present else "PASS"))
    return out


# ------------------------------------------------------------------ run_ipc


def _norm(p):
    return os.path.normcase(os.path.normpath(str(p))) if p else ""


def _conf(profile, key):
    from configobj import ConfigObj
    try:
        cfg = ConfigObj(str(Path(profile) / "variety.conf"), encoding="utf8")
        return cfg.get(key)
    except Exception:
        return None


def run_ipc(profile, work, client, *, read_log=None, now=time.monotonic, sleep=time.sleep,
            windows=None, process=None, uia=None, side=None, install=None):
    """The 25 I-checks in RUN_ORDER (see the docstring of the end-to-end test). E-07 and E-08 go to `side`."""
    profile = Path(profile)
    windows = windows or globals()["windows"]
    uia = uia or globals()["uia"]
    side = side if side is not None else []
    install = install or install_dir()
    pid = process.pid if process is not None else None
    if read_log is None:
        def read_log():
            try:
                return (profile / "variety.log").read_text(
                    encoding="utf-8", errors="replace").splitlines()
            except OSError:
                return []
    state = {}
    out = []

    def call(args):
        try:
            rc, so, se = client(list(args))
        except subprocess.TimeoutExpired:
            return None, "timeout"
        if rc != 0:
            return None, "exit %s: %s" % (rc, (se or so).strip()[-200:])
        return so, None

    def get():
        so, err = call(["--get"])
        return None if err else so.strip()

    def poll(fn, limit):
        t0 = now()
        while True:
            v = fn()
            if v:
                return v
            if now() - t0 >= limit:
                return v
            sleep(POLL_S)

    def mk(cid, expected, found, ok):
        c = _BY_ID[cid]
        args = [a.format(profile=profile) for a in c["args"]]
        return entry(cid, " ".join(args), c["observable"], expected, found,
                     "PASS" if ok else "FAIL")

    def window_toggle(cid, flag):
        base = {h for h, _t in windows(pid)} if pid else set()
        so, err = call([flag])
        if err:
            return mk(cid, "visible, then hidden", err, False)
        new = poll(lambda: [w for w in windows(pid) if w[0] not in base] if pid else [],
                   WINDOW_WAIT_S)
        if not new:
            return mk(cid, "visible, then hidden", "no new visible window in 10 s", False)
        so, err = call([flag])
        if err:
            return mk(cid, "visible, then hidden", "shown %r; second call %s" % (new, err), False)
        gone = poll(lambda: not [w for w in windows(pid) if w[0] == new[0][0]], WINDOW_WAIT_S)
        return mk(cid, "visible, then hidden", "shown %r; hidden %s" % (new, bool(gone)),
                  bool(gone))

    def conf_flip(cid, key, flag, want=None, default="True"):
        before = _conf(profile, key) or default
        target = want if want is not None else ("False" if before == "True" else "True")
        so, err = call([flag])
        if err:
            return mk(cid, "%s = %s" % (key, target), err, False)
        got = poll(lambda: _conf(profile, key) == target, CONF_WAIT_S)
        return mk(cid, "%s = %s" % (key, target),
                  "before %s; now %s" % (before, _conf(profile, key)), bool(got))

    def log_window(cid, flag):
        def after():
            try:
                return client([flag])
            except subprocess.TimeoutExpired:
                return "timeout", "", ""
        verdict, found = wait_log_line(read_log, after, WP_PATTERN, now=now, sleep=sleep)
        if found == "exit timeout":
            found = "timeout"
        return mk(cid, "a %s line after the Received command line in 5 s" % WP_PATTERN,
                  found, verdict == "PASS")

    for cid in RUN_ORDER:
        if cid == "I-04":
            out.append(entry("I-04", "--trash", _BY_ID["I-04"]["observable"], "E2T-01",
                             "skipped and counted (no --run-irreversible)", "SKIPPED"))
            continue
        if cid == "I-02":
            # `process_urls` inserts the file only when it is neither the
            # current file nor the one before it (`variety/core/commands.py:506-507`), and
            # its fetch thread (`:457`, started `:525`) runs after the client returns. When the
            # E-06 rotation has just set wp_c.jpg, nothing is inserted and `--next` picks
            # wp_b.jpg. The e2e sets wp_a.jpg first and sends
            # `--next` only after the `Adding fetched file <target>` line.
            # Rotation is paused around the queue call; `--resume` is
            # sent on every path before I-03. `next_wallpaper` is a manual change and runs
            # while paused.
            target = profile / "images" / "wp_c.jpg"
            setup = profile / "images" / "wp_a.jpg"
            _so, perr = call(["--pause"])
            try:
                so, err = call(["--set", str(setup)])
                if err:
                    out.append(mk(cid, str(target), "--set %s: %s" % (setup, err), False))
                    continue
                poll(lambda: _norm(get()) == _norm(setup), WINDOW_WAIT_S)
                mark = len(read_log())
                so, err = call([str(target)])
                if not err:
                    added = "Adding fetched file %s" % target
                    poll(lambda: any(added in ln for ln in read_log()[mark:]), CONF_WAIT_S)
                    so, err = call(["--next"])
                if err:
                    out.append(mk(cid, str(target), err, False))
                    continue
                got = poll(lambda: _norm(get()) == _norm(target), WINDOW_WAIT_S)
                found = "--get %s" % get()
                if perr:
                    found += "; --pause %s" % perr
                out.append(mk(cid, str(target), found, bool(got)))
            finally:
                _so, rerr = call(["--resume"])
                if rerr and out and out[-1]["id"] == cid:
                    out[-1]["found"] += "; --resume %s" % rerr
        elif cid == "I-03":
            so, err = call(["--set-option", "change_interval", "60"])
            if err:
                out.append(mk(cid, "change_interval = 60", err, False))
                continue
            got = poll(lambda: _conf(profile, "change_interval") == "60", CONF_WAIT_S)
            out.append(mk(cid, "change_interval = 60",
                          "change_interval = %s" % _conf(profile, "change_interval"), bool(got)))
        elif cid in ("I-05", "I-06"):
            if cid == "I-06":
                # I-05 left the current file in Favorites, and `move_to_favorites` skips a
                # file whose name is there (`is_in_favorites`, `variety/core/engine.py:669-671`,
                # `:1595`): I-06 moves wp_a.jpg, set first.
                setup = profile / "images" / "wp_a.jpg"
                so, err = call(["--set", str(setup)])
                if err:
                    out.append(mk(cid, "favorites", "--set %s: %s" % (setup, err), False))
                    continue
                poll(lambda: _norm(get()) == _norm(setup), WINDOW_WAIT_S)
            cur = get()
            flag = "--favorite" if cid == "I-05" else "--move-to-favorites"
            so, err = call([flag])
            if err:
                out.append(mk(cid, "favorites", err, False))
                continue
            fav = profile / "Favorites" / os.path.basename(cur or "_no_current_")
            if cid == "I-05":
                got = poll(lambda: fav.is_file(), CONF_WAIT_S)
                out.append(mk(cid, str(fav), "current %s; exists %s" % (cur, fav.is_file()),
                              bool(got) and bool(cur)))
            else:
                got = poll(lambda: fav.is_file() and not os.path.exists(cur or "_no_current_"), CONF_WAIT_S)
                out.append(mk(cid, "%s absent; %s present" % (cur, fav),
                              "source exists %s; favorite exists %s"
                              % (os.path.exists(cur or "_no_current_"), fav.is_file()),
                              bool(got) and bool(cur)))
        elif cid == "I-07":
            target = profile / "images" / "wp_b.jpg"
            t_set = time.time()
            so, err = call(["--set", str(target)])
            if err:
                out.append(mk(cid, str(target), err, False))
                continue
            got = poll(lambda: _norm(get()) == _norm(target), WINDOW_WAIT_S)
            spi = None
            if got:
                sleep(2.0)
                try:
                    spi = read_wallpaper()
                except OSError as e:
                    spi = "error %s" % e
            # Quotes are on in the seed, so the engine sets a generated `<p>\wallpaper\wallpaper-*`
            # file (`variety/core/engine.py:1136-1157`); either that file, written after the
            # call, or the target itself is the read-back.
            gen = (spi and _inside(spi, profile / "wallpaper")
                   and os.path.basename(spi).startswith("wallpaper-")
                   and os.path.isfile(spi) and os.path.getmtime(spi) >= t_set - 1)
            ok = bool(got) and spi is not None and (_norm(spi) == _norm(target) or bool(gen))
            state["spi"] = spi
            out.append(mk(cid, "%s; SPI = it or a new <p>\\wallpaper\\wallpaper-* file"
                          % target, "--get %s; SPI %s" % (get(), spi), ok))
        elif cid in ("I-08", "I-09"):
            before = get()
            if cid == "I-09":
                state["before9"] = before
            flag = "--fast-forward" if cid == "I-08" else "--next"
            so, err = call([flag])
            if err:
                out.append(mk(cid, "differs from %s" % before, err, False))
                continue
            got = poll(lambda: (lambda v: v is not None and _norm(v) != _norm(before))(get()),
                       WINDOW_WAIT_S)
            out.append(mk(cid, "differs from %s" % before, "--get %s" % get(), bool(got)))
        elif cid == "I-10":
            want = state.get("before9")
            so, err = call(["--previous"])
            if err:
                out.append(mk(cid, str(want), err, False))
                continue
            got = poll(lambda: want is not None and _norm(get()) == _norm(want), WINDOW_WAIT_S)
            out.append(mk(cid, str(want), "--get %s" % get(), bool(got)))
        elif cid == "I-11":
            out.append(conf_flip(cid, "change_enabled", "--pause", want="False"))
        elif cid == "I-12":
            out.append(conf_flip(cid, "change_enabled", "--resume", want="True"))
        elif cid == "I-13":
            out.append(conf_flip(cid, "change_enabled", "--toggle-pause"))
        elif cid in ("I-14", "I-19", "I-20", "I-21"):
            out.append(log_window(cid, _BY_ID[cid]["args"][0]))
        elif cid in ("I-15", "I-16", "I-17"):
            out.append(window_toggle(cid, _BY_ID[cid]["args"][0]))
        elif cid == "I-18":
            out.append(_preferences(mk, call, poll, windows, pid, uia, profile, install, side,
                                    sleep))
        elif cid == "I-22":
            out.append(conf_flip(cid, "quotes_change_enabled", "--quotes-toggle-pause"))
        elif cid == "I-23":
            fq = profile / "favorite_quotes.txt"
            before = fq.read_text(encoding="utf-8", errors="replace") if fq.is_file() else ""
            so, err = call(["--quotes-save-favorite"])
            if err:
                out.append(mk(cid, "file grows", err, False))
                continue

            def grown():
                if not fq.is_file():
                    return False
                text = fq.read_text(encoding="utf-8", errors="replace")
                return len(text.strip()) > len(before.strip())
            got = poll(grown, CONF_WAIT_S)
            size = fq.stat().st_size if fq.is_file() else 0
            out.append(mk(cid, "favorite_quotes.txt gains a quote",
                          "before %d chars; now %d bytes" % (len(before), size), bool(got)))
        elif cid == "I-24":
            cands = [profile / "images" / "wp_c.jpg", profile / "Favorites" / "wp_c.jpg"]
            target = next((c for c in cands if c.is_file()), cands[0])
            so, err = call(["--set", str(target)])
            if not err:
                poll(lambda: _norm(get()) == _norm(target), WINDOW_WAIT_S)
                so, err = call(["--meta"])
            if err:
                out.append(mk(cid, "sourceName %s" % SOURCE_NAME, err, False))
                continue
            try:
                meta = json.loads(so)
            except ValueError:
                meta = None
            name = meta.get("sourceName") if isinstance(meta, dict) else None
            state["current"] = str(target)
            out.append(mk(cid, "sourceName %s (file %s)" % (SOURCE_NAME, target),
                          "stdout %s" % so.strip()[:200], name == SOURCE_NAME))
        elif cid == "I-25":
            so, err = call(["--get"])
            if err:
                out.append(mk(cid, "the current path", err, False))
                continue
            want = state.get("current")
            ok = want is not None and _norm(so.strip()) == _norm(want) and os.path.isfile(want)
            out.append(mk(cid, str(want), "stdout %s" % so.strip(), ok))
        elif cid == "I-01":
            so, err = call(["--quit"])
            if err:
                out.append(mk(cid, "exit 0 in 20 s", err, False))
                continue
            if process is None:
                out.append(mk(cid, "exit 0 in 20 s", "no process to wait on", False))
                continue
            try:
                code = process.wait(timeout=EXIT_WAIT_S)
            except subprocess.TimeoutExpired:
                process.kill()
                code = "killed after 20 s"
            out.append(mk(cid, "exit 0 in 20 s", "exit %s" % code, code == 0))
    return out


def _preferences(mk, call, poll, windows, pid, uia, profile, install, side, sleep):
    """I-18 with E-07 and E-08 inside (toggles 1.5 s after the window is visible)."""
    base = {h for h, _t in windows(pid)} if pid else set()
    so, err = call(["--preferences"])
    if err:
        side += [entry("E-07", "UIA toggle on", "Run value", "set", "I-18 failed", "FAIL"),
                 entry("E-08", "UIA toggle off", "Run value", "absent", "I-18 failed", "FAIL")]
        return mk("I-18", "visible, closed", err, False)
    new = poll(lambda: [w for w in windows(pid) if w[0] not in base] if pid else [],
               WINDOW_WAIT_S)
    if not new:
        side += [entry("E-07", "UIA toggle on", "Run value", "set", "no window", "FAIL"),
                 entry("E-08", "UIA toggle off", "Run value", "absent", "no window", "FAIL")]
        return mk("I-18", "visible, closed", "no new visible window in 10 s", False)
    hwnd = new[0][0]
    sleep(LOAD_GUARD_S)
    on = uia("on", hwnd)
    e07 = poll(lambda: (lambda x: x if x["verdict"] == "PASS" else None)(
        check_run_value(profile, install)), CONF_WAIT_S)
    e07 = e07 or check_run_value(profile, install)
    e07["command"] = "UIA autostart on: %s" % json.dumps(on)
    side.append(e07)
    off = uia("off", hwnd)
    from variety.platform.windows import autostart
    name = autostart.value_name(str(profile), str(default_profile()))
    gone = poll(lambda: name not in reg_values(RUN_KEY), CONF_WAIT_S)
    side.append(entry("E-08", "UIA autostart off: %s" % json.dumps(off), "Run value %s" % name,
                      "absent in 5 s", "absent" if gone else "present",
                      "PASS" if gone else "FAIL"))
    closed = uia("close", hwnd)
    hidden = poll(lambda: not [w for w in windows(pid) if w[0] == hwnd], WINDOW_WAIT_S)
    return mk("I-18", "visible, closed", "window %r; close %s; gone %s"
              % (new[0], json.dumps(closed), bool(hidden)), bool(hidden))


# ------------------------------------------------------------------ E2T helpers and steps

_STATE = {"ipc_key": None}


def ipc_key_state():
    key = Path(os.environ["LOCALAPPDATA"]) / "variety" / "ipc.key"
    if not key.is_file():
        return "absent"
    return hashlib.sha256(key.read_bytes()).hexdigest()


def install(installer, work):
    work = Path(work)
    for sub in ("tmp", "ipc"):
        (work / sub).mkdir(parents=True, exist_ok=True)
    if _STATE["ipc_key"] is None:
        _STATE["ipc_key"] = ipc_key_state()
    argv = install_argv(installer, work)
    try:
        r = run(argv, child_env(work), INSTALL_TIMEOUT_S)
        rc = r.returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    want = ["Variety.exe", "variety-cli.exe", "imagemagick\\magick.exe", NOTICES]
    missing = [w for w in want if not (install_dir() / w).is_file()]
    return entry("E-02", " ".join(argv), "exit code; files in %s" % install_dir(),
                 "exit 0 in 120 s; %s" % ", ".join(want),
                 "exit %s; missing %s" % (rc, missing or "none"),
                 "PASS" if rc == 0 and not missing else "FAIL")


def _log_has(profile, text):
    try:
        return text in (Path(profile) / "variety.log").read_text(encoding="utf-8",
                                                                  errors="replace")
    except OSError:
        return False


def _popen(argv, work, stderr=subprocess.DEVNULL):
    return subprocess.Popen([str(a) for a in argv], env=child_env(work),
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr)


def _wait_primary(process, profile, work, limit=START_WAIT_S):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline and process.poll() is None:
        if _log_has(profile, "headless: profile"):
            break
        time.sleep(POLL_S)
    while time.monotonic() < deadline and process.poll() is None:
        try:
            rc, _o, _e = client(profile, work, "--get")
        except subprocess.TimeoutExpired:
            rc = None
        if rc == 0:
            return True
        time.sleep(1.0)
    return False


def start(profile, work):
    process = _popen([install_dir() / "Variety.exe", "--profile", profile], work)
    if not _wait_primary(process, profile, work):
        rc = process.poll()
        if rc is None:
            process.kill()
        raise RuntimeError("Variety.exe gave no --get exit 0 in %s s (exit %s)"
                           % (START_WAIT_S, rc))
    return process


def stop(process, profile, work):
    try:
        rc, _o, err = client(profile, work, "--quit")
    except subprocess.TimeoutExpired:
        rc, err = "timeout", ""
    try:
        code = process.wait(timeout=EXIT_WAIT_S)
    except subprocess.TimeoutExpired:
        process.kill()
        code = "killed"
    return entry("I-01", "--quit", "Variety.exe exit", "exit 0 in 20 s",
                 "client %s; exit %s" % (rc, code), "PASS" if rc == 0 and code == 0 else "FAIL")


def uninstall(work):
    work = Path(work)
    argv = uninstall_argv(work)
    if not Path(argv[0]).is_file():
        return entry("E-11", " ".join(argv), "exit code", "exit 0", "unins000.exe absent",
                     "FAIL")
    try:
        rc = run(argv, child_env(work), INSTALL_TIMEOUT_S).returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    deadline = time.monotonic() + INSTALL_TIMEOUT_S
    left = _image_paths_under(work / "tmp")
    while left and time.monotonic() < deadline:
        time.sleep(0.5)
        left = _image_paths_under(work / "tmp")
    while install_dir().exists() and time.monotonic() < deadline:
        time.sleep(0.5)
    return entry("E-11", " ".join(argv), "exit code; the uninstaller copy ends",
                 "exit 0; copy ended in 120 s", "exit %s; copies left %s" % (rc, left or "none"),
                 "PASS" if rc == 0 and not left else "FAIL")


def cleanup(run_id):
    p = paths(run_id)
    for key in ("profile", "work"):
        shutil.rmtree(p[key], ignore_errors=True)
    base = Path(TEMP_ROOT) / run_id
    with contextlib.suppress(OSError):
        if base.is_dir() and not any(base.iterdir()):
            base.rmdir()
    left = [str(p[k]) for k in ("profile", "work") if p[k].exists()]
    key_now = ipc_key_state()
    key_before = _STATE["ipc_key"] or key_now
    ok = not left and key_now == key_before
    return entry("E-16", "remove %s, %s" % (p["profile"], p["work"]), "folders; ipc.key",
                 "both absent; %%LOCALAPPDATA%%\\variety\\ipc.key unchanged (%s)" % key_before,
                 "left %s; ipc.key %s" % (left or "none", key_now), "PASS" if ok else "FAIL")


def check_uninstall_key():
    vals = reg_values(UNINSTALL_KEY)
    ver = vals.get("DisplayVersion", (None,))[0]
    loc = vals.get("InstallLocation", (None,))[0]
    uns = vals.get("UninstallString", (None,))[0]
    ok = (ver == varietyconfig.get_version() and loc is not None
          and _parts(loc) == _parts(install_dir())
          and uns is not None and _norm(uns.strip('"')) == _norm(install_dir() / "unins000.exe"))
    return entry("E-03", "read HKCU\\" + UNINSTALL_KEY,
                 "DisplayVersion, InstallLocation, UninstallString",
                 "%s; %s; %s" % (varietyconfig.get_version(), install_dir(),
                                 install_dir() / "unins000.exe"),
                 "%s; %s; %s" % (ver, loc, uns), "PASS" if ok else "FAIL")


def check_shortcut():
    lnk = start_menu_dir() / "Variety.lnk"
    data = uia("lnk", path=lnk)
    target = data.get("target")
    ok = bool(data.get("exists")) and target and _norm(target) == _norm(install_dir() / "Variety.exe")
    return entry("E-04", "read %s" % lnk, "shortcut target", str(install_dir() / "Variety.exe"),
                 json.dumps(data), "PASS" if ok else "FAIL")


def check_dpi(process):
    try:
        found = process_awareness(process.pid)
    except OSError as e:
        found = "error %s" % e
    return entry("E-09", "GetDpiAwarenessContextForProcess(Variety.exe)", "awareness",
                 "PerMonitorV2", found, "PASS" if found == "PerMonitorV2" else "FAIL")


def check_cli_primary(p2, work):
    """E-10: variety-cli.exe as the primary instance, natively; stderr to a file."""
    seed_profile(p2)
    err_path = Path(work) / "e10_stderr.txt"
    with open(err_path, "wb") as err_file:
        proc = _popen([install_dir() / "variety-cli.exe", "--profile", p2], work, stderr=err_file)
        try:
            up = _wait_primary(proc, p2, work)
            aware = None
            if up:
                try:
                    aware = process_awareness(proc.pid)
                except OSError as e:
                    aware = "error %s" % e
            try:
                rc, _o, _e = client(p2, work, "--quit")
            except subprocess.TimeoutExpired:
                rc = "timeout"
            try:
                code = proc.wait(timeout=EXIT_WAIT_S)
            except subprocess.TimeoutExpired:
                proc.kill()
                code = "killed"
        finally:
            if proc.poll() is None:
                proc.kill()
    text = err_path.read_text(encoding="utf-8", errors="replace")
    hit = DPI_LINE in text
    ok = up and not hit and aware == "PerMonitorV2" and rc == 0 and code == 0
    return entry("E-10", "variety-cli.exe --profile %s (primary); --get; --quit" % p2,
                 "stderr; awareness", "no %r line; PerMonitorV2" % DPI_LINE,
                 "--get ok %s; awareness %s; stderr %d bytes, DPI line %s; quit %s; exit %s"
                 % (up, aware, len(text.encode()), hit, rc, code), "PASS" if ok else "FAIL")


def check_first_start(p3, work):
    """E-17: a profile without `.firstrun`: Run value and Preferences in 15 s; quit."""
    seed_profile(p3, firstrun=False)
    proc = _popen([install_dir() / "Variety.exe", "--profile", p3], work)
    # `engine.start` runs the modal Welcome and Privacy Notice dialogs before `first_run`
    # (`variety/core/engine.py:159-161`, `:208-209`; `variety/qt/shell.py:276-292`): Continue,
    # then the internet box off (no network) and Accept.
    dialogs = []
    deadline = time.monotonic() + START_WAIT_S
    pending = {"Welcome to Variety!": [("invoke", "continue_button")],
               "Variety - Privacy Notice": [("uncheck", "internet_enabled"),
                                            ("invoke", "accept_button")]}
    while pending and time.monotonic() < deadline and proc.poll() is None:
        for hwnd, title in windows(proc.pid):
            if title in pending:
                for action, element in pending.pop(title):
                    dialogs.append({title: uia(action, hwnd, path=element)})
                break
        time.sleep(POLL_S)
    deadline = time.monotonic() + 15
    value = win = None
    while time.monotonic() < deadline:
        value = check_run_value(p3, install_dir(), cid="E-17")
        win = [w for w in windows(proc.pid) if w[1].startswith("Variety Preferences")]
        if value["verdict"] == "PASS" and win:
            break
        time.sleep(POLL_S)
    try:
        rc, _o, _e = client(p3, work, "--quit")
    except subprocess.TimeoutExpired:
        rc = "timeout"
    try:
        code = proc.wait(timeout=EXIT_WAIT_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        code = "killed"
    ok = (value["verdict"] == "PASS" and bool(win) and code == 0 and not pending
          and _conf(p3, "internet_enabled") != "True")
    return entry("E-17", "Variety.exe --profile %s (no .firstrun); first-run dialogs %s; "
                 "--quit" % (p3, json.dumps(dialogs)),
                 "Run value; Preferences window; exit", "value set and Preferences visible in "
                 "15 s after the dialogs; exit 0 in 20 s; internet_enabled not True",
                 "value %s; windows %r; dialogs left %s; internet_enabled %s; quit %s; exit %s"
                 % (value["found"], win, list(pending), _conf(p3, "internet_enabled"), rc, code),
                 "PASS" if ok else "FAIL")


def _copy_log(profile, dest):
    src = Path(profile) / "variety.log"
    if src.is_file():
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        return True
    return False


def e2t_finish(process, profile, work, run_id):
    """E2T-01 end: I-01 when started, the app log kept before cleanup, E-11, E-12..E-15, E-16.
    Returns (entries, kept path or None)."""
    entries = []
    if process is not None:
        entries.append(stop(process, profile, work))
    kept = Path(LOG_ROOT) / run_id / "e2t_variety.log"
    kept = kept if _copy_log(profile, kept) else None
    entries.append(uninstall(work))
    entries.extend(residue_checks())
    entries.append(cleanup(run_id))
    return entries, kept


def _fail(cid, reason):
    return entry(cid, "-", "-", "-", reason, "FAIL")


def body(args, p, entries, record):
    profile, work = p["profile"], p["work"]
    for sub in ("tmp", "ipc"):
        (work / sub).mkdir(parents=True, exist_ok=True)
    seed_profile(profile)
    entries.append(install(args.installer, work))
    if entries[-1]["verdict"] != "PASS":
        return
    entries.append(check_uninstall_key())
    entries.append(check_shortcut())
    if args.install_only:
        return
    cl = lambda a: client(profile, work, *a)  # noqa: E731
    if args.known_bad == "stopped":
        for cid in ("I-25", "I-09", "I-03"):
            c = _BY_ID[cid]
            a = [x.format(profile=profile) for x in c["args"]]
            try:
                rc, so, se = cl(a)
                found = "exit %s: %s" % (rc, (se or so).strip()[-200:])
                ok = rc == 0
            except subprocess.TimeoutExpired:
                found, ok = "timeout", False
            entries.append(entry(cid, " ".join(a), c["observable"], "known-bad: FAIL", found,
                                 "PASS" if ok else "FAIL"))
            record.setdefault("known_bad_ended", []).append(end_installed_processes())
        return
    # The Downloads window lists `real_download_folder` (`variety/qt/shell.py:395-397`); an
    # empty folder shows no window, so one fixture copy sits there. The
    # folder lies inside the profile, so the engine uses it as is (`engine.py:339-347`).
    (profile / "Downloaded").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / "wp_b.jpg", profile / "Downloaded" / "wp_d.jpg")
    try:
        proc = start(profile, work)
    except RuntimeError as e:
        entries.append(entry("E-05", "Variety.exe --profile %s" % profile, "--get exit 0",
                             "in 60 s", str(e), "FAIL"))
        return
    entries.append(entry("E-05", "Variety.exe --profile %s" % profile, "--get exit 0",
                         "in 60 s", "pid %s" % proc.pid, "PASS"))
    dpi = check_dpi(proc)
    try:
        rc, so, se = cl(["--set-option", "change_interval", "60"])
    except subprocess.TimeoutExpired:
        rc = "timeout"

    def read():
        try:
            r, o, _e = cl(["--get"])
        except subprocess.TimeoutExpired:
            return None
        return o.strip() if r == 0 else None
    e06 = observe_rotation(read)
    e06["command"] = "--set-option change_interval 60 (exit %s); %s" % (rc, e06["command"])
    entries.append(e06)
    side = []
    entries.extend(run_ipc(profile, work, cl, process=proc, side=side))
    if proc.poll() is None:
        proc.kill()
    entries.extend(side)
    entries.append(dpi)
    entries.append(check_cli_primary(p["p2"], work))
    entries.append(check_first_start(p["p3"], work))


def _read_meta(path):
    try:
        from variety.core import metadata
        info = metadata.read(str(path)) or {}
        return {k: info.get(k) for k in ("sourceType", "sourceName", "sourceURL", "imageURL")}
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}


def ac8_body(args, p, entries, record):
    """Wallhaven run: install, the `ac8_profile` profile, start; A-01 a download in 180 s, A-02 `--set` it and
    read it back, I-01, A-03 the log scan. A-04 (E-11..E-16) is added by `main`."""
    profile, work = p["profile"], p["work"]
    for sub in ("tmp", "ipc"):
        (work / sub).mkdir(parents=True, exist_ok=True)
    source = args.ac8_source or "wallhaven"
    folder = ac8_folder(args.run_id)
    record.update(ac8_source=source, ac8_folder=str(folder))
    if folder.exists():
        entries.append(_fail("A-01", "download folder exists before the run: %s" % folder))
        return
    ac8_profile(profile, args.run_id, source=source)
    record["internet_enabled"] = _conf(profile, "internet_enabled")
    entries.append(install(args.installer, work))
    if entries[-1]["verdict"] != "PASS":
        return
    try:
        proc = start(profile, work)
    except RuntimeError as e:
        entries.append(entry("E-05", "Variety.exe --profile %s" % profile, "--get exit 0",
                             "in 60 s", str(e), "FAIL"))
        return
    entries.append(entry("E-05", "Variety.exe --profile %s" % profile, "--get exit 0",
                         "in 60 s", "pid %s" % proc.pid, "PASS"))
    try:
        a01 = wait_download(folder)
        entries.append(a01)
        hit = a01["found"].split(": ", 1)[1] if a01["verdict"] == "PASS" else None
        if hit:
            record["ac8_image"] = hit
            record["ac8_image_meta"] = _read_meta(hit)
            t_set = time.time()
            try:
                rc, _o, err = client(profile, work, "--set", hit)
            except subprocess.TimeoutExpired:
                rc, err = "timeout", ""
            got = None
            deadline = time.monotonic() + WINDOW_WAIT_S
            while rc == 0 and time.monotonic() < deadline:
                try:
                    r, o, _e = client(profile, work, "--get")
                except subprocess.TimeoutExpired:
                    r, o = None, ""
                if r == 0 and _norm(o.strip()) == _norm(hit):
                    got = o.strip()
                    break
                time.sleep(POLL_S)
            spi = None
            if got:
                time.sleep(2.0)
                try:
                    spi = read_wallpaper()
                except OSError as e:
                    spi = "error %s" % e
            # Quotes are on in the seed: the engine sets a generated
            # `<p>\wallpaper\wallpaper-*` file written after the call (as in I-07).
            gen = (spi and _inside(spi, profile / "wallpaper")
                   and os.path.basename(spi).startswith("wallpaper-")
                   and os.path.isfile(spi) and os.path.getmtime(spi) >= t_set - 1)
            ok = bool(got) and spi is not None and (_norm(spi) == _norm(hit) or bool(gen))
            record["ac8_applied"] = spi
            entries.append(entry("A-02", "--set %s; --get; SPI read-back" % hit,
                                 "--get; SPI wallpaper", "%s; SPI = it or a new "
                                 "<p>\\wallpaper\\wallpaper-* file" % hit,
                                 "--set exit %s %s; --get %s; SPI %s"
                                 % (rc, (err or "").strip()[-200:], got, spi),
                                 "PASS" if ok else "FAIL"))
        else:
            entries.append(_fail("A-02", "no downloaded image (A-01)"))
    finally:
        entries.append(stop(proc, profile, work))
    try:
        text = (profile / "variety.log").read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        text = None
        entries.append(_fail("A-03", "variety.log unreadable: %s" % e))
    if text is not None:
        entries.append(scan_log(text))
    record["ac8_folder_files"] = sorted(
        "%s %d" % (x.relative_to(folder), x.stat().st_size)
        for x in folder.rglob("*") if x.is_file()) if folder.is_dir() else []


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--installer", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--temp-root")
    ap.add_argument("--log-root")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--install-only", action="store_true")
    mode.add_argument("--uninstall-only", action="store_true")
    ap.add_argument("--known-bad", choices=["stopped"])
    ap.add_argument("--ac8", action="store_true")
    ap.add_argument("--ac8-source", choices=["unsplash"])
    args = ap.parse_args(argv)
    if args.ac8_source and not args.ac8:
        ap.error("--ac8-source needs --ac8")
    if args.ac8 and (args.install_only or args.uninstall_only or args.known_bad):
        ap.error("--ac8 runs alone")
    global TEMP_ROOT, LOG_ROOT
    if args.temp_root:
        TEMP_ROOT = Path(args.temp_root)
    if args.log_root:
        LOG_ROOT = Path(args.log_root)
    p = paths(args.run_id)
    refusal = guard(install_dir(), p["profile"], p["work"], argv,
                    check_existing=not args.uninstall_only)
    if refusal:
        print("refused: %s" % refusal)
        return 2
    from tests.live._desktop_state import DesktopStateMismatch, StaleSnapshot

    tag = "known_bad" if args.known_bad else ("install_only" if args.install_only else
                                              "uninstall_only" if args.uninstall_only else
                                              "ac8" if args.ac8 else "e2e")
    record = {"installer": str(args.installer), "run_id": args.run_id, "mode": tag,
              "started": datetime.datetime.now().astimezone().isoformat()}
    entries = [entry("E-01", "pre-install guard", "uninstall key, install folder, Start menu "
                     "folder, Variety* Run values; argument paths", "absent; no real folder",
                     "none present", "PASS")]
    entered = False
    fs = ci0 = None
    try:
        with desktop_guard():
            entered = True
            fs = _frozen_smoke()
            record["sac_state"] = fs.read_sac_state()
            ci0 = fs.newest_ci_record()
            record["ci_record_before"] = ci0
            try:
                if args.ac8:
                    ac8_body(args, p, entries, record)
                elif not args.uninstall_only:
                    body(args, p, entries, record)
            finally:
                record["ended_processes"] = end_installed_processes()
                _copy_log(p["profile"], p["log"] / ("%s_variety.log" % tag))
                _copy_log(p["p2"], p["log"] / ("%s_p2_variety.log" % tag))
                _copy_log(p["p3"], p["log"] / ("%s_p3_variety.log" % tag))
                for name in ("install.log", "uninstall.log", "e10_stderr.txt"):
                    src = p["work"] / name
                    if src.is_file():
                        shutil.copyfile(src, p["log"] / ("%s_%s" % (tag, name)))
                if not args.install_only:
                    if install_dir().exists():
                        entries.append(uninstall(p["work"]))
                    if (p["work"] / "uninstall.log").is_file():
                        shutil.copyfile(p["work"] / "uninstall.log",
                                        p["log"] / ("%s_uninstall.log" % tag))
                    entries.extend(residue_checks())
                    entries.append(cleanup(args.run_id))
        record["desktop"] = "PASS"
    except (StaleSnapshot, DesktopStateMismatch) as e:
        if not entered:
            print("refused: desktop: %s" % e)
            return 2
        record["desktop"] = "FAIL: %s" % e
        entries.append(_fail("DESKTOP", str(e)))
    events = fs.ci_events_since(ci0) if fs is not None else []
    record["ci_events"] = events
    record["ci_install_hits"] = [e for e in events if _inside(e.get("path", "") or "C:\\x",
                                                              install_dir(), strict=False)]
    # Every fetch line of the three copied logs; any line is a FAIL (the run allows no network).
    net = {}
    for name in ("variety.log", "p2_variety.log", "p3_variety.log"):
        f = p["log"] / ("%s_%s" % (tag, name))
        if f.is_file():
            net[name] = network_lines(f.read_text(encoding="utf-8",
                                                  errors="replace").splitlines())
    record["network_lines"] = net
    hits = [ln for v in net.values() for ln in v]
    if args.ac8:
        # Wallhaven run: fetch lines are expected; every URL host must be a Wallhaven host or
        # the recorded server-options host. A-04 = E-11..E-16 of the uninstall above.
        entries.append(ac8_net(hits))
        tail = [x for x in entries if x["id"] in ("E-11", "E-12", "E-13", "E-14", "E-15",
                                                     "E-16")]
        ok = len(tail) == 6 and all(x["verdict"] == "PASS" for x in tail)
        entries.append(entry("A-04", "uninstall; E-11..E-16", "verdicts", "6 PASS",
                             ", ".join("%s %s" % (x["id"], x["verdict"]) for x in tail),
                             "PASS" if ok else "FAIL"))
    elif hits:
        entries.append(entry("NET", "variety.log scan (3 logs)", "fetch lines", "none",
                             "%d: %s" % (len(hits), hits[0][:200]), "FAIL"))
    print("network lines: %d (%s)" % (len(hits), ", ".join(
        "%s %d" % (k, len(v)) for k, v in net.items())))
    record["ended"] = datetime.datetime.now().astimezone().isoformat()
    code = exit_code(entries)
    record["exit"] = code
    write_record(p["log"] / ("%s_record.json" % tag), entries, **record)
    for x in entries:
        print("%s %s: %s" % (x["id"], x["verdict"], str(x["found"])[:300]))
    counts = {v: sum(1 for x in entries if x["verdict"] == v) for v in VERDICTS}
    print("counts: %s; exit %d" % (counts, code))
    return code


if __name__ == "__main__":
    sys.exit(main())
