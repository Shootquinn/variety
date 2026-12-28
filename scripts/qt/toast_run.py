r"""Toast run: the one script that shows a notification on the desktop (TP-7.1f1; [Q-23];
phase 3 plan rules 18, 19; TP-7.1b mechanisms (i), (iii)). A named run after its notice.

Usage: toast_run.py --out RECORD.json [--crop-dir DIR] [--dry-run] [--state-override N]
       toast_run.py --out WINDOWS.json --windows-only

It builds a `QApplication`, and for each case a `Shell` from `tests/qt/_builder.py` (fake
engine, fake platform, temp profile) with the real `QSystemTrayIcon`. Every title is
`Variety test <token> <label>`; the token is 8 random hex digits.
- A: `refresh_tray(TrayState(icon=None))`, then one `notify` (icon option "None").
- B: one `notify`, then `refresh_tray(TrayState(icon="Light"))`.
- C: two `notify` calls, then the refresh.
- D: the calls of case A, after case C (review S12 FIX-28: the icon option "None" when
  the notification is not the first of the process).

Before case A it reads the notification state and stops with exit 4 and no notification when
`stop_reason` gives a text: `SHQueryUserNotificationState` is not 5
(`QUNS_ACCEPTS_NOTIFICATIONS`), or the value `ToastEnabled` of the HKCU key `TOAST_KEY` is
present and 0 (absent is read as on). It changes no notification setting. The record is
written before the first case and again at the end. The state is read again before each
case into the case's `notification_state` (FIX-27).

The notification host (review S12 FIX-23; MEASURED toast run 2, cases B and C). A toast is
a top-level window of class `TOAST_CLASS` owned by the process `TOAST_PROCESS`.
`is_toast_host(window)` is the one predicate: `crop_choice`, `_crop`, the `shown_unread`
branch of `diagnose` and `observer_handles` read windows that pass it and no other.

The window walk (review S10s FIX-4). `_all_windows()` follows `FindWindowExW(None, previous,
None, None)` over every top-level window and keeps, per window: handle, class, owner process
id and name, `IsWindowVisible`, `DwmGetWindowAttribute(DWMWA_CLOAKED)` and the rectangle. No
window text is read. `EnumWindows` lists only top-level windows of desktop apps on Windows 8
and later, so a toast drawn by the shell is outside it. Per case the record keeps
`windows_before` (class → count), `beyond_enum` (windows of the walk that `EnumWindows`
lacks) and `window_changes`: each `WALK_S` during the case, one entry for a window that is
new or whose visible flag, cloak value or rectangle changed, with `t`, the seconds since the
first `showMessage`, and `own` (the window belongs to this process or to its observer).

Observers per notification, in this order (the record keeps each result):
- O1 `toast_observe.ps1` under `pwsh -NoProfile -File`, started before the case: UI Automation
  text of each new top-level window whose subtree holds the token. It also reads the windows
  whose handles this script writes to the handle file each `WALK_S`
  (`observer_handles`: the changed windows of the notification host that the current walk
  still lists), and it ends when `_Observer.end()` creates the stop file, so its `done`
  line (polls, errors) reaches the record.
- O2 `query_notifications`: a read-only query (`mode=ro`) of the user's notification database
  for payloads that hold the title's token, 1 s after the last `showMessage` and after the
  icon's hold time. `notification_counts` is read before the case and at its end
  (`o2_counts`): the row counts of the two tables, the highest `Order` and the handler rows
  whose `PrimaryId` holds `python`.
- O3, only while O1 has read no text: the rectangle of the first window in walk order that
  has a `window_changes` entry, passes `is_toast_host` and is visible, not cloaked and not
  owned by this process or its observer is copied with `QScreen.grabWindow(0, x, y, w, h)`
  into `<crop dir>/<case>_crop.png`. No image of the whole desktop is taken. The grab copies
  a screen rectangle: a window that lies over the toast is in the picture.
`verdict(record)`: SEEN (O1 read the token), IMAGE (O1 read no text, O3 saved a crop),
DELIVERED (O2 alone), NONE. `run_verdict`: PASS when every notification is SEEN (FIX-25: an
IMAGE is a picture no script has read). `diagnose(case)` names what a case's record shows:
`read`, `shown_unread`, `not_shown` or `blind`. The last stdout line holds the run verdict,
the five verdicts and the four diagnoses.

`--dry-run` replaces `showMessage` with a spy that makes no call, starts no observer, walks
no window, takes no crop and sets `variety.qt.shell.tray_available` to return True (False
offscreen, probe 7i); the spy records `isVisible()` and `icon().isNull()` at each call.
`--state-override N` stands for both state reads and is accepted with `--dry-run` only, so a
dry run makes no host read. Without `--dry-run` the script exits 2 when `QT_QPA_PLATFORM` is
`offscreen`. `--windows-only` (probe 7p) runs the window walk once, writes the class counts
and `beyond_enum` to `--out` and exits 0: no Qt, no notification, no observer.

Installed mode (TP-9.3b TR-2; D9-9; ruled S1, S14): `--installed <E2E-1> --profile <p>`, each
refused without the other. The installed app raises each notification itself: a local image
path sent to the running instance makes `process_urls` call `show_notification(_("Added to
queue"), ...)` (`variety/core/commands.py:469-482`). The copies `<p>\tr2\Variety test <token>
<label>.jpg` carry the token in the message. Per `installed_servers()` the script writes `icon`
into `<p>\variety.conf` (`set_conf_icon`), starts `Variety.exe --profile <p>` (process 1: case
A with `icon = None`; process 2: B, C, D with `icon = Light`), waits for `--get` exit 0, sends
each case's `variety-cli.exe` calls (`installed_calls`; D sends `--set-option icon None`
first), observes as above (O1, O2, O3), and quits the process. Every child gets
`installed_env(profile)`: `TEMP`/`TMP` = `<p>\..\e2e_work\tmp`, `VARIETY_IPC_KEY_DIR` =
`<p>\..\e2e_work\ipc` (the `e2e_installed.paths` layout), and from the base only the names of
`BASE_ENV_VARS`, the e2e allow-list (review S20 FIX-S20-2). The record adds `installed`,
`servers` and per case `argv`, `server` and each call's exit; per notification O2's handler
`PrimaryId` (U9-20).
`--dry-run --installed` writes the record with each case's `argv` and exits 0: no process, no
observer, no window walk, no Qt import. The install and uninstall are `e2e_installed.py
--install-only` / `--uninstall-only` (S19).

Exit: 0 the run verdict is PASS (dry run: the calls were 1, 1, 2 and 1); 1 otherwise; 2 usage;
4 stopped by the notification state. This module imports no Qt and makes no Win32 call at
import time (TN-01).
"""

