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

"""TN-01: the toast run's tools. No Qt import; no toast, no observer process and no read of
the host's notification database.

Interface this suite fixes: `scripts/qt/toast_run.py` imports with
no PySide6 and no Win32 call at module level, and holds:
- `verdict(record) -> "SEEN" | "IMAGE" | "DELIVERED" | "NONE"` for one notification's observer
  record `{"token": str, "o1_texts": [str, ...], "o2_rows": int, "o3_crop": str | None}`:
  SEEN when a text of O1 holds the token; IMAGE when O1 read no text and O3 saved a crop;
  DELIVERED when neither holds and O2 found the entry; else NONE.
- `run_verdict(verdicts) -> "PASS" | "FAIL"`: PASS when the list is not empty and every
  verdict is SEEN (an IMAGE is a picture no script has read).
- `stop_reason(state, toast_enabled) -> str | None`, the one stop rule: None
  when `state` is 5 (`QUNS_ACCEPTS_NOTIFICATIONS`) and `toast_enabled` (the `ToastEnabled`
  value, None when absent) is not 0; else a text that names the state or `ToastEnabled`.
- `db_uri(path) -> str`: the SQLite URI of the notification database, `file:` form with
  `mode=ro`.
- `query_notifications(path, token) -> [{"Order": int, "Id": int, "HandlerId": int,
  "PrimaryId": str}, ...]`, by `Order`: the rows of `Notification` whose `Payload` holds the
  token as UTF-8 or as UTF-16-LE bytes, joined to `NotificationHandler` on `HandlerId` =
  `RecordId`. It opens `toast_run.sqlite3.connect(db_uri(path), uri=True)` and closes it.
- Every `grabWindow` call in `toast_run.py` passes five arguments (window 0 and four
  rectangle integers). Neither `toast_run.py` nor `toast_observe.ps1` holds `ImageGrab` or
  `CopyFromScreen`.

Diagnosis and counts:
- `diagnose(case) -> "read" | "shown_unread" | "not_shown" | "blind"` for one case's record
  `{"notifications": [{"verdict": str}, ...], "window_changes": [{"t": seconds since the
  first `showMessage`, "own": bool}, ...], "beyond_enum": int, "observer": {"exit": int,
  "events": [{"kind": "done", "polls": int}, ...]} | None}`. `read`: a notification is SEEN.
  `shown_unread`: none SEEN and an entry with `own` False lies within `SHOW_S` × the number
  of notifications. `not_shown`: no such entry, `beyond_enum` above 0, a `done` event with
  `polls` above 0, observer exit 0 and no `walk_errors` (a walk that raised is kept
  as `{"count": int, "first": [str, ...]}` and the case is not called `not_shown`).
  `blind`: any other record. A pure function.
- `notification_counts(path) -> {"notifications": int, "max_order": int | None, "handlers":
  int, "python_handlers": [{"RecordId": int, "PrimaryId": str}, ...]}` through the same
  `mode=ro` URI.
- `toast_run.py` does not hold `GetWindowText` (no window title is read by the walk).
- `_write(path, record)`: the record through `host_state.write_state`.
- `host_state.retry(call)`: `call()` up to `host_state.WRITE_TRIES` (8)
  times, `host_state.WRITE_RETRY_S` (0.25 s) apart, on `PermissionError` (`os.replace` onto
  a record under OneDrive raises `[WinError 5]`); the last error is raised.
  `host_state.write_state` runs its `os.replace` through it and leaves no `.tmp` file
  when it fails. `toast_run.py` holds neither constant.

Notification host filter (an unfiltered run saved a crop of a `chrome.exe` window and
printed PASS):
- `TOAST_PROCESS` `ShellExperienceHost.exe`, `TOAST_CLASS` `Windows.UI.Core.CoreWindow`
  (the toast window's process and class in a recorded run) and
  `is_toast_host(window) -> bool`: the window's `process` equals `TOAST_PROCESS` without case
  and its `class` equals `TOAST_CLASS`.
- `crop_choice(now, changed, own)` returns a window only when it passes `is_toast_host`.
- `_crop(app, window, path)` takes the window record and raises `ValueError` before any
  `grabWindow` call for a window that fails `is_toast_host`.
- `diagnose`: `shown_unread` needs a `window_changes` entry that passes `is_toast_host`, is
  `visible`, has `cloaked` 0, is not `own` and lies inside the time limit. A case with no
  SEEN whose `notification_state` is present and not 5 is `blind`.
- `observer_handles(changed, now) -> [handle, ...]`: the handles of `changed` (oldest first)
  whose window is in the walk `now` and passes `is_toast_host`, the newest `HANDLES_LIMIT`.
"""

