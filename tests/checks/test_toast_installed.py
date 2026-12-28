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

r"""The installed mode of `scripts/qt/toast_run.py`. No notification, no
observer, no window walk, no child process.

Mechanism: the installed app raises each notification itself. A local image path
sent to the running instance makes `process_urls` call `show_notification(_("Added to queue"),
local_name + "\n" + _("Press Next to see it"), icon=file)` (`variety/core/commands.py:465-482`).

Interface:
- `main` accepts `--installed DIR` and `--profile DIR`, each refused without the other by
  `parser.error` naming the missing option (exit 2).
- `installed_copies(profile, token, source) -> {label: Path}`: for the labels "A", "B", "C1",
  "C2", "D" a byte copy of `source` at `<profile>\tr2\Variety test <token> <label>.jpg`.
- `installed_calls(install, profile, copies) -> {case: [argv, ...]}`, each argv
  `[<install>\variety-cli.exe, --profile, <profile>, ...]`: A `[<A>]`; B `[<B>]`; C one call
  holding the "C1" and "C2" copies in that order; D `[--set-option, icon, None]`, then `[<D>]`.
- `installed_server_argv(install, profile)` = `[<install>\Variety.exe, --profile, <profile>]`
  (process 1 for case A with `icon = None` in the conf; process 2 for B, C, D with `icon =
  Light`).
- `installed_servers()` = `[("None", ["A"]), ("Light", ["B", "C", "D"])]`: per server process,
  the `icon` value its conf holds at start and its cases.
- `set_conf_icon(profile, value)`: `<profile>\variety.conf` holds `icon = <value>` once, as a
  top-level key (before the first section), every other line unchanged.
- `installed_env(profile, base=None)`: `base` (default `os.environ`) with `TEMP`/`TMP` =
  `<work>\tmp`, `VARIETY_IPC_KEY_DIR` = `<work>\ipc` and no `LANGUAGE`, `LC_ALL`,
  `LC_MESSAGES`, `LANG`, where `<work>` is the e2e work folder beside the profile
  (`<profile>\..\e2e_work`, the layout of `e2e_installed.paths`; no `--work` argument; the
  coupling is asserted against `e2e_installed.paths` for a fixed run id).
- `--dry-run --installed ... --profile ...` makes no subprocess call, starts no observer,
  walks no window, imports no Qt, writes the record with `"installed": <install>`,
  `"servers": installed_servers()` and each case's `argv` list (= `installed_calls`), and
  exits 0.
- `BASE_ENV_VARS` equal to the e2e allow-list; `PROFILE_LINE`; seam
  `desktop_guard()`; `run_installed_guarded(app, args, record) -> 2 | 5 | None`;
  `notification_item(key, title, early, late, texts, crop) -> dict`; `servers_run[n]` gains
  `started` and `log`.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from configobj import ConfigObj

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "qt" / "toast_run.py"
E2E = CLONE / "scripts" / "win" / "e2e_installed.py"
FIXTURE = CLONE / "tests" / "fixtures" / "wp_a.jpg"
LOCALE_VARS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
TOKEN = "abcd1234"


def _module():
    spec = importlib.util.spec_from_file_location("toast_run_installed_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _e2e():
    spec = importlib.util.spec_from_file_location("e2e_for_toast_under_test", E2E)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def paths(tmp_path):
    install = tmp_path / "Programs" / "VarietyE2E"
    profile = tmp_path / "R99" / "e2e_profile"
    profile.mkdir(parents=True)
    return install, profile


def test_args(paths, tmp_path, capsys):
    """[args] `--installed` and `--profile` are each refused alone (exit 2, the error line
    names the missing option)."""
    tr = _module()
    install, profile = paths
    out = str(tmp_path / "rec.json")
    for argv, missing in ((["--installed", str(install)], "--profile"),
                          (["--profile", str(profile)], "--installed")):
        with pytest.raises(SystemExit) as e:
            tr.main(["--out", out, "--dry-run", "--state-override", "5"] + argv)
        assert e.value.code == 2
        error = [ln for ln in capsys.readouterr().err.splitlines() if "error:" in ln]
        assert error and missing in error[-1], error


def test_case_commands(paths, monkeypatch):
    """[case_commands] A..D map to the expected `variety-cli.exe` argv (C one call with two
    paths; D `--set-option icon None` first); each call's env carries `VARIETY_IPC_KEY_DIR`
    and no locale variable; the server argv names `Variety.exe`. For `e2e_installed.paths`
    of a fixed run id, `installed_env(paths["profile"])` names `paths["work"]\\ipc` and
    `paths["work"]\\tmp`. `installed_servers()` and `set_conf_icon` (one top-level `icon`
    key, read by ConfigObj with `raise_errors`)."""
    tr = _module()
    install, profile = paths
    copies = tr.installed_copies(profile, TOKEN, FIXTURE)
    calls = tr.installed_calls(install, profile, copies)
    head = [str(install / "variety-cli.exe"), "--profile", str(profile)]
    assert calls == {
        "A": [head + [str(copies["A"])]],
        "B": [head + [str(copies["B"])]],
        "C": [head + [str(copies["C1"]), str(copies["C2"])]],
        "D": [head + ["--set-option", "icon", "None"], head + [str(copies["D"])]]}
    assert tr.installed_server_argv(install, profile) == [
        str(install / "Variety.exe"), "--profile", str(profile)]
    for name in LOCALE_VARS:
        monkeypatch.setenv(name, "en_US.UTF-8")
    env = tr.installed_env(profile)
    work = profile.parent / "e2e_work"
    assert env["VARIETY_IPC_KEY_DIR"] == str(work / "ipc")
    assert env["TEMP"] == env["TMP"] == str(work / "tmp")
    assert not [n for n in LOCALE_VARS if n in env]
    e2e_paths = _e2e().paths("R99")
    env = tr.installed_env(e2e_paths["profile"])
    assert env["VARIETY_IPC_KEY_DIR"] == str(e2e_paths["work"] / "ipc")
    assert env["TEMP"] == env["TMP"] == str(e2e_paths["work"] / "tmp")
    # The same allow-list as the e2e, and the same names from one base.
    e2e = _e2e()
    assert tr.BASE_ENV_VARS == e2e.BASE_ENV_VARS
    base = {"PATH": "p", "SystemRoot": "w", "PYTHONPATH": "x", "VIRTUAL_ENV": "v",
            "PIP_NO_INDEX": "1", "VARIETY_PLATFORM": "fake", "LANG": "en_US", "FOO_E2E": "f"}
    names = set(tr.installed_env(e2e_paths["profile"], base))
    assert names == set(e2e.child_env(e2e_paths["work"], base))
    assert names == {"PATH", "SystemRoot", "TEMP", "TMP", "VARIETY_IPC_KEY_DIR"}, names
    assert tr.installed_servers() == [("None", ["A"]), ("Light", ["B", "C", "D"])]
    conf = profile / "variety.conf"
    conf.write_text("change_interval = 60\n\n[sources]\nsrc1 = True|folder|x\n",
                    encoding="utf-8")
    for value in ("None", "Light"):
        tr.set_conf_icon(profile, value)
        text = conf.read_text(encoding="utf-8")
        assert len(re.findall(r"(?m)^\s*icon\s*=", text)) == 1, text
        cfg = ConfigObj(str(conf), encoding="utf8", raise_errors=True)
        assert cfg["icon"] == value
        assert cfg["change_interval"] == "60"
        assert cfg["sources"]["src1"] == "True|folder|x"
        assert "icon" not in cfg["sources"]


def test_token_names(paths):
    """[token_names] the five copies are `Variety test <token> <label>.jpg` under
    `<profile>\\tr2`, byte-equal to the fixture."""
    tr = _module()
    _install, profile = paths
    copies = tr.installed_copies(profile, TOKEN, FIXTURE)
    assert sorted(copies) == ["A", "B", "C1", "C2", "D"]
    for label, path in copies.items():
        assert path == profile / "tr2" / ("Variety test %s %s.jpg" % (TOKEN, label))
        assert path.read_bytes() == FIXTURE.read_bytes()


def test_dry_run(paths, tmp_path, monkeypatch):
    """[dry_run] `--dry-run --installed` makes no subprocess call, starts no observer, walks
    no window and imports no Qt; the record holds the install folder, `servers` =
    `installed_servers()` and each case's argv; exit 0."""
    tr = _module()
    install, profile = paths

    def boom(*a, **k):
        raise AssertionError("host call in a dry run")

    monkeypatch.setattr(tr.subprocess, "run", boom)
    monkeypatch.setattr(tr.subprocess, "Popen", boom)
    monkeypatch.setattr(tr, "_Observer", boom)
    monkeypatch.setattr(tr, "_all_windows", boom)
    monkeypatch.setattr(tr, "_enum_handles", boom)
    before = {n for n in sys.modules if n.startswith("PySide6")}
    out = tmp_path / "rec.json"
    rc = tr.main(["--out", str(out), "--dry-run", "--state-override", "5",
                  "--installed", str(install), "--profile", str(profile)])
    assert rc == 0
    assert {n for n in sys.modules if n.startswith("PySide6")} - before == set()
    record = json.loads(out.read_text(encoding="utf-8"))
    assert record["installed"] == str(install)
    assert record["servers"] == json.loads(json.dumps(tr.installed_servers()))
    copies = tr.installed_copies(profile, record["token"], FIXTURE)
    calls = tr.installed_calls(install, profile, copies)
    assert {c: record["cases"][c]["argv"] for c in "ABCD"} == calls