import argparse
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
if str(CLONE) not in sys.path:
    sys.path.insert(0, str(CLONE))

SCRIPT = Path(__file__).resolve()
if str(SCRIPT.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPT.parent))

import host_state  # noqa: E402

OBSERVER = SCRIPT.with_name("toast_observe.ps1")
QUNS_ACCEPTS_NOTIFICATIONS = 5
TOAST_KEY = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"
TOAST_VALUE = "ToastEnabled"
DATABASE = ("Microsoft", "Windows", "Notifications", "wpndatabase.db")  # under %LOCALAPPDATA%
TOAST_PROCESS = "ShellExperienceHost.exe"  # MEASURED toast run 2 (cases B, C)
TOAST_CLASS = "Windows.UI.Core.CoreWindow"
# case → the labels of its titles
CASES = {"A": ("A",), "B": ("B",), "C": ("C1", "C2"), "D": ("D",)}
WANT_CALLS = {"A": 1, "B": 1, "C": 2, "D": 1}
ICON_NONE = ("A", "D")  # the cases sent with the icon option "None"
TITLE = "Variety test %s %s"
OBSERVER_READY_S = 30  # pwsh start and the UI Automation assembly load
OBSERVER_MARGIN_S = 30  # the observer's own limit past the case, counted from its ready line
OBSERVER_END_S = 15  # from the stop file to the observer's exit; killed only after this
SHOW_S = 8  # one notification: the balloon time and the icon's hold, with a margin
WALK_S = 0.2  # the period of the window walk and of the handle file
O2_AFTER_S = 1.0
O3_AFTER_S = 3.0
DWMWA_CLOAKED = 14
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WALK_LIMIT = 20000  # windows in one walk
CHANGES_LIMIT = 500  # `window_changes` entries kept per case
HANDLES_LIMIT = 40  # handles in the observer's handle file
DIAGNOSES = ("read", "shown_unread", "not_shown", "blind")
FIXTURE = CLONE / "tests" / "fixtures" / "wp_a.jpg"
INSTALLED_LABELS = ("A", "B", "C1", "C2", "D")
# The allow-list of `scripts/win/e2e_installed.py` `BASE_ENV_VARS` (P-S18-4, review S20
# FIX-S20-2; TRI-01 [case_commands] holds the two equal): an installed exe gets only these
# names from the base, plus `TEMP`, `TMP`, `VARIETY_IPC_KEY_DIR`.
BASE_ENV_VARS = (
    "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATH", "PATHEXT", "OS",
    "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "COMPUTERNAME", "USERNAME", "USERDOMAIN",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
    "ALLUSERSPROFILE", "PUBLIC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "PSMODULEPATH")
CLIENT_TIMEOUT_S = 30
SERVER_WAIT_S = 60
SERVER_EXIT_S = 20
SERVER_POLL_S = 0.25
# The start line `_wait_primary` of `scripts/win/e2e_installed.py` waits for (FIX-S20-3).
PROFILE_LINE = "headless: profile"


def desktop_guard():
    """The live-test desktop wrapper (`tests/live/_desktop_state.py`), as
    `scripts/win/frozen_smoke.py` uses it (FIX-S20-4)."""
    from tests.live._desktop_state import preserved_desktop_state
    return preserved_desktop_state()


def _log_has(path, text):
    try:
        return text in Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _remove_log(path):
    """Remove a server log before the next start; a held file is tried again 10 times 0.1 s
    apart (OneDrive, indexer), then the error is raised."""
    for _ in range(10):
        try:
            Path(path).unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.1)
    Path(path).unlink(missing_ok=True)


# ---- installed mode (TP-9.3b TR-2) ------------------------------------------------------------