import ast
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "qt" / "toast_run.py"
OBSERVER = CLONE / "scripts" / "qt" / "toast_observe.ps1"
TOKEN, OTHER = "9f3a1c7e", "0b5d2e44"
FULL_GRAB_TEXT = ("ImageGrab", "CopyFromScreen")
TITLE_READ_TEXT = "GetWindowText"
# the two tables of the Windows notification database, reduced
SCHEMA = """
CREATE TABLE [NotificationHandler] ( [RecordId] INTEGER PRIMARY KEY, [PrimaryId] TEXT NOT NULL
 COLLATE NOCASE, [WNSId] TEXT COLLATE NOCASE, [HandlerType] TEXT, [WNFEventName] INT64,
 [SystemDataPropertySet] BLOB, [CreatedTime] DATETIME, [ModifiedTime] DATETIME, [ParentId] TEXT
 COLLATE NOCASE, [ContainerSid] TEXT COLLATE NOCASE);
CREATE TABLE [Notification]( [Order] INTEGER NOT NULL PRIMARY KEY, [Id] INTEGER NOT NULL,
 [HandlerId] INTEGER CONSTRAINT[NotificationToHandler] REFERENCES[NotificationHandler]([RecordId])
 ON DELETE CASCADE ON UPDATE CASCADE, [ActivityId] GUID,[Type] TEXT NOT NULL, [Payload] BLOB,
 [Tag] TEXT, [Group] TEXT, [ExpiryTime] INT64, [ArrivalTime] INT64, [DataVersion] INT64 DEFAULT
 '0', [PayloadType] TEXT NOT NULL, [BootId] INT64 DEFAULT '0', [ExpiresOnReboot] BOOLEAN DEFAULT
 'FALSE', UNIQUE([Id]) ON CONFLICT REPLACE);
"""


def _module():
    assert SCRIPT.is_file(), "missing: %s" % SCRIPT
    before = {name for name in sys.modules if name.startswith("PySide6")}
    spec = importlib.util.spec_from_file_location("toast_run_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    loaded = {name for name in sys.modules if name.startswith("PySide6")} - before
    assert loaded == set(), "toast_run.py imports Qt at module level: %s" % sorted(loaded)[:3]
    return module


def full_grabs(py_text, other_texts=()):
    """`(line, text)` of every `grabWindow` call without five arguments in `py_text`, and of
    every `ImageGrab` or `CopyFromScreen` in it or in `other_texts` (line 0 for the others)."""
    hits = []
    for node in ast.walk(ast.parse(py_text)):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "grabWindow"
                and (len(node.args) + len(node.keywords) != 5
                     or any(isinstance(a, ast.Starred) for a in node.args))):
            hits.append((node.lineno, "grabWindow"))
    for number, line in enumerate(py_text.splitlines(), 1):
        hits += [(number, word) for word in FULL_GRAB_TEXT if word in line]
    for text in other_texts:
        hits += [(0, word) for word in FULL_GRAB_TEXT if word in text]
    return sorted(hits)


def title_reads(py_text):
    """The line numbers of `py_text` that hold `GetWindowText` (any form of the call)."""
    return [number for number, line in enumerate(py_text.splitlines(), 1)
            if TITLE_READ_TEXT in line]


HOST = ("ShellExperienceHost.exe", "Windows.UI.Core.CoreWindow")  # notification host window
# a recorded toast run case, reduced: the 11
# entries of other processes as (process, class, visible, cloaked, t)
RUN2_A = [
    ("explorer.exe", "EdgeUiInputWndClass", True, 0, 1.98),
    ("chrome.exe", "Chrome_WidgetWin_1", True, 0, 1.98),
    ("explorer.exe", "EdgeUiInputTopWndClass", True, 1, 1.98),
    ("explorer.exe", "XamlExplorerHostIslandWindow", True, 0, 6.79),
    ("chrome.exe", "Chrome_WidgetWin_0", False, 0, 6.79),
    ("chrome.exe", "Chrome_WidgetWin_1", True, 0, 6.79),
    ("explorer.exe", "XamlExplorerHostIslandWindow", True, 0, 7.03),
    ("chrome.exe", "Chrome_WidgetWin_1", True, 0, 7.03),
    ("chrome.exe", "Chrome_WidgetWin_1", True, 0, 7.29),
    ("chrome.exe", "Chrome_WidgetWin_1", True, 0, 7.54),
    ("explorer.exe", "Windows.UI.Core.CoreWindow", False, 0, 7.54),
]


