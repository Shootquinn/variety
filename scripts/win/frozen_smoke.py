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

r"""Frozen smoke of the bundle (FSM-01): version, start, plugins, DPI, quit, Smart App Control, Defender.

Usage: frozen_smoke.py --dist DIR --work DIR --out JSON

Steps, in order:
1. SAC `VerifiedAndReputablePolicyState` (read-only registry read) and the newest
   CodeIntegrity Operational record id;
2. `version_cli`: `<dist>\variety-cli.exe --version` → exit 0, stdout `variety <version>`, the
   version from `variety_lib/varietyconfig.py` `get_version()`;
3. `version_gui`: `<dist>\Variety.exe --version` → exit 0 (a windowed process has no stdout);
4. `start_quit`: `start` of `<dist>\Variety.exe --profile <work>\smoke_profile`; the line
   `headless: profile` in `<work>\smoke_profile\variety.log` within `LOG_WAIT_S`, else the
   process is killed. The profile is seeded before the start as `tests/live/_profile.py:26`
   does: `live_variety.conf` (`change_on_start = False`) plus one folder source (an empty
   folder under `<work>\tmp`), `.firstrun` and `.version`, so the engine's `first_run`
   (`variety/core/engine.py:1703-1711`) and upgrade path write no Run value;
   `plugins_loaded`: `Jumble loading module` lines = the `.py` files under
   `<dist>\_internal\variety\plugins\builtin`, and 0 `Could not load plugin module` lines;
   `dpi_process`: `process_awareness(pid)` = `manifest_awareness(Variety.exe)`;
   `quit`: `variety-cli.exe --profile <p> --quit` exit 0 and `Variety.exe` exit 0 within
   `EXIT_WAIT_S`;
5. `sac`: CodeIntegrity 3033 or 3077 events since step 1 naming a path under DIR → FAIL;
6. `defender`: `scripts\win\defender_read.ps1` (`Get-MpThreatDetection`); a detection naming a
   path under DIR → FAIL; access denied → line `defender: unverified (access denied)`.

Every process gets `TEMP` and `TMP` = `<work>\tmp`, `QT_QPA_PLATFORM=offscreen` and
`VARIETY_IPC_KEY_DIR=<work>\ipc`, and no `LANGUAGE`, `LC_ALL`, `LC_MESSAGES` or `LANG` (a
Start-menu launch has none). A start that fails with Windows error 2 (file held just after
creation) is retried once after `ERR2_WAIT_S`, recorded under the step.

Desktop guard: the frozen start re-applies the current wallpaper
(`variety/core/engine.py:539-540`, `:1122-1176`), so every process start (both `--version`
runs, the start, the quit) runs inside `desktop_guard()`, the live-test wrapper
`tests/live/_desktop_state.py` `preserved_desktop_state()` (wallpaper, style, Run values,
Explorer history). Step `desktop`: a stale snapshot or a non-static background on enter
(`StaleSnapshot`, `DesktopStateMismatch`) → `REFUSED`, exit 2, nothing started, the record
written; a failed restore or verify on exit → `FAIL` with the message and `restore_cmd`
(`RESTORE_CMD`), exit 5.

Exit 4 on a Defender FAIL, else 5 on a desktop FAIL, else 3 on a SAC FAIL, else 1 on any FAIL,
else 0. The record `{"steps": {...}, "exit": n, ...}` is written to `--out` in every case,
with the `variety.log` lines holding `FileNotFoundError` or `No such file`; the log is
copied beside it as `<out>.variety.log`; then `<work>\smoke_profile`, `<work>\ipc` and
`<work>\tmp` are removed.
"""

import argparse
import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLONE = HERE.parents[1]
if str(CLONE) not in sys.path:
    sys.path.insert(0, str(CLONE))

from tests.live._desktop_state import (  # noqa: E402  (as scripts/win/restore_desktop_state.py)
    RESTORE_CMD, DesktopStateMismatch, StaleSnapshot, preserved_desktop_state)
from variety_lib.varietyconfig import get_version  # noqa: E402  (version the CLI must print)