def installed_copies(profile, token, source):
    """{label: <profile>\\tr2\\Variety test <token> <label>.jpg}, byte copies of `source`."""
    folder = Path(profile) / "tr2"
    folder.mkdir(parents=True, exist_ok=True)
    copies = {}
    for label in INSTALLED_LABELS:
        copies[label] = folder / ("%s.jpg" % (TITLE % (token, label)))
        shutil.copyfile(source, copies[label])
    return copies


def installed_calls(install, profile, copies):
    head = [str(Path(install) / "variety-cli.exe"), "--profile", str(profile)]
    return {"A": [head + [str(copies["A"])]],
            "B": [head + [str(copies["B"])]],
            "C": [head + [str(copies["C1"]), str(copies["C2"])]],
            "D": [head + ["--set-option", "icon", "None"], head + [str(copies["D"])]]}


def installed_server_argv(install, profile):
    return [str(Path(install) / "Variety.exe"), "--profile", str(profile)]


def installed_servers():
    """Per server process: the `icon` value of its conf at start and its cases (S14 S-5)."""
    return [("None", ["A"]), ("Light", ["B", "C", "D"])]


def installed_env(profile, base=None):
    """`base` with the E2E-1 work folder `<profile>\\..\\e2e_work` (ruled S14, S-4)."""
    base = os.environ if base is None else base
    env = {name: value for name, value in base.items() if name.upper() in BASE_ENV_VARS}
    work = Path(profile).parent / "e2e_work"
    env["TEMP"] = env["TMP"] = str(work / "tmp")
    env["VARIETY_IPC_KEY_DIR"] = str(work / "ipc")
    return env


def set_conf_icon(profile, value):
    """`icon = <value>` once, top level (before the first section); other lines unchanged."""
    conf = Path(profile) / "variety.conf"
    lines = conf.read_text(encoding="utf-8").splitlines() if conf.is_file() else []
    out, placed, in_section = [], False, False
    for line in lines:
        if not in_section and re.match(r"\s*\[", line):
            in_section = True
            out.append("icon = %s" % value)
            placed = True
        if not in_section and re.match(r"\s*icon\s*=", line):
            continue
        out.append(line)
    if not placed:
        out.append("icon = %s" % value)
    conf.write_text("\n".join(out) + "\n", encoding="utf-8")


def _client(argv, env):
    try:
        r = subprocess.run([str(a) for a in argv], env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=CLIENT_TIMEOUT_S,
                           stdin=subprocess.DEVNULL)
        return r.returncode, (r.stderr or r.stdout or "").strip()[-200:]
    except subprocess.TimeoutExpired:
        return "timeout", ""


def _handler_ids(database, token):
    try:
        return [row["PrimaryId"] for row in query_notifications(database, token)]
    except sqlite3.Error as e:
        return ["error: %s" % e]


