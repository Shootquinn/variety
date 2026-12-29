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

r"""Network run wrapper: `scripts/win/net_run.py` on a `tmp_path` root with the pytest child
replaced (capture and clean; upstream test bodies unedited). No network call, no child
process, nothing under `C:\tmp`.

Interface under test:
- `net_run.main(argv) -> int` for `--work DIR [--root DIR]` (`--root` default `C:\`). The
  capture folder is `Path(<root>) / "tmp" / "variety"`. Exit 2 with a `refused:` line and no
  child when it exists before the run. Else one child through the seam
  `run_pytest(argv, env, cwd) -> int`; then the capture folder is removed (`shutil.rmtree`
  through the module's `shutil`), and `<root>\tmp` too when this run created it and it is
  empty; the exit is the child's code, or 1 with a `left:` line naming each folder that should
  be gone and remains.
- `pytest_argv(work) -> list`: `[sys.executable, "-m", "pytest",
  "tests\TestWallhavenDownloader.py", "-m", "network", "--run-network", "-rA",
  "--basetemp", <work>\bt]`; `cwd` the clone root.
- The child's env is `os.environ` with `TEMP` and `TMP` = `<work>\tmp` (the upstream
  test opens `tempfile.TemporaryDirectory()`, `tests/TestWallhavenDownloader.py:42`).
- Upstream defect xfail: `tests/_harness/plugin.py` holds `NET1_NODE`, `NODE_XFAILS`
  (`{node id: {"raises": (...), "reason": str}}`) and `add_node_xfails(items, table=NODE_XFAILS)`,
  which adds `pytest.mark.xfail(strict=True, raises=..., reason=...)` to each item whose node id
  is in `table`; `pytest_collection_modifyitems` calls it for the upstream items. [xfail_mark]
  runs two child pytest processes (a collection of the upstream file, a pytester file); neither
  makes a network call.
"""

import importlib.util
import json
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
    files; the child's exit code is the script's. Third reading: the module's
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


NET1_NODE = "tests/TestWallhavenDownloader.py::TestWallhavenDownloader::test_download_one"

_PROBE = r'''
import json
import os


def pytest_collection_finish(session):
    out = {}
    for item in session.items:
        marks = []
        for m in item.iter_markers("xfail"):
            raises = m.kwargs.get("raises")
            if raises is not None and not isinstance(raises, tuple):
                raises = (raises,)
            marks.append({"strict": m.kwargs.get("strict"),
                          "raises": [t.__name__ for t in raises] if raises else None,
                          "reason": m.kwargs.get("reason", "")})
        out[item.nodeid] = marks
    with open(os.environ["NETW_PROBE_OUT"], "w", encoding="utf-8") as f:
        json.dump(out, f)
'''

_INNER_CONFTEST = '''
from tests._harness.plugin import NET1_NODE, NODE_XFAILS, add_node_xfails


def pytest_collection_modifyitems(items):
    spec = NODE_XFAILS[NET1_NODE]
    add_node_xfails(items, {item.nodeid: spec for item in items})
'''

_INNER_TESTS = '''
import unittest


class TestNet1(unittest.TestCase):
    def test_attribute(self):
        raise AttributeError("module 'variety.Util' has no attribute 'is_image'")

    def test_assertion(self):
        self.fail("Tried download_one 5 times, all failed")

    def test_value(self):
        raise ValueError("another failure")
'''


def test_xfail_mark(tmp_path, monkeypatch, pytester):
    """[xfail_mark] (a) collecting
    `tests/TestWallhavenDownloader.py` gives `TestWallhavenDownloader::test_download_one`
    `xfail(strict=True, raises=(AttributeError, AssertionError))` with an `upstream defect`
    reason,
    by node id from the harness hook, and the other two items no `xfail` marker; the upstream
    file is not edited. (b) the same hook spec on a pytester `unittest.TestCase` file whose
    bodies raise `AttributeError`, `AssertionError` (`self.fail`) and `ValueError` →
    `2 xfailed, 1 failed` (measures `raises` on unittest items offline)."""
    from tests.harness._support import pytester_env, run_pytest

    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    (probe_dir / "netw_probe.py").write_text(_PROBE, encoding="utf-8")
    out = tmp_path / "marks.json"
    monkeypatch.setenv("PYTHONPATH", str(probe_dir))
    monkeypatch.setenv("NETW_PROBE_OUT", str(out))
    p = run_pytest("--collect-only", "-q", "-p", "netw_probe",
                   "tests/TestWallhavenDownloader.py")
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    marks = json.loads(out.read_text(encoding="utf-8"))
    assert sorted(marks) == sorted([
        NET1_NODE,
        "tests/TestWallhavenDownloader.py::TestWallhavenDownloader::test_fill_queue",
        "tests/TestWallhavenDownloader.py::TestWallhavenDownloader::"
        "test_legacy_fallback_download_one"]), marks
    assert len(marks[NET1_NODE]) == 1, marks
    mark = marks[NET1_NODE][0]
    assert mark["strict"] is True and mark["raises"] == ["AttributeError", "AssertionError"]
    assert "upstream defect" in mark["reason"], mark
    assert {n: m for n, m in marks.items() if n != NET1_NODE and m} == {}

    pytester_env(monkeypatch)
    pytester.makeconftest(_INNER_CONFTEST)
    pytester.makepyfile(test_inner=_INNER_TESTS)
    r = pytester.runpytest_subprocess("-rA", "-p", "no:cacheprovider")
    r.assert_outcomes(xfailed=2, failed=1)
    assert any("FAILED" in ln and "test_value" in ln for ln in r.outlines), r.outlines[-20:]
