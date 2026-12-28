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

r"""FSM-01: the frozen smoke `scripts/win/frozen_smoke.py`. Every process, registry, event-log,
Defender and DPI read is replaced; no executable starts.

Interface under test:
- `frozen_smoke.main(argv) -> int` for `--dist DIR --work DIR --out JSON`. Exit 4 when a
  Defender detection names a path under DIR; else 3 when a CodeIntegrity 3033 or 3077 event
  since the start names a path under DIR (Smart App Control block); else 1 when a step is
  FAIL; else 0. The record `{"steps": {<step>: {"result": "PASS" | "FAIL", ...}}, "exit": int}` is written to
  `--out` in every case. Steps: `version_cli`, `version_gui`, `start_quit`,
  `plugins_loaded`, `dpi_process`, `quit`, `sac`, `defender`.
- Seams (module attributes): `read_sac_state() -> int | None`; `newest_ci_record() -> int`;
  `ci_events_since(record_id) -> [{"id": int, "record_id": int, "path": str}]`;
  `run(argv, env, timeout) -> (rc, stdout, stderr)` for a process that ends;
  `start(argv, env) -> proc` (`.pid`, `.poll()`, `.wait(timeout)` raising
  `subprocess.TimeoutExpired`, `.kill()`) for `Variety.exe`; `process_awareness(pid) -> str`
  and `manifest_awareness(exe) -> str`, each one of `Unaware`, `System`, `PerMonitor`,
  `PerMonitorV2` (a manifest with no DPI entry → `Unaware`); `defender_read() ->
  {"status": "ok" | "denied", "detections": [{"resources": [str, ...]}]}`. Waits:
  `LOG_WAIT_S` (60), `EXIT_WAIT_S` (20), `POLL_S`.
- Order: SAC state and newest CodeIntegrity record; `<dist>\variety-cli.exe --version` (stdout
  `variety 0.9.2`); `<dist>\Variety.exe --version` (exit 0, stdout not read); `start` of
  `<dist>\Variety.exe --profile <work>\smoke_profile` with `QT_QPA_PLATFORM=offscreen`,
  `VARIETY_IPC_KEY_DIR=<work>\ipc`, `TEMP` and `TMP` = `<work>\tmp`; wait for the
  `headless: profile` line in `<work>\smoke_profile\variety.log` (on timeout the process is
  killed); process awareness equal to the manifest's; `Jumble loading module` lines = the
  `.py` files under `<dist>\_internal\variety\plugins\builtin`, 0 `Could not load plugin
  module` lines; `variety-cli.exe --profile <p> --quit` exit 0; `Variety.exe` exit 0 within
  `EXIT_WAIT_S`; CodeIntegrity events; Defender (denied → line `defender: unverified (access
  denied)`, exit unchanged). `<work>\smoke_profile`, `<work>\ipc` and `<work>\tmp` are
  removed after the record is written.

Desktop guard: seam `desktop_guard()` -> context manager, the real one
`tests/live/_desktop_state.py` `preserved_desktop_state()`; every `run` and `start` sits
inside it. Step `desktop`: PASS on a verified restore; `StaleSnapshot` or
`DesktopStateMismatch` on enter → exit 2, no `run` or `start`, record written;
`DesktopStateMismatch` on exit → `desktop` FAIL with the message and the restore command,
exit 5. Exit order: 4 Defender, 5 desktop, 3 SAC, 1 other.

Version and locale: the expected `--version` line and
the seeded `.version` come from the module attribute `get_version()` (imported from
`variety_lib/varietyconfig.py`), no literal; every `run` and `start` env lacks `LANGUAGE`,
`LC_ALL`, `LC_MESSAGES` and `LANG`.
"""

import contextlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from tests.live._desktop_state import DesktopStateMismatch, StaleSnapshot

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "win" / "frozen_smoke.py"
PY_FILES = ("__init__.py", "downloaders/a.py", "quotes/b.py")
LOCALE_SET = {"LANGUAGE": "de", "LC_ALL": "C", "LC_MESSAGES": "C", "LANG": "en_US.UTF-8"}