def _run_installed(app, args, record):
    """The installed-mode cases (see the module docstring)."""
    install, profile = Path(args.installed), Path(args.profile)
    copies = installed_copies(profile, record["token"], FIXTURE)
    calls = installed_calls(install, profile, copies)
    env = installed_env(profile)
    head = [str(install / "variety-cli.exe"), "--profile", str(profile)]
    out = Path(args.out)
    log = profile / "variety.log"
    record["servers_run"] = []
    for n, (icon, names) in enumerate(installed_servers(), 1):
        set_conf_icon(profile, icon)
        # FIX-S20-3 (D-S19-1): a client sent before the server holds the instance lock
        # becomes the primary; the first `--get` waits for this server's start line.
        _remove_log(log)
        server = subprocess.Popen(installed_server_argv(install, profile), env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        run = {"icon": icon, "cases": names, "pid": server.pid, "started": False, "up": False,
               "log": None}
        record["servers_run"].append(run)
        deadline = time.monotonic() + SERVER_WAIT_S
        while time.monotonic() < deadline and server.poll() is None:
            if _log_has(log, PROFILE_LINE):
                run["started"] = True
                break
            _pump(app, SERVER_POLL_S)
        while run["started"] and time.monotonic() < deadline and server.poll() is None:
            if _client(head + ["--get"], env)[0] == 0:
                run["up"] = True
                break
            _pump(app, 1.0)
        try:
            if run["up"]:
                for name in names:
                    _installed_case(app, name, record, args, calls[name], env)
                    _write(args.out, record)
        finally:
            if run["started"]:
                run["quit"] = _client(head + ["--quit"], env)[0]
            else:  # no start line: a `--quit` client could take the lock itself
                run["quit"] = None
                if server.poll() is None:
                    server.kill()
            try:
                run["exit"] = server.wait(timeout=SERVER_EXIT_S)
            except subprocess.TimeoutExpired:
                server.kill()
                run["exit"] = "killed"
            if log.is_file():
                kept = out.with_name("%s_server%d_variety.log" % (out.stem, n))
                kept.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(log, kept)
                run["log"] = str(kept)


def run_installed_guarded(app, args, record):
    """`_run_installed` inside `desktop_guard()` (FIX-S20-4). Returns 2 when the guard refuses
    on enter (no server started, record written, `desktop` REFUSED), 5 when its restore or
    verify fails on exit (`desktop` FAIL with `RESTORE_CMD`), else None (`desktop` PASS)."""
    from tests.live._desktop_state import RESTORE_CMD, DesktopStateMismatch, StaleSnapshot

    entered = False
    try:
        with desktop_guard():
            entered = True
            _run_installed(app, args, record)
        record["desktop"] = {"result": "PASS"}
    except (StaleSnapshot, DesktopStateMismatch) as e:
        if not entered:
            record["desktop"] = {"result": "REFUSED", "message": str(e)}
            _write(args.out, record)
            return 2
        record["desktop"] = {"result": "FAIL", "message": str(e), "restore_cmd": RESTORE_CMD}
        print("desktop: restore failed; run %s" % RESTORE_CMD, file=sys.stderr)
        return 5
    return None


def _installed_case(app, name, record, args, argvs, env):
    token, labels = record["token"], CASES[name]
    titles = [TITLE % (token, label) for label in labels]
    case = {"argv": argvs, "server": "None" if name == "A" else "Light", "calls": [],
            "client_exits": [], "notifications": [], "observer": None,
            "notification_state": read_notification_state()}
    record["cases"][name] = case
    observer = _Observer(token, SHOW_S * len(labels) + OBSERVER_MARGIN_S,
                         Path(args.out).with_name("%s_%s_o1.jsonl" % (Path(args.out).stem, name)))
    record["observers_started"] += 1
    case["observer"] = {"ready": observer.ready(lambda s: _pump(app, s))}
    before, listed = _all_windows(), _enum_handles()
    case["windows_before"] = class_counts(before)
    case["beyond_enum"] = len([w for w in before if w["handle"] not in listed])
    case["window_changes"], case["window_changes_dropped"] = [], 0
    case["walk_errors"] = {"count": 0, "first": []}
    case["crop_errors"] = {"count": 0, "first": []}
    case["o2_counts"] = {"before": _counts(database_path()), "after": None}
    for argv in argvs:
        rc, err = _client(argv, env)
        case["client_exits"].append({"argv": argv[3:], "exit": rc, "error": err})
        if "--set-option" not in argv:
            at = time.monotonic()
            case["calls"].extend({"title": t, "at": at} for t in titles)
    try:
        _observe(app, name, token, labels, titles, args, case, observer, before)
    finally:
        case["o2_counts"]["after"] = _counts(database_path())
        case["observer"]["exit"] = observer.end()
        case["observer"]["killed"] = observer.killed
        case["observer"]["events"] = observer.events()
        case["diagnose"] = diagnose(case)
    for item in case["notifications"]:  # the after-case read, a third source (FIX-S20-5)
        for value in _handler_ids(database_path(), item["token"]):
            if value not in item.setdefault("primary_ids", []):
                item["primary_ids"].append(value)
    for call in case["calls"]:
        del call["at"]


# ---- tools (TN-01) ----------------------------------------------------------------------------

def verdict(record):
    """One notification's verdict from its observer record."""
    token, texts = record["token"], record["o1_texts"]
    if any(token in text for text in texts):
        return "SEEN"
    if not texts and record["o3_crop"]:
        return "IMAGE"
    if record["o2_rows"]:
        return "DELIVERED"
    return "NONE"


def run_verdict(verdicts):
    """PASS when every notification is SEEN (review S12 FIX-25)."""
    ok = bool(verdicts) and all(v == "SEEN" for v in verdicts)
    return "PASS" if ok else "FAIL"


def is_toast_host(window):
    """True for a window record of the notification host: process `TOAST_PROCESS` (compared
    without case) and class `TOAST_CLASS` (review S12 FIX-23)."""
    return ((window.get("process") or "").lower() == TOAST_PROCESS.lower()
            and window.get("class") == TOAST_CLASS)


def diagnose(case):
    """What one case's record shows (review S10s FIX-7, S12 FIX-24, FIX-27). `read`: a
    notification of the case is SEEN. `blind`: none is SEEN and the case's
    `notification_state` is present and not 5. `shown_unread`: a `window_changes` entry
    that passes `is_toast_host`, is visible, has `cloaked` 0 and is not `own` lies within
    `SHOW_S` × titles of the first `showMessage`; an entry of another process counts for
    nothing. `not_shown`: no such entry, the walk listed windows beyond `EnumWindows` at the
    start and never raised, and O1 ended by itself (exit 0) with a `done` line whose `polls`
    is above 0. `blind`: any other record."""
    notifications = case.get("notifications") or []
    if any(n.get("verdict") == "SEEN" for n in notifications):
        return "read"
    if case.get("notification_state") not in (None, QUNS_ACCEPTS_NOTIFICATIONS):
        return "blind"
    limit = SHOW_S * len(notifications)
    if any(is_toast_host(entry) and entry.get("visible") and not entry.get("cloaked")
           and not entry.get("own") and 0 <= entry.get("t", -1) <= limit
           for entry in case.get("window_changes") or []):
        return "shown_unread"
    observer = case.get("observer") or {}
    polled = any(event.get("kind") == "done" and (event.get("polls") or 0) > 0
                 for event in observer.get("events") or [])
    walked = not (case.get("walk_errors") or {}).get("count")
    if (case.get("beyond_enum") or 0) > 0 and polled and observer.get("exit") == 0 and walked:
        return "not_shown"
    return "blind"


def class_counts(windows):
    """{class name: count} of a window list."""
    counts = {}
    for window in windows:
        counts[window["class"]] = counts.get(window["class"], 0) + 1
    return dict(sorted(counts.items()))


def window_changes(known, now):
    """`(window, why)` in walk order for each window of `now` that `known` ({handle: window})
    lacks (`new`) or holds with another visible flag, cloak value or rectangle (`changed`)."""
    found = []
    for window in now:
        old = known.get(window["handle"])
        if old is None:
            found.append((window, "new"))
        elif any(old[key] != window[key] for key in ("visible", "cloaked", "rect")):
            found.append((window, "changed"))
    return found


def crop_choice(now, changed, own):
    """O3's window: the first of `now` (walk order) whose handle is in `changed` and that
    passes `is_toast_host` and is visible, not cloaked, owned by a process outside `own` and
    not empty; else None (review S12 FIX-23)."""
    for window in now:
        if (window["handle"] in changed and is_toast_host(window) and window["visible"]
                and not window["cloaked"] and window["pid"] not in own
                and window["rect"][2] > 0 and window["rect"][3] > 0):
            return window
    return None


def observer_handles(changed, now):
    """The handle file's list (review S12 FIX-26): the handles of `changed` (oldest first)
    whose window the walk `now` lists and `is_toast_host` passes, the newest
    `HANDLES_LIMIT`. A handle of a window that has gone is left out."""
    present = {window["handle"]: window for window in now}
    kept = [handle for handle in changed
            if handle in present and is_toast_host(present[handle])]
    return kept[-HANDLES_LIMIT:]


def stop_reason(state, toast_enabled):
    """The stop rule: None when notifications can show, else the text for the record."""
    if state != QUNS_ACCEPTS_NOTIFICATIONS:
        return "SHQueryUserNotificationState is %r, not %d (QUNS_ACCEPTS_NOTIFICATIONS)" % (
            state, QUNS_ACCEPTS_NOTIFICATIONS)
    if toast_enabled == 0:
        return "%s is 0 under HKCU\\%s" % (TOAST_VALUE, TOAST_KEY)
    return None


def db_uri(path):
    return Path(path).resolve().as_uri() + "?mode=ro"


def query_notifications(path, token):
    """The `Notification` rows whose `Payload` holds `token` as UTF-8 or UTF-16-LE bytes."""
    needles = [token.encode("utf-8"), token.encode("utf-16-le")]
    db = sqlite3.connect(db_uri(path), uri=True)
    try:
        rows = db.execute(
            "SELECT n.[Order], n.[Id], n.[HandlerId], h.[PrimaryId] FROM [Notification] n "
            "JOIN [NotificationHandler] h ON h.[RecordId] = n.[HandlerId] "
            "WHERE instr(n.[Payload], ?) > 0 OR instr(n.[Payload], ?) > 0 "
            "ORDER BY n.[Order]", needles).fetchall()
    finally:
        db.close()
    return [dict(zip(("Order", "Id", "HandlerId", "PrimaryId"), row)) for row in rows]


def notification_counts(path):
    """`{"notifications": rows of `Notification`, "max_order": its highest `Order` or None,
    "handlers": rows of `NotificationHandler`, "python_handlers": the handler rows whose
    `PrimaryId` holds `python`}` (review S10s FIX-6). Read only; no `Payload` is read."""
    db = sqlite3.connect(db_uri(path), uri=True)
    try:
        notifications, max_order = db.execute(
            "SELECT count(*), max([Order]) FROM [Notification]").fetchone()
        handlers = db.execute("SELECT count(*) FROM [NotificationHandler]").fetchone()[0]
        named = db.execute(
            "SELECT [RecordId], [PrimaryId] FROM [NotificationHandler] "
            "WHERE instr(lower([PrimaryId]), 'python') > 0 ORDER BY [RecordId]").fetchall()
    finally:
        db.close()
    return {"notifications": notifications, "max_order": max_order, "handlers": handlers,
            "python_handlers": [dict(zip(("RecordId", "PrimaryId"), row)) for row in named]}


# ---- host reads (no write) --------------------------------------------------------------------

def read_notification_state():
    import ctypes

    state = ctypes.c_int(0)
    hr = ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state))
    if hr != 0:
        raise OSError("SHQueryUserNotificationState HRESULT 0x%08X" % (hr & 0xFFFFFFFF))
    return state.value


