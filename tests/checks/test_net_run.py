r"""NETW-01: `scripts/win/net_run.py` on a `tmp_path` root with the pytest child replaced
(TP-9.3b; D-16; DELTAS U-4; D9-14; ruled S1: capture and clean, upstream test bodies
unedited). No network call, no child process, nothing under `C:\tmp`.

Interface fixed by this red stage (DECLARED, S13):
- `net_run.main(argv) -> int` for `--work DIR [--root DIR]` (`--root` default `C:\`). The
  capture folder is `Path(<root>) / "tmp" / "variety"`. Exit 2 with a `refused:` line and no
  child when it exists before the run. Else one child through the seam
  `run_pytest(argv, env, cwd) -> int`; then the capture folder is removed (`shutil.rmtree`
  through the module's `shutil`), and `<root>\tmp` too when this run created it and it is
  empty; the exit is the child's code, or 1 with a `left:` line naming each folder that should
  be gone and remains (S14 S-6).
- `pytest_argv(work) -> list`: `[sys.executable, "-m", "pytest",
  "tests\TestWallhavenDownloader.py", "-m", "network", "--run-network", "-rA",
  "--basetemp", <work>\bt]`; `cwd` the clone root.
- The child's env is `os.environ` with `TEMP` and `TMP` = `<work>\tmp` (TMP-2: the upstream
  test opens `tempfile.TemporaryDirectory()`, `tests/TestWallhavenDownloader.py:42`).
"""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "win" / "net_run.py"


def _load():
    spec = importlib.util.spec_from_file_location("net_run_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def rig(tmp_path, monkeypatch):
    nr = _load()
    root = tmp_path / "root"
    root.mkdir()
    state = SimpleNamespace(nr=nr, root=root, work=tmp_path / "work", calls=[], rc=0,
                            plant=True)

    def fake(argv, env, cwd):
        state.calls.append({"argv": list(argv), "env": dict(env), "cwd": Path(cwd)})
        if state.plant:
            folder = root / "tmp" / "variety" / "TestWallhavenDownloader"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "wallhaven-1.jpg").write_bytes(b"x")
        return state.rc

    monkeypatch.setattr(nr, "run_pytest", fake)
    state.argv = ["--work", str(state.work), "--root", str(root)]
    return state


def test_temp_env(rig):
    """[temp_env] the child's `TEMP` and `TMP` are `<work>\\tmp`."""
    assert rig.nr.main(rig.argv) == 0
    assert len(rig.calls) == 1
    env = rig.calls[0]["env"]
    assert env["TEMP"] == env["TMP"] == str(rig.work / "tmp")
    assert Path(env["TEMP"]).is_relative_to(rig.work)


def test_clean_created(rig, monkeypatch, capsys):
    """[clean_created] `tmp\\variety` absent before and written by the run → removed, and
    `tmp` with it when the run created it; a `tmp` that existed before stays with its other
    files; the child's exit code is the script's. Third reading (S14 S-6): the module's
    `shutil.rmtree` replaced by a no-op → the capture folder remains → exit 1 with a `left:`
    line naming it, though the child returned 0."""
    assert rig.nr.main(rig.argv) == 0
    assert not (rig.root / "tmp").exists()
    keep = rig.root / "tmp" / "keep.txt"
    keep.parent.mkdir()
    keep.write_text("k", encoding="utf-8")
    rig.rc = 1
    assert rig.nr.main(rig.argv) == 1
    assert not (rig.root / "tmp" / "variety").exists()
    assert keep.read_text(encoding="utf-8") == "k"
    rig.rc = 0
    capsys.readouterr()
    monkeypatch.setattr(rig.nr.shutil, "rmtree", lambda *a, **k: None)
    assert rig.nr.main(rig.argv) == 1
    monkeypatch.undo()
    assert (rig.root / "tmp" / "variety").is_dir()
    out = capsys.readouterr()
    left = [ln for ln in (out.out + out.err).splitlines() if ln.startswith("left:")]
    assert left and str(rig.root / "tmp" / "variety") in left[0], left


def test_refuse_present(rig, capsys):
    """[refuse_present] `tmp\\variety` present before → exit 2 with `refused:`, no child, the
    folder untouched."""
    held = rig.root / "tmp" / "variety" / "old.jpg"
    held.parent.mkdir(parents=True)
    held.write_bytes(b"o")
    assert rig.nr.main(rig.argv) == 2
    assert rig.calls == []
    assert held.read_bytes() == b"o"
    out = capsys.readouterr()
    assert "refused:" in out.out + out.err


def test_argv(rig):
    """[argv] the child runs `tests\\TestWallhavenDownloader.py` alone (no node id, no other
    file) with `-m network --run-network`, `-rA` and a base temp under `--work`, from the
    clone root, with this interpreter."""
    assert rig.nr.main(rig.argv) == 0
    call = rig.calls[0]
    argv = call["argv"]
    assert argv == rig.nr.pytest_argv(rig.work)
    assert argv[:3] == [sys.executable, "-m", "pytest"]
    files = [a for a in argv if a.endswith(".py")]
    assert files == ["tests\\TestWallhavenDownloader.py"]
    assert argv[argv.index("-m", 3) + 1] == "network"
    assert "--run-network" in argv and "-rA" in argv
    assert Path(argv[argv.index("--basetemp") + 1]) == rig.work / "bt"
    assert call["cwd"] == CLONE
