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

r"""The helpers of `scripts/win/e2e_installed.py` with installer, registry, IPC client,
window and file reads replaced. The installed build runs in its own install folder
and a temporary profile. Nothing is installed, no process starts, no registry value is read
or written.

Interface under test:
- Folders, read at call time: `install_dir()` = `%LOCALAPPDATA%\Programs\VarietyE2E`;
  `start_menu_dir()` = `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Variety`;
  `default_profile()` = `%APPDATA%\variety` (`variety/platform/windows/folders.py:119`).
  Module globals `TEMP_ROOT` (default `<temp>\variety-e2e`, `--temp-root`) and `LOG_ROOT`
  (default `<clone>\build\e2e`, `--log-root`), read at call time by `guard` and `paths`.
  `RUN_KEY` (HKCU Run); `UNINSTALL_KEY` =
  `Software\Microsoft\Windows\CurrentVersion\Uninstall\` + `build.APP_ID` + `_is1` (the key
  Inno Setup writes for that AppId). `CLIENT_TIMEOUT_S` 30.
- Seams: `reg_key_exists(sub) -> bool` and `reg_values(sub) -> {name: (value, type)}` (HKCU);
  `run(argv, env, timeout)` → an object with `returncode`, `stdout`, `stderr` (raises
  `subprocess.TimeoutExpired`); `desktop_guard()` → context manager, the real one
  `preserved_desktop_state()`; `write_source_name(path, name)` (pyexiv2 in the script's process).
- `paths(run_id)` → `{"profile": TEMP_ROOT/<run_id>/e2e_profile, "work": TEMP_ROOT/<run_id>/
  e2e_work, "p2": <work>/p2, "p3": <work>/p3, "log": LOG_ROOT/<run_id>}`.
- `child_env(work, base=None)`: an allow-list copy of `base` (default `os.environ`). The copy
  holds only the names of `BASE_ENV_VARS` (compared upper-case) present in `base`, plus
  `TEMP` and `TMP` = `<work>\tmp` and `VARIETY_IPC_KEY_DIR` = `<work>\ipc`. No locale
  variable (`LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`), no `TEST_ENV_VARS` =
  (`QT_QPA_PLATFORM`, `VARIETY_PLATFORM`), the fake-platform variables of
  `tests/conftest.py`, and no harness variable (`PIP_NO_INDEX`, `VARIETY_TEST_LIFT`,
  `tests/_harness/plugin.py:120`, `:242`) reaches the installed exe; a check that needs one
  sets it explicitly.
- `e2t_finish(process, profile, work, run_id) -> (entries, kept)`: the E2T-01
  end: I-01 `stop` when `process` is not None, `<profile>\variety.log` copied to
  `LOG_ROOT\<run_id>\e2t_variety.log` (`kept`, None when absent), E-11, E-12..E-15, E-16.
- `install_argv(installer, work)` (E-02), `uninstall_argv(work)` (E-11),
  `client_argv(profile, *args)` = `[<install>\variety-cli.exe, --profile, <p>, *args]`;
  `client(profile, work, *args) -> (rc, stdout, stderr)` through `run` with `child_env(work)`
  and `CLIENT_TIMEOUT_S`.
- `guard(install, profile, work, argv) -> str | None`: a refusal text when `install`
  is not `install_dir()`, `profile` or `work` is not inside `TEMP_ROOT` (path components, not
  a string prefix), an `argv` item names `%LOCALAPPDATA%\Programs\Variety` or
  `default_profile()` (case ignored), `install_dir()` exists (E-01),
  `UNINSTALL_KEY` exists, `start_menu_dir()` exists, or a `Variety*` value exists under
  `RUN_KEY`; else None.
- `main(argv)` refuses with exit 2 and a `refused:` line before `desktop_guard` and before any
  `run` call; it creates nothing before `desktop_guard` is entered.
- `seed_profile(profile, *, firstrun=True)`: `variety.conf` from
  `tests/live/fixtures/live_variety.conf` with `quotes_enabled = True` and
  `quotes_disabled_sources` = every name of `quote_source_names()` but `Local text files`,
  joined by `|` (no key twice), a `[sources]` section with one enabled folder source at
  `<profile>\images`; `images\wp_a.jpg`, `wp_b.jpg` (copies of `tests/fixtures/`) and
  `wp_c.jpg` (a copy of `wp_a.jpg`; `write_source_name(<wp_c>, SOURCE_NAME)`); `.firstrun`
  when `firstrun`; `.version` = `varietyconfig.get_version()`; `internet_enabled = False`
  (the run makes no network request).
- `network_lines(lines) -> [str]`: each log line holding `server_options_thread()`
  or a URL, less the `load()`, `_walk_modules()` and `log_options()` lines; `main` records
  them per log in the record (`network_lines`) and appends a `NET` FAIL entry when any.
  `quote_source_names()` reads the `"name"` of each `get_info` under
  `variety/plugins/builtin/quotes/*.py` at run time.
- `I_CHECKS`: 25 dicts in option order with `id`
  `I-01`..`I-25`, `dest` (an option dest of `VarietyOptionParser`, `args` for the free
  arguments), `args` (a list; `{profile}` is formatted at run time), `irreversible` (True for
  `trash` only), `observable` (text). The engine writes no log line of its
  own for I-11..I-14, I-19..I-22 (`variety/core/commands.py:338-348`, `:624-635`,
  `variety/core/engine.py:1969-1979`, `:2024-2026`); the observables are the conf value
  `options.write()` leaves (`change_enabled` for I-11..I-13, `quotes_change_enabled` for
  I-22) and the `Calling do_set_wp` line (`variety/core/engine.py:1135`) after the
  `Received command` line (`variety/core/commands.py:383`) for I-14, I-19..I-21.
- `wait_log_line(read_log, after, pattern, *, quiet_s=1.5, limit_s=5, now, sleep)` -> (verdict,
  found) (log window rule): `read_log()` returns the log lines so far; first waits
  until `quiet_s` pass with no new line holding `pattern`; then calls `after()` (the client
  call, `(rc, stdout, stderr)`); a non-zero rc → `FAIL`, `exit <rc>`; else `PASS` when a line
  holding `pattern` follows the first `Received command` line written after the call, within
  `limit_s` of the call; else `FAIL` at `limit_s`. A `pattern` line written after the call
  and before its `Received command` line does not count (the throttle's trailing call).
- `run_ipc(profile, work, client, *, read_log=None, now=time.monotonic, sleep=time.sleep,
  windows=None, ...) -> [entry]`: the I-checks in run order (I-02..I-25, then I-01);
  `client(args) -> (rc, stdout, stderr)` or raises `subprocess.TimeoutExpired`; I-04 is never
  sent and reads `SKIPPED`; a client call that exits non-zero or times out makes the check
  `FAIL`, `found` naming `exit <rc>` or `timeout`, before any observable is read. I-14,
  I-19..I-21 go through `wait_log_line`; `read_log` defaults to the lines of
  `<profile>\variety.log`; `windows(pid)` returns the visible top-level windows.
- `check_run_value(profile, install) -> entry` (E-07): PASS when the value named
  `autostart.value_name(profile, default_profile())` is REG_SZ
  `"<install>\Variety.exe" --profile "<profile>"` and no value named `Variety` exists.
- `observe_rotation(read, *, now=time.monotonic, sleep=time.sleep, limit_s=150, poll_s=5)`
  → entry E-06: PASS when `read()` changes twice before `limit_s`.
- `residue_checks()` → entries E-12 (Run key), E-13 (install folder), E-14
  (`UNINSTALL_KEY`), E-15 (`start_menu_dir()`).
- `entry(id, command, observable, expected, found, verdict)` → dict of those six keys;
  `verdict` one of `PASS`, `FAIL`, `SKIPPED` (else `ValueError`).
  `write_record(path, entries)` writes `{"checks": [...]}` as JSON. `exit_code(entries)`:
  0 when every verdict is `PASS` or `SKIPPED`, else 1.
"""

import contextlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import winreg
from pathlib import Path
from types import SimpleNamespace

import pytest
from configobj import ConfigObj

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "win" / "e2e_installed.py"
FIXTURES = CLONE / "tests" / "fixtures"
QUOTES = CLONE / "variety" / "plugins" / "builtin" / "quotes"
LOCALE_VARS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
OPTION_DESTS = ["quit", "args", "set_options", "trash", "favorite", "movefavorite",
                "set_wallpaper", "fast_forward", "next", "previous", "pause", "resume",
                "toggle_pause", "toggle_no_effects", "history", "downloads", "selector",
                "preferences", "quotes_fast_forward", "quotes_next", "quotes_previous",
                "quotes_toggle_pause", "quotes_save_favorite", "show_meta", "show_current"]


def _load():
    spec = importlib.util.spec_from_file_location("e2e_installed_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _plugin_quote_names():
    names = set()
    for f in QUOTES.glob("*.py"):
        names.update(re.findall(r'"name":\s*"([^"]+)"', f.read_text(encoding="utf-8")))
    return names


class FakeHost:
    """HKCU keys and values for the two registry seams; `run` records every call."""

    def __init__(self):
        self.keys, self.values, self.calls = set(), {}, []
        self.rc, self.timeout = 0, False

    def reg_key_exists(self, sub):
        return sub in self.keys

    def reg_values(self, sub):
        return dict(self.values.get(sub, {}))

    def run(self, argv, env, timeout):
        self.calls.append({"argv": list(argv), "env": dict(env), "timeout": timeout})
        if self.timeout:
            raise subprocess.TimeoutExpired(argv, timeout)
        return SimpleNamespace(returncode=self.rc, stdout="", stderr="")


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    e2e = _load()
    host = FakeHost()
    monkeypatch.setattr(e2e, "reg_key_exists", host.reg_key_exists)
    monkeypatch.setattr(e2e, "reg_values", host.reg_values)
    monkeypatch.setattr(e2e, "run", host.run)
    monkeypatch.setattr(e2e, "write_source_name", lambda path, name: None)
    prof = e2e.TEMP_ROOT / "R99" / "e2e_profile"
    work = e2e.TEMP_ROOT / "R99" / "e2e_work"
    return SimpleNamespace(e2e=e2e, host=host, tmp=tmp_path, prof=prof, work=work)


def test_install_cmd(rig, monkeypatch):
    """[install_cmd] E-02 and E-11 argv (no `/CURRENTUSER`), `TEMP`/`TMP` under work;
    each `variety-cli.exe` call carries `VARIETY_IPC_KEY_DIR` and no locale variable, with the
    30 s timeout."""
    e2e, work = rig.e2e, rig.work
    installer = rig.tmp / "VarietySetup-9.8.7.exe"
    assert e2e.install_argv(installer, work) == [
        str(installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/DIR=%s" % e2e.install_dir(),
        "/LOG=%s" % (work / "install.log")]
    assert e2e.uninstall_argv(work) == [
        str(e2e.install_dir() / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES",
        "/LOG=%s" % (work / "uninstall.log")]
    for name in LOCALE_VARS:
        monkeypatch.setenv(name, "en_US.UTF-8")
    env = e2e.child_env(work)
    assert env["TEMP"] == env["TMP"] == str(work / "tmp")
    assert env["VARIETY_IPC_KEY_DIR"] == str(work / "ipc")
    assert not [n for n in LOCALE_VARS if n in env]
    assert e2e.client_argv(rig.prof, "--get") == [
        str(e2e.install_dir() / "variety-cli.exe"), "--profile", str(rig.prof), "--get"]
    e2e.client(rig.prof, work, "--get")
    e2e.client(rig.prof, work, "--next")
    assert len(rig.host.calls) == 2
    for call in rig.host.calls:
        assert call["argv"][0] == str(e2e.install_dir() / "variety-cli.exe")
        assert call["env"]["VARIETY_IPC_KEY_DIR"] == str(work / "ipc")
        assert not [n for n in LOCALE_VARS if n in call["env"]]
        assert call["timeout"] == e2e.CLIENT_TIMEOUT_S == 30


def test_child_env_test_vars(rig, monkeypatch):
    """[child_env_test_vars] the variables `tests/conftest.py` sets for the
    fake platform (`VARIETY_PLATFORM`, `QT_QPA_PLATFORM`) never reach an installed exe. Under
    pytest `os.environ` holds `VARIETY_PLATFORM=fake` (`tests/conftest.py:28`); `child_env`,
    the `--get` client call and the `Variety.exe` start (`_popen`) carry neither variable."""
    e2e, work = rig.e2e, rig.work
    fake_vars = ("QT_QPA_PLATFORM", "VARIETY_PLATFORM")
    assert os.environ.get("VARIETY_PLATFORM") == "fake"
    e2e.client(rig.prof, work, "--get")
    assert rig.host.calls[-1]["env"].get("VARIETY_PLATFORM") is None
    for env in (e2e.child_env(work),
                e2e.child_env(work, {"VARIETY_PLATFORM": "fake", "qt_qpa_platform": "offscreen",
                                     "PATH": "x"})):
        assert not [n for n in env if n.upper() in fake_vars]
        assert env["VARIETY_IPC_KEY_DIR"] == str(work / "ipc")
    assert e2e.TEST_ENV_VARS == fake_vars
    started = []

    def fake_popen(argv, **kw):
        started.append(kw["env"])
        return SimpleNamespace(poll=lambda: None)

    monkeypatch.setattr(e2e.subprocess, "Popen", fake_popen)
    e2e._popen([e2e.install_dir() / "Variety.exe", "--profile", rig.prof], work)
    assert len(started) == 1
    assert not [n for n in started[0] if n.upper() in e2e.TEST_ENV_VARS]


BASE_ENV_VARS = (
    "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATH", "PATHEXT", "OS",
    "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "COMPUTERNAME", "USERNAME", "USERDOMAIN",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
    "ALLUSERSPROFILE", "PUBLIC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "PSMODULEPATH")
CHILD_SET = ("TEMP", "TMP", "VARIETY_IPC_KEY_DIR")


def test_child_env_allow(rig):
    """[child_env_allow] `child_env` keeps only the names of `BASE_ENV_VARS` (compared
    upper-case) present in the base, then sets `TEMP`, `TMP`, `VARIETY_IPC_KEY_DIR`. A base
    with `PATH`, `SystemRoot`, `PYTHONPATH`, `VIRTUAL_ENV`, `PIP_NO_INDEX`, `VARIETY_PLATFORM`,
    `LANG`, `FOO_E2E` gives only `PATH`, `SystemRoot` and the three set names; the `--get`
    client call under pytest carries no name outside the list."""
    e2e, work = rig.e2e, rig.work
    assert e2e.BASE_ENV_VARS == BASE_ENV_VARS
    base = {"PATH": "p", "SystemRoot": r"C:\Windows", "PYTHONPATH": "x", "VIRTUAL_ENV": "v",
            "PIP_NO_INDEX": "1", "VARIETY_PLATFORM": "fake", "LANG": "en_US", "FOO_E2E": "f"}
    env = e2e.child_env(work, base)
    assert set(env) == {"PATH", "SystemRoot"} | set(CHILD_SET), env
    assert env["PATH"] == "p" and env["SystemRoot"] == r"C:\Windows"
    assert env["TEMP"] == env["TMP"] == str(work / "tmp")
    assert env["VARIETY_IPC_KEY_DIR"] == str(work / "ipc")
    assert os.environ.get("PIP_NO_INDEX") == "1"
    e2e.client(rig.prof, work, "--get")
    names = {n.upper() for n in rig.host.calls[-1]["env"]}
    assert names - set(BASE_ENV_VARS) - set(CHILD_SET) == set(), names


def test_e2t_finish(rig, monkeypatch):
    """[e2t_finish] `e2t_finish(process, profile, work, run_id)` stops the
    started process (none → no stop), copies `<profile>\\variety.log` to
    `LOG_ROOT\\<run_id>\\e2t_variety.log` before uninstall and cleanup, then uninstalls, reads
    E-12..E-15 and cleans up; returns `(entries, kept)`, `kept` the copy path or None when the
    profile holds no log."""
    e2e = rig.e2e
    logs, prof, work = rig.tmp / "logs", rig.tmp / "prof", rig.tmp / "work"
    monkeypatch.setattr(e2e, "LOG_ROOT", logs)
    order = []

    def mark(cid):
        return e2e.entry(cid, "-", "-", "-", "-", "PASS")

    def fake_cleanup(run_id):
        order.append(("cleanup", (logs / run_id / "e2t_variety.log").is_file()))
        shutil.rmtree(prof, ignore_errors=True)
        return mark("E-16")

    monkeypatch.setattr(e2e, "stop", lambda p, pr, w: order.append("stop") or mark("I-01"))
    monkeypatch.setattr(e2e, "uninstall", lambda w: order.append("uninstall") or mark("E-11"))
    monkeypatch.setattr(e2e, "residue_checks", lambda: order.append("residue") or [mark("E-12")])
    monkeypatch.setattr(e2e, "cleanup", fake_cleanup)
    prof.mkdir(parents=True)
    (prof / "variety.log").write_text("line 1\nheadless: profile\n", encoding="utf-8")
    entries, kept = e2e.e2t_finish(object(), prof, work, "R99")
    assert order == ["stop", "uninstall", "residue", ("cleanup", True)]
    assert [x["id"] for x in entries] == ["I-01", "E-11", "E-12", "E-16"]
    assert kept == logs / "R99" / "e2t_variety.log"
    assert kept.read_text(encoding="utf-8") == "line 1\nheadless: profile\n"
    order.clear()
    entries, kept = e2e.e2t_finish(None, prof, work, "R98")
    assert order == ["uninstall", "residue", ("cleanup", False)]
    assert kept is None


def test_e2t_timeout():
    """[e2t_timeout] E2T-01 carries its own `@pytest.mark.timeout(300)`, so
    the `pytest.ini` 60 s thread timeout cannot end it before the uninstall and the desktop
    restore."""
    spec = importlib.util.spec_from_file_location(
        "e2t_under_test", CLONE / "tests" / "live" / "test_e2e_installed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    marks = [m for m in getattr(module.test_e2e_trash_installed, "pytestmark", [])
             if m.name == "timeout"]
    assert [m.args for m in marks] == [(300,)]


def test_refuse_dir(rig):
    """[refuse_dir] an install folder other than `%LOCALAPPDATA%\\Programs\\VarietyE2E`
    is refused; that folder passes."""
    e2e = rig.e2e
    assert e2e.install_dir() == rig.tmp / "local" / "Programs" / "VarietyE2E"
    assert e2e.guard(e2e.install_dir(), rig.prof, rig.work, []) is None
    for bad in (rig.tmp / "local" / "Programs" / "Variety", rig.tmp / "elsewhere"):
        reason = e2e.guard(bad, rig.prof, rig.work, [])
        assert reason and "install" in reason.lower(), (bad, reason)


def test_refuse_profile(rig):
    """[refuse_profile] a profile or work folder outside `TEMP_ROOT` is refused, including a
    sibling folder whose name only starts with the name of `TEMP_ROOT` and a folder under
    `LOG_ROOT`; `paths` puts the log folder under `LOG_ROOT`."""
    e2e = rig.e2e
    outside = [Path.home() / "e2e_outside" / "p",
               Path(str(e2e.TEMP_ROOT) + "_x") / "R99" / "e2e_profile",
               e2e.LOG_ROOT / "R99" / "e2e_profile"]
    for bad in outside:
        assert e2e.guard(e2e.install_dir(), bad, rig.work, []), bad
        assert e2e.guard(e2e.install_dir(), rig.prof, bad, []), bad
    assert e2e.paths("R99")["profile"] == rig.prof
    assert e2e.paths("R99")["work"] == rig.work
    assert e2e.paths("R99")["log"] == e2e.LOG_ROOT / "R99"


def _stop_at_guard(monkeypatch, e2e):
    """Replace `desktop_guard` with one that records its entry and raises `Stop`."""
    entered = []

    class Stop(Exception):
        pass

    def guard_cm():
        entered.append(1)
        raise Stop()

    monkeypatch.setattr(e2e, "desktop_guard", guard_cm)
    return Stop, entered


def _installer(rig):
    installer = rig.tmp / "VarietySetup-9.8.7.exe"
    installer.write_bytes(b"MZ")
    return installer


def test_run_id(rig, monkeypatch):
    """[run_id] `main` takes `--run-id`, required; the run record holds the id under the key
    `run_id`."""
    e2e = rig.e2e
    monkeypatch.setattr(e2e, "TEMP_ROOT", rig.tmp / "temp_root")
    monkeypatch.setattr(e2e, "LOG_ROOT", rig.tmp / "log_root")
    installer = _installer(rig)
    Stop, entered = _stop_at_guard(monkeypatch, e2e)
    with pytest.raises(Stop):
        e2e.main(["--installer", str(installer), "--run-id", "R1"])
    assert entered == [1]
    with pytest.raises(SystemExit) as e:
        e2e.main(["--installer", str(installer)])
    assert e.value.code == 2
    record = {}
    smoke = SimpleNamespace(read_sac_state=lambda: 0, newest_ci_record=lambda: None,
                            ci_events_since=lambda ci0: [])
    monkeypatch.setattr(e2e, "desktop_guard", contextlib.nullcontext)
    monkeypatch.setattr(e2e, "_frozen_smoke", lambda: smoke)
    monkeypatch.setattr(e2e, "end_installed_processes", lambda: [])
    monkeypatch.setattr(e2e, "residue_checks", lambda: [])
    monkeypatch.setattr(e2e, "cleanup", lambda run_id: e2e.entry(
        "E-16", "cleanup", "folders", "absent", "absent", "PASS"))
    monkeypatch.setattr(e2e, "write_record", lambda path, entries, **extra: record.update(extra))
    assert e2e.main(["--installer", str(installer), "--run-id", "R1", "--uninstall-only"]) == 0
    assert record["run_id"] == "R1"


def test_roots(rig, monkeypatch):
    """[roots] module defaults: `TEMP_ROOT` is `variety-e2e` in the system temp folder and
    `LOG_ROOT` is `build/e2e` in the clone (ignored by git); without `--temp-root` and
    `--log-root` `main` keeps the module values; with them `paths` and `ac8_folder` use the
    given folders."""
    fresh = _load()
    assert fresh.TEMP_ROOT == Path(tempfile.gettempdir()) / "variety-e2e"
    assert fresh.LOG_ROOT == CLONE / "build" / "e2e"
    e2e = rig.e2e
    installer = _installer(rig)
    kept_temp, kept_log = rig.tmp / "kept_temp", rig.tmp / "kept_log"
    monkeypatch.setattr(e2e, "TEMP_ROOT", kept_temp)
    monkeypatch.setattr(e2e, "LOG_ROOT", kept_log)
    Stop, entered = _stop_at_guard(monkeypatch, e2e)
    with pytest.raises(Stop):
        e2e.main(["--installer", str(installer), "--run-id", "R1"])
    assert (Path(e2e.TEMP_ROOT), Path(e2e.LOG_ROOT)) == (kept_temp, kept_log)
    temp_root, log_root = rig.tmp / "temp_root", rig.tmp / "log_root"
    with pytest.raises(Stop):
        e2e.main(["--installer", str(installer), "--run-id", "R1", "--temp-root", str(temp_root),
                  "--log-root", str(log_root)])
    assert entered == [1, 1]
    assert e2e.paths("R1")["profile"] == temp_root / "R1" / "e2e_profile"
    assert e2e.paths("R1")["work"] == temp_root / "R1" / "e2e_work"
    assert e2e.paths("R1")["log"] == log_root / "R1"
    assert e2e.ac8_folder("R1") == log_root / "R1" / "ac8_downloaded"


def test_temp_root_refuse(rig, monkeypatch, capsys):
    """[temp_root_refuse] with `--temp-root T`, a run id that puts the profile and work
    folders in the sibling `T_x` (name prefix only) or outside `T` → exit 2 with a `refused:`
    line before `desktop_guard`; a run id inside `T` passes the guard."""
    e2e = rig.e2e
    installer = _installer(rig)
    temp_root = rig.tmp / "temp_root"
    Stop, entered = _stop_at_guard(monkeypatch, e2e)
    for run_id in ("..\\temp_root_x\\R1", "..\\..\\outside\\R1"):
        capsys.readouterr()
        rc = e2e.main(["--installer", str(installer), "--run-id", run_id,
                       "--temp-root", str(temp_root)])
        out = capsys.readouterr().out
        assert rc == 2, (run_id, out)
        assert out.startswith("refused:"), (run_id, out)
        assert entered == [], run_id
    with pytest.raises(Stop):
        e2e.main(["--installer", str(installer), "--run-id", "R1", "--temp-root", str(temp_root)])
    assert entered == [1]
    assert not temp_root.exists()


def test_real_paths(rig):
    """[real_paths] an argument naming `%LOCALAPPDATA%\\Programs\\Variety` or the default
    profile (`%APPDATA%\\variety`), in any case, is refused; the test install folder is not."""
    e2e = rig.e2e
    real_install = rig.tmp / "local" / "Programs" / "Variety"
    assert e2e.default_profile() == rig.tmp / "roaming" / "variety"
    assert e2e.install_dir() != real_install
    for arg in (str(real_install), str(real_install).upper(), str(e2e.default_profile()),
                "--profile=%s" % str(e2e.default_profile()).lower()):
        assert e2e.guard(e2e.install_dir(), rig.prof, rig.work, ["--x", arg]), arg
    assert e2e.guard(e2e.install_dir(), rig.prof, rig.work, [str(e2e.install_dir())]) is None


def test_refuse_existing(rig, monkeypatch):
    """[refuse_existing] a present uninstall key of `build.APP_ID`, Start menu folder `Variety`,
    `Variety*` Run value or install folder `install_dir()` → `main` exits 2 with
    `refused:` before `desktop_guard` and before any `run` call; a clean host passes the
    guard (control: `desktop_guard` is entered)."""
    e2e, host = rig.e2e, rig.host
    spec = importlib.util.spec_from_file_location(
        "build_for_e2e", CLONE / "packaging" / "windows" / "build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    assert e2e.UNINSTALL_KEY.endswith("\\" + build.APP_ID + "_is1")
    monkeypatch.setattr(e2e, "TEMP_ROOT", rig.tmp / "temp_root")
    installer = _installer(rig)
    Stop, entered = _stop_at_guard(monkeypatch, e2e)
    argv = ["--installer", str(installer), "--run-id", "R99"]
    with pytest.raises(Stop):
        e2e.main(argv)
    assert entered == [1]
    plants = [lambda: host.keys.add(e2e.UNINSTALL_KEY),
              lambda: e2e.start_menu_dir().mkdir(parents=True),
              lambda: host.values.setdefault(e2e.RUN_KEY, {}).update(
                  {"Variety-0123456789abcdef": ('"x"', winreg.REG_SZ)}),
              lambda: e2e.install_dir().mkdir(parents=True)]
    for plant in plants:
        host.keys.clear()
        host.values.clear()
        shutil.rmtree(rig.tmp / "roaming", ignore_errors=True)
        shutil.rmtree(rig.tmp / "local", ignore_errors=True)
        plant()
        entered.clear()
        host.calls.clear()
        assert e2e.main(argv) == 2
        assert entered == [] and host.calls == []
        assert not (rig.tmp / "temp_root").exists()


def test_profile_seed(rig):
    """[profile_seed] conf with no key twice, quotes on, `quotes_disabled_sources` = every
    quote source name but `Local text files`, one enabled folder source at `images`,
    three fixture images with the `sourceName` written on `wp_c.jpg`, `.firstrun`, `.version`;
    the E-17 profile has no `.firstrun`."""
    from variety_lib import varietyconfig

    e2e = rig.e2e
    written = []
    e2e.write_source_name = lambda path, name: written.append((Path(path).name, name))
    names = _plugin_quote_names()
    assert "Local text files" in names and len(names) == 6
    assert set(e2e.quote_source_names()) == names
    prof = e2e.seed_profile(rig.tmp / "p")
    cfg = ConfigObj(str(prof / "variety.conf"), encoding="utf8", raise_errors=True)
    assert cfg["quotes_enabled"] == "True"
    assert set(cfg["quotes_disabled_sources"].split("|")) == names - {"Local text files"}
    assert cfg["change_on_start"] == "False"
    # No network from the seeded profile (`server_options_thread` returns when
    # `internet_enabled` is off, `variety/core/engine.py:946`).
    assert cfg["internet_enabled"] == "False"
    sources = [v.split("|") for v in cfg["sources"].values()]
    enabled = [s for s in sources if s[0] == "True"]
    assert enabled == [["True", "folder", str(prof / "images")]]
    assert sorted(p.name for p in (prof / "images").iterdir()) == [
        "wp_a.jpg", "wp_b.jpg", "wp_c.jpg"]
    assert (prof / "images" / "wp_c.jpg").read_bytes() == (FIXTURES / "wp_a.jpg").read_bytes()
    assert (prof / "images" / "wp_b.jpg").read_bytes() == (FIXTURES / "wp_b.jpg").read_bytes()
    assert written == [("wp_c.jpg", e2e.SOURCE_NAME)]
    assert (prof / ".firstrun").is_file()
    assert (prof / ".version").read_text(encoding="utf-8") == varietyconfig.get_version()
    p3 = e2e.seed_profile(rig.tmp / "p3", firstrun=False)
    assert not (p3 / ".firstrun").exists() and (p3 / "variety.conf").is_file()
    cfg3 = ConfigObj(str(p3 / "variety.conf"), encoding="utf8", raise_errors=True)
    assert cfg3["internet_enabled"] == "False"


def test_run_value(rig):
    """[run_value] E-07 passes on `Variety-<profile id>` =
    `"<install_dir()>\\Variety.exe" --profile "<p>"` REG_SZ, and fails on a value named
    `Variety`, on REG_EXPAND_SZ, and when a `Variety` value sits beside the right one."""
    from variety.platform.windows import autostart

    e2e = rig.e2e
    inst = e2e.install_dir()
    name = autostart.value_name(rig.prof, e2e.default_profile())
    assert name.startswith("Variety-")
    data = '"%s" --profile "%s"' % (inst / "Variety.exe", rig.prof)
    cases = [({name: (data, winreg.REG_SZ)}, "PASS"),
             ({"Variety": (data, winreg.REG_SZ)}, "FAIL"),
             ({name: (data, winreg.REG_EXPAND_SZ)}, "FAIL"),
             ({name: (data, winreg.REG_SZ), "Variety": (data, winreg.REG_SZ)}, "FAIL"),
             ({}, "FAIL")]
    for values, want in cases:
        rig.host.values = {e2e.RUN_KEY: values}
        found = e2e.check_run_value(rig.prof, inst)
        assert found["id"] == "E-07" and found["verdict"] == want, (values, found)


def test_checks_25(rig):
    """[checks_25] 25 I-checks in option order whose dests are the 24 option dests of
    `VarietyOptionParser` less the startup flags, plus the free arguments; `trash` alone
    irreversible; each check's args set its dest; observables are conf values or log lines the
    engine writes."""
    from variety.VarietyOptionParser import parse_options

    checks = rig.e2e.I_CHECKS
    options, _args = parse_options([])
    dests = set(vars(options)) - {"profile", "verbose"}
    assert len(dests) == 24
    assert len(checks) == 25
    assert [c["id"] for c in checks] == ["I-%02d" % i for i in range(1, 26)]
    assert [c["dest"] for c in checks] == OPTION_DESTS
    assert set(OPTION_DESTS) == dests | {"args"}
    assert [c["id"] for c in checks if c["irreversible"]] == ["I-04"]
    for c in checks:
        args = [a.format(profile="P") for a in c["args"]]
        assert c["observable"], c["id"]
        if c["dest"] == "args":
            assert args and not args[0].startswith("-"), c
            continue
        parsed, _ = parse_options(["--profile", "P"] + args)
        assert getattr(parsed, c["dest"]), c
    obs = {c["id"]: c["observable"] for c in checks}
    for cid in ("I-11", "I-12", "I-13"):
        assert "change_enabled" in obs[cid] and "quotes_change_enabled" not in obs[cid], cid
    assert "quotes_change_enabled" in obs["I-22"]
    for cid in ("I-14", "I-19", "I-20", "I-21"):
        assert "do_set_wp" in obs[cid], cid


def test_log_window(rig):
    """[log_window] `wait_log_line` on a fake log and clock: a `Calling do_set_wp`
    line after the call but before its `Received command` line does not count; a line during
    the quiet wait delays the send; a line after the `Received command` line inside 5 s →
    PASS; none → FAIL at 5 s; a client exit 2 → FAIL `exit 2`. `run_ipc` sends each of I-14,
    I-19..I-21 only after the check before it returned, and credits a line to its own call."""
    e2e = rig.e2e
    pat = "Calling do_set_wp"

    def scenario(before, after_send, rc=0):
        clock = {"t": 0.0}
        log = list(before)
        sent = []

        def read_log():
            return [ln for t, ln in sorted(log, key=lambda x: x[0]) if t <= clock["t"]]

        def send():
            sent.append(clock["t"])
            log.extend((clock["t"] + dt, ln) for dt, ln in after_send)
            return rc, "", ""

        def sleep(s):
            clock["t"] += s

        verdict, found = e2e.wait_log_line(read_log, send, pat,
                                           now=lambda: clock["t"], sleep=sleep)
        return verdict, found, sent, clock["t"]

    recv = "INFO: t: process_command() 'Received command: [\"--quotes-next\"]'"
    wp = "INFO: t: do_set_wp() 'Calling do_set_wp with x.jpg, time: 1'"
    verdict, _f, sent, t = scenario([], [(0.05, wp), (0.2, recv)])
    assert verdict == "FAIL" and t - sent[0] >= 5
    verdict, _f, sent, t = scenario([(0.0, wp), (1.0, wp)], [(0.1, recv), (0.4, wp)])
    assert verdict == "PASS" and sent[0] >= 2.5
    verdict, _f, sent, t = scenario([], [(0.1, recv), (1.2, wp)])
    assert verdict == "PASS" and sent[0] >= 1.5 and t - sent[0] < 5
    verdict, _f, sent, t = scenario([], [(0.1, recv)])
    assert verdict == "FAIL" and t - sent[0] >= 5
    verdict, found, sent, t = scenario([], [(0.1, recv), (0.3, wp)], rc=2)
    assert verdict == "FAIL" and "exit 2" in found

    clock = {"t": 0.0}
    log, calls = [], []
    writes = {"--quotes-next"}

    def read_log():
        return [ln for t, ln in log if t <= clock["t"]]

    def sleep(s):
        clock["t"] += s

    def client(args):
        calls.append((clock["t"], list(args)))
        log.append((clock["t"], "INFO: t: process_command() 'Received command: %s'" % args))
        if writes.intersection(args):
            log.append((clock["t"] + 0.3, wp))
        return 0, "", ""

    prof = e2e.seed_profile(rig.tmp / "p")
    entries = e2e.run_ipc(prof, rig.tmp / "w", client, read_log=read_log,
                          now=lambda: clock["t"], sleep=sleep, windows=lambda pid: [])
    got = {x["id"]: x["verdict"] for x in entries}
    assert got["I-20"] == "PASS"
    assert [got[c] for c in ("I-14", "I-19", "I-21")] == ["FAIL"] * 3
    flags = {"I-14": "--toggle-no-effects", "I-19": "--quotes-fast-forward",
             "I-20": "--quotes-next", "I-21": "--quotes-previous"}
    times = {cid: [t for t, a in calls if flag in a] for cid, flag in flags.items()}
    assert all(len(v) == 1 for v in times.values()), times
    assert times["I-20"][0] - times["I-19"][0] >= 5, times
    assert times["I-21"][0] - times["I-20"][0] >= 0.3 + 1.5, times


def test_i02_pause(rig):
    """[i02_pause] I-02 sends `--pause` before its `--set`, and
    `--resume` after its last `--get`, before I-03's `--set-option change_interval 60`; with
    the `--set` call erroring, `--resume` is still sent before I-03."""
    e2e = rig.e2e
    prof = e2e.seed_profile(rig.tmp / "p")
    target = str(prof / "images" / "wp_c.jpg")
    setup = str(prof / "images" / "wp_a.jpg")

    def run(set_rc):
        clock = {"t": 0.0}
        log, calls, cur = [], [], {"wp": ""}

        def sleep(s):
            clock["t"] += s

        def client(args):
            calls.append(list(args))
            if args[0] == "--set":
                if set_rc:
                    return set_rc, "", "set failed"
                cur["wp"] = args[1]
            elif args == [target]:
                log.append("INFO: t: f() 'Adding fetched file %s'" % target)
            elif args == ["--next"]:
                cur["wp"] = target
            elif args == ["--get"]:
                return 0, cur["wp"] + "\n", ""
            return 0, "", ""

        e2e.run_ipc(prof, rig.tmp / "w", client, read_log=lambda: list(log),
                    now=lambda: clock["t"], sleep=sleep, windows=lambda pid: [])
        end = calls.index(["--set-option", "change_interval", "60"])
        return calls[:end]

    seq = run(0)
    assert seq[0] == ["--pause"] and seq[1] == ["--set", setup], seq
    assert seq[-1] == ["--resume"] and seq[-2] == ["--get"], seq
    assert [c for c in seq[2:-1] if c != ["--get"]] == [[target], ["--next"]], seq
    assert seq[2] == ["--get"], seq
    assert seq.count(["--pause"]) == 1 and seq.count(["--resume"]) == 1
    seq = run(2)
    assert seq == [["--pause"], ["--set", setup], ["--resume"]], seq


def test_stopped_instance(rig):
    """[stopped_instance] known-bad unit rule: a client that exits 2 or times out
    → every I-check FAIL with `exit 2` or `timeout` in `found`; I-04 SKIPPED and never sent;
    run order ends with I-01."""
    e2e = rig.e2e
    prof = e2e.seed_profile(rig.tmp / "p")
    for mode, word in (("exit", "exit 2"), ("timeout", "timeout")):
        sent = []

        def client(args, mode=mode):
            sent.append(list(args))
            if mode == "timeout":
                raise subprocess.TimeoutExpired(["variety-cli.exe"] + list(args), 30)
            return 2, "", "no running instance"

        entries = e2e.run_ipc(prof, rig.tmp / "w", client)
        ids = [x["id"] for x in entries]
        assert sorted(ids) == ["I-%02d" % i for i in range(1, 26)] and ids[-1] == "I-01"
        for x in entries:
            if x["id"] == "I-04":
                assert x["verdict"] == "SKIPPED", x
            else:
                assert x["verdict"] == "FAIL" and word in x["found"], x
        assert not [a for a in sent if "--trash" in a]
        assert len(sent) >= 24


@pytest.mark.parametrize("kind,cid", [("run_value", "E-12"), ("folder", "E-13"),
                                      ("key", "E-14"), ("start_menu", "E-15")])
def test_residue(rig, kind, cid):
    """[residue] ×4: a leftover `Variety*` Run value, install folder, uninstall key or Start
    menu folder → that check FAIL and the others PASS; `exit_code` 1 (clean host → 0)."""
    e2e, host = rig.e2e, rig.host
    clean = e2e.residue_checks()
    assert [x["id"] for x in clean] == ["E-12", "E-13", "E-14", "E-15"]
    assert {x["verdict"] for x in clean} == {"PASS"} and e2e.exit_code(clean) == 0
    if kind == "run_value":
        host.values = {e2e.RUN_KEY: {"Variety-0123456789abcdef": ('"x"', winreg.REG_SZ),
                                     "OneDrive": ('"y"', winreg.REG_SZ)}}
    elif kind == "folder":
        e2e.install_dir().mkdir(parents=True)
    elif kind == "key":
        host.keys.add(e2e.UNINSTALL_KEY)
    else:
        e2e.start_menu_dir().mkdir(parents=True)
    found = {x["id"]: x["verdict"] for x in e2e.residue_checks()}
    assert found == {i: ("FAIL" if i == cid else "PASS") for i in found}
    assert e2e.exit_code(e2e.residue_checks()) == 1


def test_rotation(rig):
    """[rotation] fake clock: two changes inside 150 s → E-06 PASS before the limit; one
    change, or changes after 150 s → FAIL at the limit."""
    e2e = rig.e2e

    def observe(change_times):
        clock = {"t": 0.0}

        def read():
            return "img%d" % sum(1 for c in change_times if clock["t"] >= c)

        def sleep(s):
            clock["t"] += s

        found = e2e.observe_rotation(read, now=lambda: clock["t"], sleep=sleep)
        return found, clock["t"]

    found, t = observe([40, 100])
    assert found["id"] == "E-06" and found["verdict"] == "PASS" and t <= 105
    found, t = observe([40])
    assert found["verdict"] == "FAIL" and t >= 150
    found, t = observe([160, 170])
    assert found["verdict"] == "FAIL" and t < 160


def test_report(rig):
    """[report] each record entry holds exactly id, command, observable, expected, found,
    verdict; the JSON record round-trips; a verdict outside PASS/FAIL/SKIPPED raises;
    `exit_code` is 1 only with a FAIL."""
    e2e = rig.e2e
    entries = [e2e.entry("E-02", "setup /VERYSILENT", "exit code", "0", "0", "PASS"),
               e2e.entry("I-04", "--trash", "Recycle Bin", "E2T-01", "skipped", "SKIPPED")]
    path = rig.tmp / "record.json"
    e2e.write_record(path, entries)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["checks"] == entries
    for item in data["checks"]:
        assert set(item) == {"id", "command", "observable", "expected", "found", "verdict"}
    with pytest.raises(ValueError):
        e2e.entry("E-03", "c", "o", "e", "f", "MAYBE")
    assert e2e.exit_code(entries) == 0
    assert e2e.exit_code(entries + [e2e.entry("E-13", "c", "o", "e", "f", "FAIL")]) == 1
    assert os.path.isfile(path)
    # `network_lines(lines)` returns each log line that records an outbound fetch
    # (a `server_options_thread` line, or a URL outside plugin-info and option-dump lines).
    log = [
        "INFO: t: load() 'Jumble found plugin class: {'description': 'see https://x.org'}'",
        "INFO: t: log_options() 'slideshow_sources = https://example.org/feed'",
        "INFO: t: server_options_thread() 'Fetching server options from https://raw."
        "githubusercontent.com/v.json'",
        "INFO: t: fetch() 'Fetching https://wallhaven.cc/api/v1/search'",
        "INFO: t: dispatch() 'Received command: ['--get']'",
    ]
    assert e2e.network_lines(log) == log[2:4]
    assert e2e.network_lines(log[:2] + log[4:]) == []