def read_toast_enabled():
    """The `ToastEnabled` value, or None when the key or the value is absent."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TOAST_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, TOAST_VALUE)
    except FileNotFoundError:
        return None
    return value


def database_path():
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), *DATABASE)


_PROCESS_NAMES = {}  # process id → image file name ("" when it cannot be opened)


def _process_name(kernel32, pid):
    import ctypes
    from ctypes import wintypes

    if pid not in _PROCESS_NAMES:
        name = ""
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if handle:
            try:
                buffer = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(len(buffer))
                if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                    name = buffer.value.replace("/", "\\").rsplit("\\", 1)[-1]
            finally:
                kernel32.CloseHandle(handle)
        _PROCESS_NAMES[pid] = name
    return _PROCESS_NAMES[pid]


def _all_windows():
    """Every top-level window in `FindWindowExW` walk order (the Z order, top first), each
    `{"handle", "class", "pid", "process", "visible", "cloaked", "rect": [x, y, w, h]}` in
    physical pixels as this process sees them. Read only; no window text."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    dwmapi = ctypes.WinDLL("dwmapi")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.FindWindowExW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR,
                                     wintypes.LPCWSTR]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
                                             wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                    wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    found, seen, hwnd = [], set(), None
    name = ctypes.create_unicode_buffer(256)
    while len(found) < WALK_LIMIT:
        hwnd = user32.FindWindowExW(None, hwnd, None, None)
        if not hwnd or hwnd in seen:
            break
        seen.add(hwnd)
        name.value = ""
        user32.GetClassNameW(hwnd, name, 256)
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        cloaked = wintypes.DWORD(0)
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked),
                                     ctypes.sizeof(cloaked))
        found.append({"handle": int(hwnd), "class": name.value, "pid": int(pid.value),
                      "process": _process_name(kernel32, int(pid.value)),
                      "visible": bool(user32.IsWindowVisible(hwnd)),
                      "cloaked": int(cloaked.value),
                      "rect": [rect.left, rect.top, rect.right - rect.left,
                               rect.bottom - rect.top]})
    return found


