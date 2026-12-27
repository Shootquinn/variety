r"""TRI-01: the installed mode of `scripts/qt/toast_run.py` (TP-9.3b TR-2; D9-9; TP-7.1f1;
review §S1 ruling 11; S8 F-4). No notification, no observer, no window walk, no child process.

Mechanism (ruled S1): the installed app raises each notification itself. A local image path
sent to the running instance makes `process_urls` call `show_notification(_("Added to queue"),
local_name + "\n" + _("Press Next to see it"), icon=file)` (`variety/core/commands.py:465-482`).

Interface fixed by this red stage (DECLARED, S13; S14 S-4, S-5):
- `main` accepts `--installed DIR` and `--profile DIR`, each refused without the other by
  `parser.error` naming the missing option (exit 2).
- `installed_copies(profile, token, source) -> {label: Path}`: for the labels `A`, `B`, `C1`,
  `C2`, `D` a byte copy of `source` at `<profile>\tr2\Variety test <token> <label>.jpg`.
- `installed_calls(install, profile, copies) -> {case: [argv, ...]}`, each argv
  `[<install>\variety-cli.exe, --profile, <profile>, ...]`: A `[<A>]`; B `[<B>]`; C one call
  `[<C1>, <C2>]`; D `[--set-option, icon, None]`, then `[<D>]`.
- `installed_server_argv(install, profile)` = `[<install>\Variety.exe, --profile, <profile>]`
  (process 1 for case A with `icon = None` in the conf; process 2 for B, C, D with `icon =
  Light`).
- `installed_servers()` = `[("None", ["A"]), ("Light", ["B", "C", "D"])]`: per server process,
  the `icon` value its conf holds at start and its cases (S14 S-5).
- `set_conf_icon(profile, value)`: `<profile>\variety.conf` holds `icon = <value>` once, as a
  top-level key (before the first section), every other line unchanged (S14 S-5).
- `installed_env(profile, base=None)`: `base` (default `os.environ`) with `TEMP`/`TMP` =
  `<work>\tmp`, `VARIETY_IPC_KEY_DIR` = `<work>\ipc` and no `LANGUAGE`, `LC_ALL`,
  `LC_MESSAGES`, `LANG`, where `<work>` is the E2E-1 work folder beside the profile
  (`<profile>\..\e2e_work`, the layout of `e2e_installed.paths`; S13 correction 6, ruled S14:
  no `--work` argument; the coupling is asserted against `e2e_installed.paths("S99")`, S-4).
- `--dry-run --installed ... --profile ...` makes no subprocess call, starts no observer,
  walks no window, imports no Qt, writes the record with `"installed": <install>`,
  `"servers": installed_servers()` and each case's `argv` list (= `installed_calls`), and
  exits 0.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path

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
    profile = tmp_path / "S99" / "e2e_profile"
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
    """[case_commands] A..D map to the `variety-cli.exe` argv of the plan (C one call with two
    paths; D `--set-option icon None` first); each call's env carries `VARIETY_IPC_KEY_DIR`
    and no locale variable (F-4, F-6); the server argv names `Variety.exe`. S-4: for
    `e2e_installed.paths("S99")`, `installed_env(paths["profile"])` names `paths["work"]\\ipc`
    and `paths["work"]\\tmp`. S-5: `installed_servers()` and `set_conf_icon` (one top-level
    `icon` key, read by ConfigObj with `raise_errors`)."""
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
    e2e_paths = _e2e().paths("S99")
    env = tr.installed_env(e2e_paths["profile"])
    assert env["VARIETY_IPC_KEY_DIR"] == str(e2e_paths["work"] / "ipc")
    assert env["TEMP"] == env["TMP"] == str(e2e_paths["work"] / "tmp")
    # S20 (FIX-S20-2): the same allow-list as the e2e, and the same names from one base.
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
    `installed_servers()` (S-5) and each case's argv; exit 0."""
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