def _entry(process, class_name, visible=True, cloaked=0, t=0.25, own=False):
    return {"t": t, "own": own, "process": process, "class": class_name, "visible": visible,
            "cloaked": cloaked, "why": "new"}


def _window(handle, process, class_name, pid=900, visible=True, cloaked=0):
    return {"handle": handle, "class": class_name, "pid": pid, "process": process,
            "visible": visible, "cloaked": cloaked, "rect": [1500, 800, 400, 150]}


def _run2_a(*more, **keys):
    """`diagnose` fixture: run 2 case A reduced (`beyond_enum` 73, O1 `done` with `polls`
    29 and exit 0, `walk_errors` 0, verdict IMAGE) with the entries `more` added."""
    case = {"calls": [], "notifications": [{"verdict": "IMAGE"}],
            "window_changes": [_entry(*row[:4], t=row[4]) for row in RUN2_A] + list(more),
            "beyond_enum": 73, "walk_errors": {"count": 0, "first": []},
            "observer": {"ready": True, "exit": 0, "killed": False,
                         "events": [{"kind": "ready"}, {"kind": "done", "polls": 29}]}}
    case.update(keys)
    return case


class _GrabCounter:
    """A stand-in for `QApplication` in `_crop`: it counts `grabWindow` calls."""

    def __init__(self):
        self.grabs = []

    def primaryScreen(self):
        return self

    def devicePixelRatio(self):
        return 1.5

    def grabWindow(self, *args):
        self.grabs.append(args)
        return self

    def isNull(self):
        return False

    def save(self, path, _format):
        Path(path).write_bytes(b"png")
        return True


def _case(verdicts, changes=(), beyond=3, events=(("done", 40),), exit_code=0):
    """A fixture case record for `diagnose`: `changes` is `(t, own)` per entry, each a
    visible, uncloaked window of the notification host, and `events` is `(kind, polls)` per
    observer event after the `ready` line."""
    return {"calls": [], "notifications": [{"verdict": v} for v in verdicts],
            "window_changes": [_entry(*HOST, t=t, own=own) for t, own in changes],
            "beyond_enum": beyond,
            "observer": {"ready": True, "exit": exit_code,
                         "events": [{"kind": "ready"}] + [{"kind": kind, "polls": polls}
                                                          for kind, polls in events]}}


def _database(path):
    payload = "<toast><visual><binding><text>Variety %s</text></binding></visual></toast>"
    db = sqlite3.connect(str(path))
    db.executescript(SCHEMA)
    db.execute("INSERT INTO NotificationHandler (RecordId, PrimaryId) VALUES (7, 'python.exe')")
    db.execute("INSERT INTO NotificationHandler (RecordId, PrimaryId) VALUES (8, 'Other.App')")
    rows = [(1, 101, (payload % TOKEN).encode("utf-8")),
            (2, 102, (payload % TOKEN).encode("utf-16-le")),
            (3, 103, (payload % OTHER).encode("utf-8")),
            (4, 104, None)]
    db.executemany("INSERT INTO Notification ([Order], Id, HandlerId, Type, Payload, "
                   "PayloadType) VALUES (?, ?, 7, 'toast', ?, 'Xml')", rows)
    db.commit()
    db.close()