def _enum_handles():
    """The handles `EnumWindows` lists (for `beyond_enum`)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    found = set()

    def collect(hwnd, _lparam):
        found.add(int(hwnd))
        return True

    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(collect)
    user32.EnumWindows(proc, 0)
    return found


def _windows_only(out):
    """Probe 7p (b): the walk alone. Class counts, no handle, no rectangle, no text."""
    windows, listed = _all_windows(), _enum_handles()
    beyond = [w for w in windows if w["handle"] not in listed]
    shown = [w for w in beyond if w["visible"] and not w["cloaked"]]
    processes = {}
    for window in beyond:
        processes[window["process"]] = processes.get(window["process"], 0) + 1
    record = {"windows_only": True, "windows": len(windows), "enum_windows": len(listed),
              "classes": class_counts(windows), "beyond_enum": len(beyond),
              "beyond_enum_classes": class_counts(beyond),
              "beyond_enum_processes": dict(sorted(processes.items())),
              "beyond_enum_shown": class_counts(shown)}
    _write(out, record)
    print("toast_run: windows %d, EnumWindows %d, beyond_enum %d" % (
        len(windows), len(listed), len(beyond)))
    return 0


# ---- observers --------------------------------------------------------------------------------

def _unlink(*paths):
    for path in paths:
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            pass  # held open by a reader; the file is scratch beside the record


class _Observer:
    """O1: one `toast_observe.ps1` process for a case; it appends one JSON line per event."""

    def __init__(self, token, seconds, out):
        self.out = Path(out)
        self.stop_file = self.out.with_suffix(".stop")
        self.handle_file = self.out.with_suffix(".handles.json")
        _unlink(self.out, self.stop_file, self.handle_file)
        self.killed = False
        self.process = subprocess.Popen(
            ["pwsh", "-NoProfile", "-File", str(OBSERVER), "-Token", token, "-Seconds",
             str(seconds), "-Out", str(self.out), "-StopFile", str(self.stop_file),
             "-HandleFile", str(self.handle_file)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)

    def events(self):
        if not self.out.is_file():
            return []
        events = []
        for line in self.out.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass  # a line the observer is still writing
        return events

    def ready(self, pump):
        end = time.monotonic() + OBSERVER_READY_S
        while time.monotonic() < end and self.process.poll() is None:
            if any(e.get("kind") == "ready" for e in self.events()):
                return True
            pump(0.2)
        return any(e.get("kind") == "ready" for e in self.events())

    def texts(self):
        return [text for e in self.events() if e.get("kind") == "hit" for text in e["texts"]]

    def handles(self, handles):
        """Rewrite the handle file (a reader never sees half a file)."""
        temporary = str(self.handle_file) + ".tmp"
        try:
            with open(temporary, "w", encoding="utf-8") as f:
                json.dump(list(handles), f)
            os.replace(temporary, self.handle_file)
        except OSError:
            pass  # the observer holds the file open: the next period writes it

    def end(self):
        """Create the stop file, wait `OBSERVER_END_S` for the observer's own exit, kill only
        after that (review S10s FIX-1)."""
        self.stop_file.write_text("stop\n", encoding="utf-8")
        try:
            self.process.wait(timeout=OBSERVER_END_S)
        except subprocess.TimeoutExpired:
            self.killed = True
            self.process.kill()
            self.process.wait(timeout=10)
        _unlink(self.stop_file, self.handle_file)
        return self.process.returncode


def _crop(app, window, path):
    """O3: the window's rectangle alone, from the primary screen (physical pixels → Qt's
    units). `ValueError` before any grab for a window that fails `is_toast_host` (review
    S12 FIX-23)."""
    if not is_toast_host(window):
        raise ValueError("no crop of a %r window of %r: not the notification host" % (
            window.get("class"), window.get("process")))
    screen = app.primaryScreen()
    ratio = screen.devicePixelRatio()
    x, y, w, h = (int(round(value / ratio)) for value in window["rect"])
    pixmap = screen.grabWindow(0, x, y, w, h)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return bool(not pixmap.isNull() and pixmap.save(str(path), "PNG"))


# ---- the run ----------------------------------------------------------------------------------

def _pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def _note(errors, error):
    """Count one error of an observer aid; keep the first three distinct texts."""
    errors["count"] += 1
    text = ("%s: %s" % (type(error).__name__, error))[:200]
    if len(errors["first"]) < 3 and text not in errors["first"]:
        errors["first"].append(text)


def _counts(database):
    try:
        return notification_counts(database)
    except sqlite3.Error as e:
        return "error: %s" % e


def _run_case(app, name, token, args, record):
    from tests.qt import _builder
    from variety.core.ui_port import TrayState

    labels = CASES[name]
    titles = [TITLE % (token, label) for label in labels]
    case = {"calls": [], "notifications": [], "observer": None,
            "notification_state": (args.state_override if args.state_override is not None
                                   else read_notification_state())}
    record["cases"][name] = case
    observer, before = None, []
    with tempfile.TemporaryDirectory(prefix="variety-toast-") as profile:
        if not args.dry_run:
            observer = _Observer(token, SHOW_S * len(labels) + OBSERVER_MARGIN_S,
                                 Path(args.out).with_name("%s_%s_o1.jsonl" % (
                                     Path(args.out).stem, name)))
            record["observers_started"] += 1
            case["observer"] = {"ready": observer.ready(lambda s: _pump(app, s))}
            before, listed = _all_windows(), _enum_handles()
            case["windows_before"] = class_counts(before)
            case["beyond_enum"] = len([w for w in before if w["handle"] not in listed])
            case["window_changes"], case["window_changes_dropped"] = [], 0
            case["walk_errors"] = {"count": 0, "first": []}
            case["crop_errors"] = {"count": 0, "first": []}
            case["o2_counts"] = {"before": _counts(database_path()), "after": None}
        rig = _builder.build(profile)
        try:
            icon = rig.shell.tray_icon
            show = icon.showMessage

            def spy(title, message, *rest):
                case["calls"].append({"title": title, "message": message,
                                      "visible": icon.isVisible(),
                                      "icon_null": icon.icon().isNull(),
                                      "at": time.monotonic()})
                if not args.dry_run:
                    show(title, message, *rest)

            icon.showMessage = spy
            message = "Case %s of the Variety toast run. No action is needed." % name
            option = None if name in ICON_NONE else "Light"
            case["icon_option"] = option  # the value the `refresh_tray` call passes
            if option is None:
                rig.port.refresh_tray(TrayState(icon=option))
                rig.port.notify(titles[0], message)
            else:
                for title in titles:
                    rig.port.notify(title, message)
                rig.port.refresh_tray(TrayState(icon=option))
            if not args.dry_run:
                _observe(app, name, token, labels, titles, args, case, observer, before)
        finally:
            rig.close()
    if observer is not None:
        case["o2_counts"]["after"] = _counts(database_path())
        case["observer"]["exit"] = observer.end()
        case["observer"]["killed"] = observer.killed
        case["observer"]["events"] = observer.events()
        case["diagnose"] = diagnose(case)
    for call in case["calls"]:
        del call["at"]


def _observe(app, name, token, labels, titles, args, case, observer, before):
    """The wait of one case: the window walk each `WALK_S`, O2 after `O2_AFTER_S`, O3 from
    `O3_AFTER_S` on while O1 has read no text and no crop is saved, O2 again at the end."""
    database = database_path()

    def rows(key):
        try:
            return query_notifications(database, key)
        except sqlite3.Error as e:
            return "error: %s" % e

    keys = ["%s %s" % (token, label) for label in labels]
    calls = [call["at"] for call in case["calls"]]
    first = min(calls, default=time.monotonic())
    start = max(calls, default=first)
    own = {os.getpid(), observer.process.pid}
    known = {window["handle"]: window for window in before}
    changed = []  # handles of the changed windows of another process, oldest first
    early, crop = None, None
    end = start + SHOW_S * len(labels)
    while time.monotonic() < end:
        _pump(app, WALK_S)
        waited = time.monotonic() - start
        now = []
        try:  # a walk that raises is recorded; the case goes on (one run is left)
            now = _all_windows()
            for window, why in window_changes(known, now):
                entry = dict(window, why=why, own=window["pid"] in own,
                             t=round(time.monotonic() - first, 2))
                if len(case["window_changes"]) < CHANGES_LIMIT:
                    case["window_changes"].append(entry)
                else:
                    case["window_changes_dropped"] += 1
                if not entry["own"] and window["handle"] not in changed:
                    changed.append(window["handle"])
            known = {window["handle"]: window for window in now}
            observer.handles(observer_handles(changed, now))
        except Exception as e:
            _note(case["walk_errors"], e)
        if early is None and waited >= O2_AFTER_S:
            early = [rows(key) for key in keys]
        if (not crop and waited >= O3_AFTER_S and case["crop_errors"]["count"] < 3
                and not observer.texts()):
            target = crop_choice(now, set(changed), own)
            if target is not None:
                path = Path(args.crop_dir) / ("%s_crop.png" % name)
                case["crop_window"] = {"class": target["class"], "rect": target["rect"],
                                       "process": target["process"],
                                       "t": round(time.monotonic() - first, 2)}
                try:
                    if _crop(app, target, path):
                        crop = str(path)
                except Exception as e:
                    _note(case["crop_errors"], e)
    late = [rows(key) for key in keys]
    texts = observer.texts()
    for index, key in enumerate(keys):
        case["notifications"].append(notification_item(
            key, titles[index], early[index] if early is not None else None, late[index],
            texts, crop))


def notification_item(key, title, early, late, texts, crop):
    """One notification of a case from the O2 reads during the case (FIX-S20-5): `early` and
    `late` are row lists of `query_notifications`, an error text, or None (not read).
    `o2_reads` holds the two row counts (or the error text, or None); `o2_rows` the larger
    count; `primary_ids` the distinct `PrimaryId` values of both reads in read order."""
    reads, counts, ids = [], [], []
    for rows in (early, late):
        if isinstance(rows, list):
            reads.append(len(rows))
            counts.append(len(rows))
            for row in rows:
                if row.get("PrimaryId") not in ids:
                    ids.append(row.get("PrimaryId"))
        else:
            reads.append(rows)
    item = {"token": key, "title": title, "o1_texts": texts, "o2_rows": max(counts, default=0),
            "o2_reads": reads, "primary_ids": ids, "o3_crop": crop or None}
    item["verdict"] = verdict(item)
    return item


def _write(path, record):
    """The record through `host_state.write_state`, which tries its `os.replace` again on
    `PermissionError` (`host_state.retry`; review S12 FIX-41)."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    host_state.write_state(path, json.loads(json.dumps(record)))  # tuples as lists