class _FakeServer:
    def __init__(self, n):
        self.pid = 1000 + n
        self.n = n
        self.code = None

    def poll(self):
        return self.code

    def wait(self, timeout=None):
        self.code = 0 if self.code is None else self.code
        return self.code

    def kill(self):
        self.code = "killed"


@pytest.fixture
def rig(paths, tmp_path, monkeypatch):
    """`_run_installed` with `Popen`, the client, the Qt pump, the case and the desktop guard
    replaced. The fake pump writes `headless: profile` into the current
    server's log on its second call; one event list holds every call."""
    tr = _module()
    install, profile = paths
    (profile / "variety.conf").write_text("change_interval = 60\n", encoding="utf-8")
    log = profile / "variety.log"
    state = SimpleNamespace(tr=tr, install=install, profile=profile, log=log, events=[],
                            servers=[], pumps=0, guard_error=None, guard_exit_error=None)

    def fake_popen(argv, **kw):
        state.events.append(("popen", log.exists()))
        server = _FakeServer(len(state.servers) + 1)
        state.servers.append(server)
        state.pumps = 0
        return server

    def fake_pump(app, seconds):
        state.pumps += 1
        if state.pumps == 2 and state.servers:
            log.write_text("INFO: t: main() 'headless: profile %s server %d'\n"
                           % (profile, state.servers[-1].n), encoding="utf-8")

    def fake_client(argv, env):
        text = log.read_text(encoding="utf-8") if log.exists() else ""
        state.events.append((argv[3] if len(argv) > 3 else "-", tr.PROFILE_LINE in text))
        if "--quit" in argv and state.servers:
            state.servers[-1].code = 0
        return 0, ""

    def fake_case(app, name, record, args, argvs, env):
        state.events.append(("case", name))
        record["cases"][name] = {"notifications": []}

    class Guard:
        def __enter__(self):
            state.events.append(("desktop_enter",))
            if state.guard_error is not None:
                raise state.guard_error

        def __exit__(self, *exc):
            state.events.append(("desktop_exit",))
            if state.guard_exit_error is not None:
                raise state.guard_exit_error
            return False

    monkeypatch.setattr(tr.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(tr, "_pump", fake_pump)
    monkeypatch.setattr(tr, "_client", fake_client)
    monkeypatch.setattr(tr, "_installed_case", fake_case)
    monkeypatch.setattr(tr, "desktop_guard", Guard)
    state.args = SimpleNamespace(installed=str(install), profile=str(profile),
                                 out=str(tmp_path / "out" / "rec.json"))
    state.record = {"token": TOKEN, "cases": {}}
    return state


def test_start_wait(rig):
    """[start_wait] per server the log `<profile>\\variety.log` is
    removed before `Popen` (a stale log, then the first server's log, never reach the next
    start); no `--get` is sent before that log holds `headless: profile`; after each server
    exits its log is copied to `<out dir>\\<out stem>_server<n>_variety.log`, named in
    `servers_run[n]["log"]`."""
    tr = rig.tr
    rig.log.write_text("INFO: t: main() 'headless: profile old run'\n", encoding="utf-8")
    tr._run_installed(None, rig.args, rig.record)
    pops = [e for e in rig.events if e[0] == "popen"]
    assert pops == [("popen", False), ("popen", False)], rig.events
    gets = [e for e in rig.events if e[0] == "--get"]
    assert gets and all(has for _n, has in gets), rig.events
    assert [e[1] for e in rig.events if e[0] == "case"] == ["A", "B", "C", "D"]
    runs = rig.record["servers_run"]
    assert [r["up"] for r in runs] == [True, True], runs
    out = Path(rig.args.out)
    for n, run in enumerate(runs, 1):
        kept = out.with_name("%s_server%d_variety.log" % (out.stem, n))
        assert run["log"] == str(kept), run
        assert ("server %d" % n) in kept.read_text(encoding="utf-8")


def test_desktop_guard(rig):
    """[desktop_guard] `run_installed_guarded` enters `desktop_guard()` before the
    first `Popen` and leaves it after the last server (`desktop` PASS); `StaleSnapshot` on
    enter → exit 2, `Popen` 0 calls, record written with `desktop` REFUSED;
    `DesktopStateMismatch` on exit → `desktop` FAIL with the restore command, exit 5."""
    from tests.live._desktop_state import RESTORE_CMD, DesktopStateMismatch, StaleSnapshot

    tr = rig.tr
    assert tr.run_installed_guarded(None, rig.args, rig.record) is None
    names = [e[0] for e in rig.events]
    assert names[0] == "desktop_enter" and names[-1] == "desktop_exit", names
    assert names.count("popen") == 2 and names.count("case") == 4
    assert rig.record["desktop"] == {"result": "PASS"}

    rig.events.clear()
    rig.servers.clear()
    rig.guard_error = StaleSnapshot("snapshot from an earlier run exists")
    record = {"token": TOKEN, "cases": {}}
    assert tr.run_installed_guarded(None, rig.args, record) == 2
    assert [e for e in rig.events if e[0] == "popen"] == []
    saved = json.loads(Path(rig.args.out).read_text(encoding="utf-8"))
    assert saved["desktop"]["result"] == "REFUSED", saved
    assert "earlier run" in saved["desktop"]["message"]

    rig.events.clear()
    rig.guard_error = None
    rig.guard_exit_error = DesktopStateMismatch("desktop state not restored")
    record = {"token": TOKEN, "cases": {}}
    assert tr.run_installed_guarded(None, rig.args, record) == 5
    assert record["desktop"]["result"] == "FAIL"
    assert record["desktop"]["restore_cmd"] == RESTORE_CMD
    assert "not restored" in record["desktop"]["message"]


def test_primary_ids():
    """[primary_ids] `notification_item(key, title, early, late, texts,
    crop)` builds one notification from the O2 rows read during the case: an early read with
    one row `PrimaryId` `X` and a late read with none → `primary_ids == ["X"]`,
    `o2_reads == [1, 0]`, `o2_rows` 1, verdict DELIVERED; distinct values in read order; an
    error text or an unread early read is kept in `o2_reads` and adds no id."""
    tr = _module()
    item = tr.notification_item("%s A" % TOKEN, "Variety test %s A" % TOKEN,
                                [{"PrimaryId": "X"}], [], [], None)
    assert item["primary_ids"] == ["X"] and item["o2_reads"] == [1, 0], item
    assert item["o2_rows"] == 1 and item["verdict"] == "DELIVERED"
    item = tr.notification_item("k", "t", [{"PrimaryId": "X"}, {"PrimaryId": "Y"}],
                                [{"PrimaryId": "Y"}, {"PrimaryId": "Z"}], [], None)
    assert item["primary_ids"] == ["X", "Y", "Z"] and item["o2_reads"] == [2, 2]
    item = tr.notification_item("k", "t", None, "error: locked", [], None)
    assert item["primary_ids"] == [] and item["o2_reads"] == [None, "error: locked"]
    assert item["o2_rows"] == 0 and item["verdict"] == "NONE"