@pytest.mark.parametrize("case", ["verdict", "db_query", "no_full_grab"])
def test_tn01_toast_tools(case, tmp_path, monkeypatch):
    """TN-01. [verdict] four fixture observer records → SEEN, IMAGE, DELIVERED, NONE;
    a text of O1 without the token gives no SEEN and blocks IMAGE; the run verdict is PASS
    for a list of SEEN alone, FAIL with IMAGE, DELIVERED or NONE in the list and for an
    empty list;
    `stop_reason`: (5, absent) and (5, 1) → None, (5, 0) → a text naming `ToastEnabled`,
    (4, absent) → a text naming 4. `diagnose`, one fixture case
    per value: SEEN → `read`, also beside a NONE of the same case and with an unhealthy
    observer; an entry of the notification host at 1.2 s → `shown_unread`, also with IMAGE;
    own entries alone, or an entry past `SHOW_S` × titles → `not_shown` (the same entry
    inside the limit of two titles → `shown_unread`); `beyond_enum` 0, no `done` event,
    `polls` 0, observer exit 1, no observer, a `walk_errors` count → `blind`. Host
    filter: a recorded case reduced (11 entries of `chrome.exe` and `explorer.exe`) →
    `not_shown`; with one visible, uncloaked host entry → `shown_unread`, also with the
    process name in another case; that entry cloaked, hidden, of another class, own or late
    → `not_shown`; with `notification_state` 4 → `blind`. `crop_choice`: a changed
    `chrome.exe` window above a changed host window → the host window; the `chrome.exe`
    window alone, the host window cloaked, own or unchanged → None. `_crop` on a
    `chrome.exe` window → `ValueError`, 0 `grabWindow` calls, no file, no folder; on the
    host window → one five-argument call. `observer_handles`: a host handle in the walk, a
    host handle gone from it and a `chrome.exe` handle → the first alone; the newest
    `HANDLES_LIMIT`. A visible `explorer.exe` window of the host's
    class fails `is_toast_host`, gives `not_shown` as a `window_changes` entry and None
    from `crop_choice`; `_crop` on it raises `ValueError` with 0 grabs; its handle is
    left out of `observer_handles`.
    [db_query] a fixture SQLite file with the two tables of the notification database and
    four `Payload` rows (the token as UTF-8, as UTF-16-LE, another token, NULL) → rows 101
    and 102 alone, with the handler's `PrimaryId`; the URI passed to `sqlite3.connect` holds
    `mode=ro` with `uri=True`; the file's bytes are unchanged; `notification_counts` → 4
    rows, highest `Order` 4, 2 handlers, the one handler row naming `python`, through one
    `mode=ro` connection; `_write` through `host_state.write_state` with an
    `os.replace` that raises `PermissionError` twice → the record written with tuples as
    lists, 3 calls, 2 waits of `WRITE_RETRY_S`; with one that always raises → 8 calls, 7
    waits, `PermissionError`, no `.tmp` file left and the record as first written;
    `retry` returns its call's value and lets another error through at once.
    [no_full_grab] control first: three plants →
    3 hits (a one-argument `grabWindow`, `ImageGrab`, `CopyFromScreen` in the observer text)
    and a five-argument `grabWindow` → 0; then the two scripts → 0 hits, with at least one
    `grabWindow` call in `toast_run.py`; one `GetWindowTextW` plant → 1 title read, and
    `toast_run.py` → 0."""
    if case == "no_full_grab":
        planted = ("pixmap = screen.grabWindow(0)\n"
                   "from PIL import ImageGrab\n"
                   "crop = screen.grabWindow(0, x, y, w, h)\n")
        assert full_grabs(planted, ["$g.CopyFromScreen(0, 0, 0, 0, $size)"]) == [
            (0, "CopyFromScreen"), (1, "grabWindow"), (2, "ImageGrab")]
        assert full_grabs("crop = screen.grabWindow(0, x, y, w, h)\n") == []
        assert SCRIPT.is_file() and OBSERVER.is_file(), (SCRIPT, OBSERVER)
        text = SCRIPT.read_text(encoding="utf-8")
        assert full_grabs(text, [OBSERVER.read_text(encoding="utf-8")]) == []
        assert "grabWindow" in text
        assert title_reads("a = 1\nuser32.GetWindowTextW(hwnd, buffer, 256)\n") == [2]
        assert title_reads(text) == [], title_reads(text)
        return
    toast_run = _module()
    if case == "verdict":
        records = [
            {"token": TOKEN, "o1_texts": ["Variety " + TOKEN, "body"], "o2_rows": 1,
             "o3_crop": None},
            {"token": TOKEN, "o1_texts": [], "o2_rows": 0, "o3_crop": "A_crop.png"},
            {"token": TOKEN, "o1_texts": [], "o2_rows": 1, "o3_crop": None},
            {"token": TOKEN, "o1_texts": [], "o2_rows": 0, "o3_crop": None},
        ]
        verdicts = [toast_run.verdict(r) for r in records]
        assert verdicts == ["SEEN", "IMAGE", "DELIVERED", "NONE"], verdicts
        other = {"token": TOKEN, "o1_texts": ["Variety " + OTHER], "o2_rows": 0,
                 "o3_crop": "B_crop.png"}
        assert toast_run.verdict(other) == "NONE"
        assert toast_run.run_verdict(verdicts[:1]) == "PASS"
        assert toast_run.run_verdict(["SEEN"] * 5) == "PASS"
        assert toast_run.run_verdict(verdicts[:2]) == "FAIL"
        assert toast_run.run_verdict(["IMAGE", "SEEN", "SEEN", "SEEN", "SEEN"]) == "FAIL"
        assert toast_run.run_verdict(verdicts[:3]) == "FAIL"
        assert toast_run.run_verdict(verdicts) == "FAIL"
        assert toast_run.run_verdict([]) == "FAIL"
        assert toast_run.stop_reason(5, None) is None
        assert toast_run.stop_reason(5, 1) is None
        assert "ToastEnabled" in toast_run.stop_reason(5, 0)
        assert "4" in toast_run.stop_reason(4, None)
        limit = toast_run.SHOW_S
        other, own = (1.2, False), (1.2, True)
        cases = [
            ("read", _case(["SEEN"])),
            ("read", _case(["NONE", "SEEN"], beyond=0, events=(), exit_code=1)),
            ("shown_unread", _case(["NONE"], [other])),
            ("shown_unread", _case(["IMAGE"], [own, other], beyond=0, events=(), exit_code=1)),
            ("shown_unread", _case(["NONE", "NONE"], [(limit + 0.5, False)])),
            ("shown_unread", _case(["DELIVERED"], [(float(limit), False)])),
            ("not_shown", _case(["NONE"])),
            ("not_shown", _case(["NONE"], [own])),
            ("not_shown", _case(["NONE"], [(limit + 0.5, False)])),
            ("not_shown", _case(["DELIVERED", "NONE"], [(2 * limit + 0.5, False)])),
            ("blind", _case(["NONE"], beyond=0)),
            ("blind", _case(["NONE"], events=())),
            ("blind", _case(["NONE"], events=(("done", 0),))),
            ("blind", _case(["NONE"], events=(("window", 40),))),
            ("blind", _case(["NONE"], exit_code=1)),
            ("blind", dict(_case(["NONE"]), observer=None)),
            ("blind", dict(_case(["NONE"]), walk_errors={"count": 2, "first": ["OSError: x"]})),
            ("not_shown", dict(_case(["NONE"]), walk_errors={"count": 0, "first": []})),
            ("blind", {"calls": [], "notifications": []}),
        ]
        got = [toast_run.diagnose(case) for _want, case in cases]
        assert got == [want for want, _case_record in cases], got
        assert sorted(set(got)) == sorted(toast_run.DIAGNOSES), toast_run.DIAGNOSES
        # the notification host's window alone counts
        assert (toast_run.TOAST_PROCESS, toast_run.TOAST_CLASS) == HOST
        assert toast_run.is_toast_host(_window(1, *HOST)) is True
        assert toast_run.is_toast_host(_window(1, "chrome.exe", "Chrome_WidgetWin_1")) is False
        shown = _entry(*HOST)
        s12 = [
            ("1", "not_shown", _run2_a()),
            ("2", "shown_unread", _run2_a(shown)),
            ("3 cloaked", "not_shown", _run2_a(dict(shown, cloaked=2))),
            ("3 hidden", "not_shown", _run2_a(dict(shown, visible=False))),
            ("4", "not_shown", _run2_a(_entry(HOST[0], "XamlExplorerHostIslandWindow"))),
            ("5", "shown_unread", _run2_a(_entry("shellexperiencehost.EXE", HOST[1]))),
            ("6", "blind", _run2_a(shown, notification_state=4)),
            ("6 state 5", "shown_unread", _run2_a(shown, notification_state=5)),
            ("own", "not_shown", _run2_a(dict(shown, own=True))),
            ("late", "not_shown", _run2_a(dict(shown, t=limit + 0.5))),
        ]
        got = [(label, toast_run.diagnose(case)) for label, _want, case in s12]
        assert got == [(label, want) for label, want, _record in s12], got
        # case 8: `crop_choice` over a walk, top window first
        chrome = _window(11, "chrome.exe", "Chrome_WidgetWin_1", pid=700)
        host = _window(12, *HOST)
        assert toast_run.crop_choice([chrome, host], {11, 12}, {1}) == host
        assert toast_run.crop_choice([chrome], {11}, {1}) is None
        assert toast_run.crop_choice([chrome, dict(host, cloaked=2)], {11, 12}, {1}) is None
        assert toast_run.crop_choice([chrome, host], {11, 12}, {1, 900}) is None
        assert toast_run.crop_choice([chrome, host], {11}, {1}) is None
        # case 9: `_crop` refuses a window that is not the notification host's
        app, crop = _GrabCounter(), tmp_path / "crops" / "A_crop.png"
        with pytest.raises(ValueError):
            toast_run._crop(app, chrome, crop)
        assert app.grabs == [] and not crop.exists() and not crop.parent.exists(), app.grabs
        assert toast_run._crop(app, host, crop) is True
        assert app.grabs == [(0, 1000, 533, 267, 100)] and crop.is_file(), app.grabs
        # case 10: the handle file's list
        gone = _window(13, *HOST)
        assert toast_run.observer_handles([11, 13, 12], [chrome, host]) == [12]
        many = [_window(100 + i, *HOST) for i in range(toast_run.HANDLES_LIMIT + 5)]
        assert toast_run.observer_handles([w["handle"] for w in many] + [gone["handle"]],
                                          many) == [w["handle"] for w in many[5:]]
        # the host's class on a visible window of another process
        shell = _window(14, "explorer.exe", HOST[1], pid=701)
        other_app, raised = _GrabCounter(), False
        try:
            toast_run._crop(other_app, shell, tmp_path / "crops2" / "A_crop.png")
        except ValueError:
            raised = True
        got = (toast_run.is_toast_host(shell),
               toast_run.diagnose(_run2_a(_entry("explorer.exe", HOST[1]))),
               toast_run.crop_choice([shell], {14}, {1}), raised, other_app.grabs,
               (tmp_path / "crops2").exists(),
               toast_run.observer_handles([14, 12], [shell, host]))
        assert got == (False, "not_shown", None, True, [], False, [12]), got
        return
    path = tmp_path / "wpndatabase.db"
    _database(path)
    before = path.read_bytes()
    seen, real = [], toast_run.sqlite3.connect

    def connect(target, *args, **kwargs):
        seen.append((target, kwargs.get("uri")))
        return real(target, *args, **kwargs)

    monkeypatch.setattr(toast_run.sqlite3, "connect", connect)
    rows = toast_run.query_notifications(str(path), TOKEN)
    monkeypatch.undo()
    assert [(r["Order"], r["Id"], r["HandlerId"], r["PrimaryId"]) for r in rows] == [
        (1, 101, 7, "python.exe"), (2, 102, 7, "python.exe")], rows
    assert len(seen) == 1 and seen[0][1] is True, seen
    uri = seen[0][0]
    assert uri == toast_run.db_uri(str(path)), (uri, toast_run.db_uri(str(path)))
    assert uri.startswith("file:") and "mode=ro" in uri.split("?", 1)[1].split("&"), uri
    assert toast_run.query_notifications(str(path), "ffffffff") == []
    seen.clear()
    monkeypatch.setattr(toast_run.sqlite3, "connect", connect)
    counts = toast_run.notification_counts(str(path))
    monkeypatch.undo()
    assert counts == {"notifications": 4, "max_order": 4, "handlers": 2, "python_handlers": [
        {"RecordId": 7, "PrimaryId": "python.exe"}]}, counts
    assert seen == [(toast_run.db_uri(str(path)), True)], seen
    host = toast_run.host_state
    assert (host.WRITE_TRIES, host.WRITE_RETRY_S) == (8, 0.25)
    assert not hasattr(toast_run, "WRITE_TRIES") and not hasattr(toast_run, "WRITE_RETRY_S")
    calls, naps, fail, real = [], [], [2], host.os.replace

    def replace(source, target):
        calls.append((source, target))
        if len(calls) <= fail[0]:
            raise PermissionError(13, "Access is denied")
        return real(source, target)

    monkeypatch.setattr(host.os, "replace", replace)
    monkeypatch.setattr(host.time, "sleep", naps.append)
    record = tmp_path / "record.json"
    toast_run._write(str(record), {"pair": (1, 2)})
    assert json.loads(record.read_text(encoding="utf-8")) == {"pair": [1, 2]}
    assert calls == [(str(record) + ".tmp", str(record))] * 3, calls
    assert naps == [host.WRITE_RETRY_S] * 2, naps
    del calls[:], naps[:]
    fail[0] = 1000
    with pytest.raises(PermissionError):
        toast_run._write(str(record), {"pair": [3]})
    assert len(calls) == host.WRITE_TRIES and len(naps) == host.WRITE_TRIES - 1, (calls, naps)
    assert json.loads(record.read_text(encoding="utf-8")) == {"pair": [1, 2]}
    monkeypatch.undo()
    assert host.retry(lambda: 7) == 7
    tries = []
    with pytest.raises(FileNotFoundError):
        host.retry(lambda: tries.append(1) or open(str(tmp_path / "absent" / "file")))
    assert tries == [1], tries
    assert path.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["record.json", "wpndatabase.db"]