def main(argv=None):
    parser = argparse.ArgumentParser(description="The [Q-23] toast run (TP-7.1f1).")
    parser.add_argument("--out", required=True)
    parser.add_argument("--crop-dir")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--state-override", type=int)
    parser.add_argument("--windows-only", action="store_true")
    parser.add_argument("--installed")
    parser.add_argument("--profile")
    args = parser.parse_args(argv)
    if args.installed and not args.profile:
        parser.error("--installed needs --profile")
    if args.profile and not args.installed:
        parser.error("--profile needs --installed")
    if args.installed and args.windows_only:
        parser.error("--installed is not accepted with --windows-only")
    if args.state_override is not None and not args.dry_run:
        parser.error("--state-override is accepted with --dry-run only")
    if args.windows_only and args.dry_run:
        parser.error("--windows-only is not accepted with --dry-run")
    if args.windows_only:
        return _windows_only(args.out)
    if not args.dry_run and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        parser.error("without --dry-run the toast run needs the native platform; the "
                     "environment holds QT_QPA_PLATFORM=offscreen")
    if args.crop_dir is None:
        args.crop_dir = str(Path(args.out).resolve().parent / "toast_crops")
    if args.state_override is not None:
        state, enabled = args.state_override, None
    else:
        state, enabled = read_notification_state(), read_toast_enabled()
    record = {"dry_run": args.dry_run, "token": secrets.token_hex(4),
              "notification_state": state, "toast_enabled": enabled,
              "stopped": stop_reason(state, enabled), "observers_started": 0, "verdict": None,
              "cases": {}}
    if args.installed:
        record["installed"] = str(args.installed)
        record["profile"] = str(args.profile)
        record["servers"] = installed_servers()
    # The host-state read of rule 19. The source mode restores nothing; the installed mode
    # runs inside `desktop_guard()` (`run_installed_guarded`, FIX-S20-4).
    if not args.dry_run:
        record["host"] = {"captured": host_state.capture(), "differs": None}
    _write(args.out, record)  # the state file, before the first notification
    if record["stopped"]:
        print("toast_run: stopped, no notification shown: %s" % record["stopped"],
              file=sys.stderr)
        return 4
    if args.installed and args.dry_run:
        copies = installed_copies(args.profile, record["token"], FIXTURE)
        calls = installed_calls(args.installed, args.profile, copies)
        for name in CASES:
            record["cases"][name] = {"argv": calls[name],
                                     "server": "None" if name == "A" else "Light"}
        _write(args.out, record)
        return 0
    if not args.installed:
        os.environ["VARIETY_PLATFORM"] = "fake"
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([str(SCRIPT)])
    app.setQuitOnLastWindowClosed(False)
    record["platform"] = app.platformName()
    if args.dry_run:
        import variety.qt.shell as shell_mod

        shell_mod.tray_available = lambda: True
    guard_rc = None
    if args.installed:
        guard_rc = run_installed_guarded(app, args, record)
        _write(args.out, record)
        if guard_rc == 2:
            print("toast_run: desktop guard refused, no server started: %s"
                  % record["desktop"]["message"], file=sys.stderr)
            return 2
    else:
        for name in CASES:
            _run_case(app, name, record["token"], args, record)
            _write(args.out, record)
    cases = record["cases"]
    counts = {name: len(cases.get(name, {}).get("calls", [])) for name in CASES}
    if args.dry_run:
        _write(args.out, record)
        return 0 if counts == WANT_CALLS else 1
    verdicts = [n["verdict"] for name in CASES
                for n in cases.get(name, {}).get("notifications", [])]
    record["verdict"] = run_verdict(verdicts) if len(verdicts) == 5 else "FAIL"
    record["host"]["differs"] = host_state.differs(record["host"]["captured"],
                                                   host_state.capture())
    _write(args.out, record)
    print("toast_run: %s %s; diagnose %s" % (
        record["verdict"], " ".join(verdicts),
        " ".join("%s=%s" % (name, cases.get(name, {}).get("diagnose")) for name in CASES)))
    if guard_rc == 5:  # FIX-S20-4: a desktop restore failure stops for the orchestrator
        return 5
    return 0 if record["verdict"] == "PASS" and counts == WANT_CALLS else 1


if __name__ == "__main__":
    sys.exit(main())
