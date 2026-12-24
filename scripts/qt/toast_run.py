r"""Toast run: the one script that shows a notification on the desktop (TP-7.1f1; [Q-23];
phase 3 plan rules 18, 19; TP-7.1b mechanisms (i), (iii)). A named run after its notice.

Usage: toast_run.py --out RECORD.json [--crop-dir DIR] [--dry-run] [--state-override N]

It builds a `QApplication`, and for each case a `Shell` from `tests/qt/_builder.py` (fake
engine, fake platform, temp profile) with the real `QSystemTrayIcon`. Every title is
`Variety test <token> <label>`; the token is 8 random hex digits.
- A: `refresh_tray(TrayState(icon=None))`, then one `notify` (icon option "None").
- B: one `notify`, then `refresh_tray(TrayState(icon="Light"))`.
- C: two `notify` calls, then the refresh.

Before case A it reads the notification state and stops with exit 4 and no notification when
`stop_reason` gives a text: `SHQueryUserNotificationState` is not 5
(`QUNS_ACCEPTS_NOTIFICATIONS`), or the value `ToastEnabled` of the HKCU key `TOAST_KEY` is
present and 0 (absent is read as on). It changes no notification setting. The record is
written before the first case and again at the end.

Observers per notification, in this order (the record keeps each result):
- O1 `toast_observe.ps1` under `pwsh -NoProfile -File`, started before the case: UI Automation
  text of each new top-level window whose subtree holds the token.
- O2 `query_notifications`: a read-only query (`mode=ro`) of the user's notification database
  for payloads that hold the title's token, 1 s after the last `showMessage` and after the
  icon's hold time.
- O3, only when O1 read no text: the rectangle of the newest window that appeared after the
  case started is copied with `QScreen.grabWindow(0, x, y, w, h)` into
  `<crop dir>/<case>_crop.png`. No image of the whole desktop is taken.
`verdict(record)`: SEEN (O1 read the token), IMAGE (O1 read no text, O3 saved a crop),
DELIVERED (O2 alone), NONE. `run_verdict`: PASS when every notification is SEEN or IMAGE.

`--dry-run` replaces `showMessage` with a spy that makes no call, starts no observer, takes
no crop and sets `variety.qt.shell.tray_available` to return True (False offscreen, probe
7i); the spy records `isVisible()` and `icon().isNull()` at each call. `--state-override N`
stands for both state reads and is accepted with `--dry-run` only, so a dry run makes no
host read. Without `--dry-run` the script exits 2 when `QT_QPA_PLATFORM` is `offscreen`.

Exit: 0 the run verdict is PASS (dry run: the calls were 1, 1 and 2); 1 otherwise; 2 usage;
4 stopped by the notification state. This module imports no Qt and makes no Win32 call at
import time (TN-01).
"""

import argparse
import json
import os
import secrets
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
CASES = {"A": ("A",), "B": ("B",), "C": ("C1", "C2")}  # case → the labels of its titles
WANT_CALLS = {"A": 1, "B": 1, "C": 2}
TITLE = "Variety test %s %s"
OBSERVER_READY_S = 30  # pwsh start and the UI Automation assembly load
SHOW_S = 8  # one notification: the balloon time and the icon's hold, with a margin
O2_AFTER_S = 1.0
O3_AFTER_S = 3.0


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
    ok = bool(verdicts) and all(v in ("SEEN", "IMAGE") for v in verdicts)
    return "PASS" if ok else "FAIL"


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