LIVE_CONF = CLONE / "tests" / "live" / "fixtures" / "live_variety.conf"
EXE_MANIFEST = CLONE / "scripts" / "checks" / "exe_manifest.py"
DEFENDER_PS1 = HERE / "defender_read.ps1"
LOCALE_VARS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
CI_LOG = "Microsoft-Windows-CodeIntegrity/Operational"
LOG_WAIT_S = 60.0
EXIT_WAIT_S = 20.0
POLL_S = 0.25
RUN_TIMEOUT_S = 60.0
ERR2_WAIT_S = 30.0
STEPS = ("version_cli", "version_gui", "start_quit", "plugins_loaded", "dpi_process", "quit",
         "desktop", "sac", "defender")
PROCESS_STEPS = STEPS[:6]
_DEVICE = re.compile(r"^(\\device\\harddiskvolume\d+|[a-z]:)", re.I)


# ---------------------------------------------------------------- seams (real host)


def desktop_guard():
    return preserved_desktop_state()


def read_sac_state():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SYSTEM\CurrentControlSet\Control\CI\Policy") as key:
            return int(winreg.QueryValueEx(key, "VerifiedAndReputablePolicyState")[0])
    except OSError:
        return None


def _wevtutil(query, count=None, newest=False):
    argv = ["wevtutil.exe", "qe", CI_LOG, "/f:xml", "/e:Events"]
    if query:
        argv.append("/q:" + query)
    if count:
        argv.append("/c:%d" % count)
    if newest:
        argv.append("/rd:true")
    out = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=60, check=True).stdout
    return ET.fromstring(out or "<Events/>")


def _events(root):
    out = []
    for ev in root:
        rec = {"id": None, "record_id": None, "path": "", "time": None}
        for el in ev.iter():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "EventID":
                rec["id"] = int(el.text)
            elif tag == "EventRecordID":
                rec["record_id"] = int(el.text)
            elif tag == "TimeCreated":
                rec["time"] = el.get("SystemTime")
            elif tag == "Data" and el.get("Name") in ("File Name", "FileNameBuffer"):
                rec["path"] = el.text or ""
        out.append(rec)
    return out


def newest_ci_record():
    events = _events(_wevtutil(None, count=1, newest=True))
    return events[0]["record_id"] if events else 0


def ci_events_since(record_id):
    query = "*[System[EventRecordID>%d and (EventID=3033 or EventID=3077)]]" % int(record_id)
    return _events(_wevtutil(query))