def _load():
    spec = importlib.util.spec_from_file_location("frozen_smoke_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeProc:
    pid = 4242

    def __init__(self):
        self.rc = None
        self.killed = False

    def poll(self):
        return self.rc

    def wait(self, timeout=None):
        if self.rc is None:
            raise subprocess.TimeoutExpired("Variety.exe", timeout)
        return self.rc

    def kill(self):
        self.killed = True
        self.rc = 1


class FakeHost:
    """Plays the frozen bundle, the event log, Defender and the DPI reads."""

    def __init__(self, dist):
        self.dist = dist
        self.cli_stdout = "variety 0.9.2\n"
        self.gui_rc, self.gui_stdout = 0, ""
        self.headless = True
        self.jumble = len(PY_FILES)
        self.load_errors = 0
        self.process_aw, self.manifest_aw = "Unaware", "Unaware"
        self.ci_events = []
        self.defender = {"status": "ok", "detections": []}
        self.proc = None
        self.runs, self.starts = [], []
        self.run_envs, self.profiles = [], []
        self.events = []
        self.enter_exc = self.exit_exc = None
        self.block = None

    @contextlib.contextmanager
    def desktop_guard(self):
        if self.enter_exc is not None:
            raise self.enter_exc
        self.events.append("desktop_enter")
        try:
            yield
        finally:
            self.events.append("desktop_exit")
            if self.exit_exc is not None:
                raise self.exit_exc

    def run(self, argv, env=None, timeout=None):
        if self.block is not None:
            raise self.block
        self.events.append(("run",) + tuple(argv[1:]))
        self.runs.append(list(argv))
        self.run_envs.append(dict(env or {}))
        exe = Path(argv[0]).name.lower()
        if "--version" in argv:
            return (0, self.cli_stdout, "") if exe == "variety-cli.exe" else \
                (self.gui_rc, self.gui_stdout, "")
        if "--quit" in argv and self.proc is not None and not self.proc.killed:
            self.proc.rc = 0
        return 0, "", ""

    def start(self, argv, env=None):
        self.events.append(("start",) + tuple(argv[1:]))
        self.starts.append((list(argv), dict(env or {})))
        profile = Path(argv[argv.index("--profile") + 1])
        profile.mkdir(parents=True, exist_ok=True)
        conf = profile / "variety.conf"
        version = profile / ".version"
        self.profiles.append({
            "entries": sorted(p.name for p in profile.iterdir()),
            "conf": conf.read_text(encoding="utf-8") if conf.is_file() else None,
            "version": version.read_text(encoding="utf-8") if version.is_file() else None})
        lines = []
        if self.headless:
            lines.append("INFO headless: profile %s" % profile)
        for i in range(self.jumble):
            lines.append("INFO Jumble loading module in m%d from x%d.py" % (i, i))
        for i in range(self.load_errors):
            lines.append("ERROR Could not load plugin module x%d.py" % i)
        (profile / "variety.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.proc = FakeProc()
        return self.proc


@pytest.fixture
def rig(tmp_path, monkeypatch, capsys):
    """(module, host, work, go) with go() -> (rc, record, stdout)."""
    fs = _load()
    dist = tmp_path / "dist" / "Variety"
    for rel in ("Variety.exe", "variety-cli.exe"):
        (dist / rel).parent.mkdir(parents=True, exist_ok=True)
        (dist / rel).write_bytes(b"MZ")
    builtin = dist / "_internal" / "variety" / "plugins" / "builtin"
    for rel in PY_FILES + ("quotes/quotes.txt",):
        (builtin / rel).parent.mkdir(parents=True, exist_ok=True)
        (builtin / rel).write_text("x", encoding="utf-8")
    host = FakeHost(dist)
    work = tmp_path / "work"
    out = tmp_path / "smoke.json"
    monkeypatch.setattr(fs, "read_sac_state", lambda: 1)
    monkeypatch.setattr(fs, "newest_ci_record", lambda: 563)
    monkeypatch.setattr(fs, "ci_events_since", lambda record_id: list(host.ci_events))
    monkeypatch.setattr(fs, "run", host.run)
    monkeypatch.setattr(fs, "start", host.start)
    monkeypatch.setattr(fs, "process_awareness", lambda pid: host.process_aw)
    monkeypatch.setattr(fs, "manifest_awareness", lambda exe: host.manifest_aw)
    monkeypatch.setattr(fs, "defender_read", lambda: host.defender)
    monkeypatch.setattr(fs, "desktop_guard", host.desktop_guard, raising=False)
    monkeypatch.setattr(fs, "LOG_WAIT_S", 0.3)
    monkeypatch.setattr(fs, "EXIT_WAIT_S", 0.3)
    monkeypatch.setattr(fs, "POLL_S", 0.01)

    def go():
        rc = fs.main(["--dist", str(dist), "--work", str(work), "--out", str(out)])
        record = json.loads(out.read_text(encoding="utf-8"))
        return rc, record, capsys.readouterr().out

    return fs, host, work, go


def _result(record, step):
    return record["steps"][step]["result"]


def test_fsm01_version_cli(rig, monkeypatch):
    """[version_cli] the version comes from `get_version()`
    (`variety_lib/varietyconfig.py`): with it replaced by `9.8.7`, stdout `variety 9.8.7` →
    PASS and `.version` seeded `9.8.7`; stdout `variety 0.9.2` → FAIL, exit 1."""
    fs, host, _work, go = rig
    monkeypatch.setattr(fs, "get_version", lambda: "9.8.7", raising=False)
    host.cli_stdout = "variety 9.8.7\n"
    rc, record, _out = go()
    assert rc == 0 and _result(record, "version_cli") == "PASS", record
    assert host.profiles[-1]["version"] == "9.8.7", host.profiles
    host.cli_stdout = "variety 0.9.2\n"
    rc, record, _out = go()
    assert rc == 1 and _result(record, "version_cli") == "FAIL", record
    assert record["exit"] == 1


def test_fsm01_version_gui(rig):
    """[version_gui] exit 0 required, stdout not read: junk stdout with exit 0 → PASS;
    exit 1 → FAIL."""
    _fs, host, _work, go = rig
    host.gui_stdout = "anything at all"
    rc, record, _out = go()
    assert rc == 0 and _result(record, "version_gui") == "PASS", record
    host.gui_rc = 1
    rc, record, _out = go()
    assert rc == 1 and _result(record, "version_gui") == "FAIL", record


def test_fsm01_start_quit(rig):
    """[start_quit] no `headless: profile` line within LOG_WAIT_S → FAIL, the process killed."""
    _fs, host, _work, go = rig
    host.headless = False
    rc, record, _out = go()
    assert rc == 1 and _result(record, "start_quit") == "FAIL", record
    assert host.proc is not None and host.proc.killed, "process not killed"


def test_fsm01_plugins_loaded(rig):
    """[plugins_loaded] a count other than the `.py` count → FAIL; one `Could not load plugin
    module` line with the right count → FAIL."""
    _fs, host, _work, go = rig
    host.jumble = len(PY_FILES) - 1
    rc, record, _out = go()
    assert rc == 1 and _result(record, "plugins_loaded") == "FAIL", record
    host.jumble, host.load_errors = len(PY_FILES), 1
    rc, record, _out = go()
    assert rc == 1 and _result(record, "plugins_loaded") == "FAIL", record


def test_fsm01_dpi_process(rig):
    """[dpi_process] process awareness other than the manifest's → FAIL."""
    _fs, host, _work, go = rig
    host.process_aw, host.manifest_aw = "Unaware", "PerMonitorV2"
    rc, record, _out = go()
    assert rc == 1 and _result(record, "dpi_process") == "FAIL", record


def test_fsm01_sac_block(rig):
    """[sac_block] a 3077 event naming `dist\\Variety\\_internal\\x.pyd` → exit 3, recorded."""
    _fs, host, _work, go = rig
    host.ci_events = [{"id": 3077, "record_id": 564,
                       "path": str(host.dist / "_internal" / "x.pyd")}]
    rc, record, _out = go()
    assert rc == 3 and record["exit"] == 3 and _result(record, "sac") == "FAIL", record
    # An Application Control block raises at the first `run` (WinError 4551) and leaves that
    # step's dict without a result; the step reads FAIL and the exit stays 3.
    host.block = OSError(22, "An Application Control policy has blocked this file", None, 4551)
    rc, record, out = go()
    assert rc == 3 and record["exit"] == 3, (record, out)
    assert _result(record, "version_cli") == "FAIL", record
    assert "4551" in record["error"], record
    assert "version_cli: FAIL" in out.splitlines(), out


def test_fsm01_defender_detect(rig):
    """[defender_detect] a detection naming a bundle path → exit 4."""
    _fs, host, _work, go = rig
    host.defender = {"status": "ok",
                     "detections": [{"resources": ["file:_" + str(host.dist / "Variety.exe")]}]}
    rc, record, _out = go()
    assert rc == 4 and record["exit"] == 4 and _result(record, "defender") == "FAIL", record


def test_fsm01_defender_denied(rig):
    """[defender_denied] access denied → exit 0 with the `unverified` line."""
    _fs, host, _work, go = rig
    host.defender = {"status": "denied", "detections": []}
    rc, _record, out = go()
    assert rc == 0, out
    assert "defender: unverified (access denied)" in out.splitlines(), out


def test_fsm01_cleanup(rig, monkeypatch):
    """[cleanup] a passing run: exit 0, the start env as specified, and the smoke profile, IPC
    and TEMP folders absent after the record. At the `start` call the profile holds
    `variety.conf` with `change_on_start = False`, `.firstrun` and `.version` (the
    `tests/live/_profile.py:11` profile); every `run` and `start` env has `TEMP` and `TMP` =
    `<work>\\tmp` (without `.firstrun` the engine's `first_run`,
    `variety/core/engine.py:1687-1695`, writes the Run value). With `LANGUAGE`,
    `LC_ALL`, `LC_MESSAGES` and `LANG` set in this process, no `run` or `start` env holds any of
    the four."""
    _fs, host, work, go = rig
    for name, value in LOCALE_SET.items():
        monkeypatch.setenv(name, value)
    rc, record, _out = go()
    assert rc == 0 and record["exit"] == 0, record
    assert all(s["result"] == "PASS" for s in record["steps"].values()), record
    (argv, env), = host.starts
    assert Path(argv[0]).name == "Variety.exe", argv
    assert env.get("QT_QPA_PLATFORM") == "offscreen", env
    assert Path(env["VARIETY_IPC_KEY_DIR"]) == work / "ipc", env
    (seen,) = host.profiles
    assert {"variety.conf", ".firstrun", ".version"} <= set(seen["entries"]), seen
    assert seen["conf"] is not None and any(
        ln.replace(" ", "") == "change_on_start=False" for ln in seen["conf"].splitlines()), seen
    assert host.run_envs, "no run call"
    for e in host.run_envs + [env]:
        assert e.get("TEMP") and Path(e["TEMP"]) == work / "tmp", e
        assert e.get("TMP") and Path(e["TMP"]) == work / "tmp", e
        assert not set(LOCALE_SET) & set(e), sorted(set(LOCALE_SET) & set(e))
    for name in ("smoke_profile", "ipc", "tmp"):
        assert not (work / name).exists(), name


def _proc_events(host):
    return [i for i, e in enumerate(host.events) if isinstance(e, tuple)]


def test_fsm01_desktop_guard(rig):
    """[desktop_guard] the guard is entered before the first `run` and left after
    the `--quit` run; record `desktop` PASS, exit 0."""
    _fs, host, _work, go = rig
    rc, record, _out = go()
    assert rc == 0 and record["exit"] == 0, record
    assert _result(record, "desktop") == "PASS", record
    assert host.events.count("desktop_enter") == 1, host.events
    assert host.events.count("desktop_exit") == 1, host.events
    enter, leave = host.events.index("desktop_enter"), host.events.index("desktop_exit")
    procs = _proc_events(host)
    assert procs and enter < procs[0], host.events
    quit_at = [i for i in procs if "--quit" in host.events[i]]
    assert quit_at and leave > quit_at[-1] and leave > procs[-1], host.events


def test_fsm01_desktop_refuse(rig):
    """[desktop_refuse] `StaleSnapshot` on enter → exit 2, no `run` or `start`,
    record written with `desktop` REFUSED and the message."""
    _fs, host, _work, go = rig
    host.enter_exc = StaleSnapshot("snapshot from an earlier run exists: x")
    rc, record, _out = go()
    assert rc == 2 and record["exit"] == 2, record
    assert not host.runs and not host.starts, (host.runs, host.starts)
    assert _result(record, "desktop") == "REFUSED", record
    assert "earlier run" in record["steps"]["desktop"]["message"], record


def test_fsm01_desktop_mismatch(rig):
    """[desktop_mismatch] `DesktopStateMismatch` on exit → `desktop` FAIL, exit 5;
    the record holds the message and the restore command."""
    _fs, host, _work, go = rig
    host.exit_exc = DesktopStateMismatch("read-back differs: expected 'a', found 'b'")
    rc, record, _out = go()
    assert rc == 5 and record["exit"] == 5, record
    d = record["steps"]["desktop"]
    assert d["result"] == "FAIL", record
    assert "read-back differs" in d["message"], d
    assert "restore_desktop_state.py" in d["restore_cmd"], d