def _visible_windows():
    """{handle: (class name, [x, y, w, h])} of the visible top-level windows, in physical
    pixels as this process sees them."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    found = {}

    def collect(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            name = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, name, 256)
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            found[int(hwnd)] = (name.value, [rect.left, rect.top, rect.right - rect.left,
                                             rect.bottom - rect.top])
        return True

    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(collect)
    user32.EnumWindows(proc, 0)
    return found


# ---- observers --------------------------------------------------------------------------------

class _Observer:
    """O1: one `toast_observe.ps1` process for a case; it appends one JSON line per event."""

    def __init__(self, token, seconds, out):
        self.out = Path(out)
        self.process = subprocess.Popen(
            ["pwsh", "-NoProfile", "-File", str(OBSERVER), "-Token", token, "-Seconds",
             str(seconds), "-Out", str(self.out)],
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

    def end(self):
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)
        return self.process.returncode


def _crop(app, rect, path):
    """O3: the rectangle alone, from the primary screen (physical pixels → Qt's units)."""
    screen = app.primaryScreen()
    ratio = screen.devicePixelRatio()
    x, y, w, h = (int(round(value / ratio)) for value in rect)
    pixmap = screen.grabWindow(0, x, y, w, h)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return bool(not pixmap.isNull() and pixmap.save(str(path), "PNG"))


# ---- the run ----------------------------------------------------------------------------------

def _pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def _run_case(app, name, token, args, record):
    from tests.qt import _builder
    from variety.core.ui_port import TrayState

    labels = CASES[name]
    titles = [TITLE % (token, label) for label in labels]
    case = {"calls": [], "notifications": [], "observer": None}
    record["cases"][name] = case
    observer, before = None, {}
    with tempfile.TemporaryDirectory(prefix="variety-toast-") as profile:
        if not args.dry_run:
            observer = _Observer(token, OBSERVER_READY_S + SHOW_S * len(labels) + 4,
                                 Path(args.out).with_name("%s_%s_o1.jsonl" % (
                                     Path(args.out).stem, name)))
            record["observers_started"] += 1
            case["observer"] = {"ready": observer.ready(lambda s: _pump(app, s))}
            before = _visible_windows()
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
            if name == "A":
                rig.port.refresh_tray(TrayState(icon=None))
                rig.port.notify(titles[0], message)
            else:
                for title in titles:
                    rig.port.notify(title, message)
                rig.port.refresh_tray(TrayState(icon="Light"))
            if not args.dry_run:
                _observe(app, name, token, labels, titles, args, case, observer, before)
        finally:
            rig.close()
    if observer is not None:
        case["observer"]["exit"] = observer.end()
        case["observer"]["events"] = observer.events()
    for call in case["calls"]:
        del call["at"]


def _observe(app, name, token, labels, titles, args, case, observer, before):
    """The wait of one case: O2 after `O2_AFTER_S`, O3 after `O3_AFTER_S` when O1 has read no
    text, O2 again at the end."""
    database = database_path()

    def rows(key):
        try:
            return len(query_notifications(database, key))
        except sqlite3.Error as e:
            return "error: %s" % e

    keys = ["%s %s" % (token, label) for label in labels]
    start = max([call["at"] for call in case["calls"]], default=time.monotonic())
    early, crop = None, None
    end = start + SHOW_S * len(labels)
    while time.monotonic() < end:
        _pump(app, 0.2)
        waited = time.monotonic() - start
        if early is None and waited >= O2_AFTER_S:
            early = [rows(key) for key in keys]
        if crop is None and waited >= O3_AFTER_S:
            crop = ""
            if not observer.texts():
                new = [(handle, item) for handle, item in _visible_windows().items()
                       if handle not in before]
                if new:
                    path = Path(args.crop_dir) / ("%s_crop.png" % name)
                    case["crop_window"] = {"class": new[-1][1][0], "rect": new[-1][1][1]}
                    if _crop(app, new[-1][1][1], path):
                        crop = str(path)
    late = [rows(key) for key in keys]
    texts = observer.texts()
    for index, key in enumerate(keys):
        counts = [n for n in ((early or [0] * len(keys))[index], late[index])
                  if isinstance(n, int)]
        item = {"token": key, "title": titles[index], "o1_texts": texts,
                "o2_rows": max(counts, default=0),
                "o2_reads": [(early or [None] * len(keys))[index], late[index]],
                "o3_crop": crop or None}
        item["verdict"] = verdict(item)
        case["notifications"].append(item)


def _write(path, record):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    host_state.write_state(path, json.loads(json.dumps(record)))  # tuples as lists


def main(argv=None):
    parser = argparse.ArgumentParser(description="The [Q-23] toast run (TP-7.1f1).")
    parser.add_argument("--out", required=True)
    parser.add_argument("--crop-dir")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--state-override", type=int)
    args = parser.parse_args(argv)
    if args.state_override is not None and not args.dry_run:
        parser.error("--state-override is accepted with --dry-run only")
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
    if not args.dry_run:  # the host-state read of rule 19; the run restores nothing
        record["host"] = {"captured": host_state.capture(), "differs": None}
    _write(args.out, record)  # the state file, before the first notification
    if record["stopped"]:
        print("toast_run: stopped, no notification shown: %s" % record["stopped"],
              file=sys.stderr)
        return 4
    os.environ["VARIETY_PLATFORM"] = "fake"
    from PySide6.QtWidgets import QApplication

    import variety.qt.shell as shell_mod

    app = QApplication.instance() or QApplication([str(SCRIPT)])
    app.setQuitOnLastWindowClosed(False)
    record["platform"] = app.platformName()
    if args.dry_run:
        shell_mod.tray_available = lambda: True
    for name in CASES:
        _run_case(app, name, record["token"], args, record)
        _write(args.out, record)
    counts = {name: len(record["cases"][name]["calls"]) for name in CASES}
    if args.dry_run:
        _write(args.out, record)
        return 0 if counts == WANT_CALLS else 1
    verdicts = [n["verdict"] for name in CASES for n in record["cases"][name]["notifications"]]
    record["verdict"] = run_verdict(verdicts)
    record["host"]["differs"] = host_state.differs(record["host"]["captured"],
                                                   host_state.capture())
    _write(args.out, record)
    print("toast_run: %s %s" % (record["verdict"], " ".join(verdicts)))
    return 0 if record["verdict"] == "PASS" and counts == WANT_CALLS else 1


if __name__ == "__main__":
    sys.exit(main())