def run(argv, env, timeout):
    try:
        p = subprocess.run(argv, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as e:
        return None, e.stdout or "", "timeout after %s s" % timeout
    return p.returncode, p.stdout, p.stderr


def start(argv, env):
    return subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def process_awareness(pid):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    user32.GetDpiAwarenessContextForProcess.argtypes = [wintypes.HANDLE]
    user32.GetDpiAwarenessContextForProcess.restype = ctypes.c_void_p
    user32.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.GetAwarenessFromDpiAwarenessContext.restype = ctypes.c_int
    user32.AreDpiAwarenessContextsEqual.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.AreDpiAwarenessContextsEqual.restype = wintypes.BOOL
    h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        raise OSError(ctypes.get_last_error(), "OpenProcess failed", str(pid))
    try:
        ctx = user32.GetDpiAwarenessContextForProcess(h)
    finally:
        k32.CloseHandle(h)
    if user32.AreDpiAwarenessContextsEqual(ctx, ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
        return "PerMonitorV2"
    return {0: "Unaware", 1: "System", 2: "PerMonitor"}.get(
        user32.GetAwarenessFromDpiAwarenessContext(ctx), "Invalid")


def manifest_awareness(exe):
    import importlib.util

    spec = importlib.util.spec_from_file_location("frozen_smoke_exe_manifest", EXE_MANIFEST)
    em = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(em)
    effective = em.verdict(em.read_manifest(str(exe)))["effective"]
    return "Unaware" if effective == "none" else effective


def defender_read():
    p = subprocess.run(["pwsh.exe", "-NoProfile", "-File", str(DEFENDER_PS1)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120)
    try:
        data = json.loads(p.stdout)
    except ValueError:
        return {"status": "error", "detections": [], "raw": (p.stdout + p.stderr)[-400:]}
    data["detections"] = list(data.get("detections") or [])
    return data


# ---------------------------------------------------------------- the smoke


def _norm(path):
    p = str(path).replace("/", "\\").lower()
    return _DEVICE.sub("", p).rstrip("\\")


def _under(path, root):
    p, r = _norm(path), _norm(root)
    return p == r or p.startswith(r + "\\")


def _resource_path(resource):
    text = str(resource)
    if ":_" in text:
        return text.split(":_", 1)[1]
    if text.lower().startswith("file:"):
        return text[5:]
    return text


def seed_profile(profile, images):
    profile.mkdir(parents=True, exist_ok=True)
    images.mkdir(parents=True, exist_ok=True)
    conf = LIVE_CONF.read_text(encoding="utf-8")
    conf += ("\n[sources]\nsrc1 = True|folder|%s\nsrc2 = False|favorites|The Favorites folder\n"
             "src3 = False|fetched|The Fetched folder\n" % images)
    (profile / "variety.conf").write_text(conf, encoding="utf-8")
    (profile / ".firstrun").write_text("", encoding="utf-8")
    (profile / ".version").write_text(get_version(), encoding="utf-8")


def _log_text(profile):
    try:
        return (profile / "variety.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _with_retry(step, fn):
    """`fn()`; on Windows error 2 one retry after ERR2_WAIT_S, recorded in `step`."""
    try:
        return fn()
    except OSError as e:
        if getattr(e, "winerror", None) != 2 and e.errno != 2:
            raise
        step["error2_retry"] = str(e)
        time.sleep(ERR2_WAIT_S)
        return fn()


def smoke(dist, work, steps):
    cli, gui = dist / "variety-cli.exe", dist / "Variety.exe"
    profile, tmp, ipc = work / "smoke_profile", work / "tmp", work / "ipc"
    tmp.mkdir(parents=True, exist_ok=True)
    ipc.mkdir(parents=True, exist_ok=True)
    seed_profile(profile, tmp / "images")
    env = {k: v for k, v in os.environ.items() if k.upper() not in LOCALE_VARS}
    env.update({"TEMP": str(tmp), "TMP": str(tmp), "QT_QPA_PLATFORM": "offscreen",
                "VARIETY_IPC_KEY_DIR": str(ipc)})

    s = steps["version_cli"] = {}
    rc, out, err = _with_retry(s, lambda: run([str(cli), "--version"], env, RUN_TIMEOUT_S))
    s.update(rc=rc, stdout=out.strip(), stderr=err.strip()[-400:])
    s["expected"] = "variety " + get_version()
    s["result"] = "PASS" if rc == 0 and out.strip() == s["expected"] else "FAIL"

    s = steps["version_gui"] = {}
    rc, out, err = _with_retry(s, lambda: run([str(gui), "--version"], env, RUN_TIMEOUT_S))
    s.update(rc=rc, stderr=err.strip()[-400:])
    s["result"] = "PASS" if rc == 0 else "FAIL"

    s = steps["start_quit"] = {}
    proc = _with_retry(s, lambda: start([str(gui), "--profile", str(profile)], env))
    s["pid"] = proc.pid
    deadline = time.monotonic() + LOG_WAIT_S
    seen = False
    while time.monotonic() < deadline:
        if "headless: profile" in _log_text(profile):
            seen = True
            break
        if proc.poll() is not None:
            break
        time.sleep(POLL_S)
    s["headless_line"] = seen
    if not seen:
        s["rc_early"] = proc.poll()
        proc.kill()
        s.update(killed=True, result="FAIL")
        for name in ("plugins_loaded", "dpi_process", "quit"):
            steps[name] = {"result": "FAIL", "reason": "start_quit failed"}
        return
    s["result"] = "PASS"

    s = steps["plugins_loaded"] = {}
    builtin = dist / "_internal" / "variety" / "plugins" / "builtin"
    want = sum(1 for p in builtin.rglob("*.py") if "__pycache__" not in p.parts)
    deadline = time.monotonic() + LOG_WAIT_S
    loaded = errors = 0
    while time.monotonic() < deadline:
        text = _log_text(profile)
        loaded = text.count("Jumble loading module")
        if loaded >= want:
            time.sleep(10 * POLL_S)  # the load error of the last module follows its line
            break
        time.sleep(POLL_S)
    text = _log_text(profile)
    loaded = text.count("Jumble loading module")
    errors = text.count("Could not load plugin module")
    s.update(want=want, loaded=loaded, load_errors=errors)
    s["result"] = "PASS" if loaded == want and errors == 0 else "FAIL"

    s = steps["dpi_process"] = {}
    try:
        s["process"] = process_awareness(proc.pid)
        s["manifest"] = manifest_awareness(gui)
        s["result"] = "PASS" if s["process"] == s["manifest"] else "FAIL"
    except OSError as e:
        s.update(error=str(e), result="FAIL")

    s = steps["quit"] = {}
    rc, out, err = run([str(cli), "--profile", str(profile), "--quit"], env, RUN_TIMEOUT_S)
    s.update(cli_rc=rc, cli_stdout=out.strip()[-400:], cli_stderr=err.strip()[-400:])
    try:
        s["gui_rc"] = proc.wait(timeout=EXIT_WAIT_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        s.update(gui_rc=None, killed=True)
    s["result"] = "PASS" if rc == 0 and s["gui_rc"] == 0 else "FAIL"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dist", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    dist, work, out = Path(args.dist).resolve(), Path(args.work).resolve(), Path(args.out)
    steps = {}
    record = {"steps": steps, "exit": None, "dist": str(dist),
              "started": datetime.datetime.now().astimezone().isoformat()}
    record["sac_state"] = read_sac_state()
    ci0 = newest_ci_record()
    record["ci_record_before"] = ci0
    entered = False
    try:
        with desktop_guard():
            entered = True
            try:
                smoke(dist, work, steps)
            except OSError as e:  # a blocked or failed start: the SAC step below tells which
                record["error"] = "%s: %s" % (type(e).__name__, e)
        steps["desktop"] = {"result": "PASS"}
    except (StaleSnapshot, DesktopStateMismatch) as e:
        if not entered:
            steps["desktop"] = {"result": "REFUSED", "message": str(e)}
            for name in STEPS:
                steps.setdefault(name, {"result": "NOT RUN", "reason": "desktop refused"})
            return _finish(record, work, out, 2)
        steps["desktop"] = {"result": "FAIL", "message": str(e), "restore_cmd": RESTORE_CMD}
        print("desktop: restore failed; run %s" % RESTORE_CMD)
    for name in PROCESS_STEPS:  # a step left without a result by a raised start reads FAIL
        s = steps.setdefault(name, {"reason": "not reached"})
        if "result" not in s:
            s.setdefault("reason", record.get("error", "no result"))
            s["result"] = "FAIL"

    events = ci_events_since(ci0)
    hits = [e for e in events if e.get("id") in (3033, 3077) and _under(e.get("path", ""), dist)]
    steps["sac"] = {"events": events, "bundle_hits": hits,
                    "result": "FAIL" if hits else "PASS"}

    d = defender_read()
    s = steps["defender"] = {"status": d.get("status"), "detections": d.get("detections")}
    if d.get("status") == "denied":
        print("defender: unverified (access denied)")
        s["result"] = "unverified"
    elif d.get("status") != "ok":
        print("defender: unverified (%s)" % d.get("status"))
        s.update(result="unverified", raw=d.get("raw") or d.get("error"))
    else:
        named = [r for det in d["detections"] for r in (det.get("resources") or [])
                 if _under(_resource_path(r), dist)]
        s["bundle_hits"] = named
        s["result"] = "FAIL" if named else "PASS"

    if steps["defender"]["result"] == "FAIL":
        code = 4
    elif steps["desktop"]["result"] == "FAIL":
        code = 5
    elif steps["sac"]["result"] == "FAIL":
        code = 3
    elif any(v.get("result") == "FAIL" for v in steps.values()):
        code = 1
    else:
        code = 0
    return _finish(record, work, out, code)


def _finish(record, work, out, code):
    """Write the record and the log copy, remove the work folders, print the steps; -> code."""
    steps = record["steps"]
    record["exit"] = code
    text = _log_text(work / "smoke_profile")
    record["log_missing_file_lines"] = [ln for ln in text.splitlines()
                                        if "FileNotFoundError" in ln or "No such file" in ln]
    record["log_lines"] = len(text.splitlines())
    record["ended"] = datetime.datetime.now().astimezone().isoformat()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    if text:
        Path(str(out) + ".variety.log").write_text(text, encoding="utf-8")
    for name in ("smoke_profile", "ipc", "tmp"):
        shutil.rmtree(work / name, ignore_errors=True)
    for name in STEPS:
        print("%s: %s" % (name, steps[name]["result"]))
    print("exit: %d" % code)
    return code


if __name__ == "__main__":
    sys.exit(main())
