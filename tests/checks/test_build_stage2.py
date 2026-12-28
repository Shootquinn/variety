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

r"""Build stage 2 of `packaging/windows/build.py`, ISCC replaced by a recorder.

Interface:
- `build.main(argv)` takes `--stage {1,2,all}`, `--work DIR`, `--iscc PATH`; a `BuildError`
  prints `build error: <cause>` and returns 1.
- `build.default_iscc() -> Path`: `ISCC.exe` of the per-user Inno Setup 6 install
  (`%LOCALAPPDATA%\Programs\Inno Setup 6`); used when `--iscc` is not given.
- `build.app_version()`: `__version__` from `CLONE\variety_lib\varietyconfig.py` (text read).
- `build.stage2(work, iscc=None)`, in order: refuse a `work` inside `CLONE`; require
  `dist\Variety\imagemagick\` with `LICENSE.txt` and `NOTICE.txt`, and each file of
  `build.EXIV2_FILES` (paths relative to `CLONE`: the exiv2 notice and the source-offer file
  under `packaging\windows\notices\`), each absence a `BuildError` naming the path; the ISCC
  executable present, else `BuildError("ISCC not found: <path>")`; the freeze-output check
  (`run_freeze_check(list_path)`, list at `<work>\binaries.txt`); the notices map
  (`run_notices_map(list_path)`); ISCC (`run_iscc(argv, env)`). A non-zero exit of a check or
  of ISCC is a `BuildError` naming the step and the code.
- Seams (module attributes, replaced here): `stage1(work)`, `run_freeze_check(list_path) ->
  int`, `run_notices_map(list_path) -> int`, `run_iscc(argv, env) -> int`.
- ISCC argv: `[<iscc>, "/DAppVersion=<version>", "/O<CLONE>\dist\installer",
  <CLONE>\packaging\windows\variety.iss]`; `env` a copy of `os.environ` with `TEMP` and `TMP`
  = `<work>\tmp`.
- `--stage all`: `stage1`, then `stage2`, stopping at the first failure.
"""

import importlib.util
import os
from pathlib import Path

import pytest

REAL_CLONE = Path(__file__).resolve().parents[2]
SCRIPT = REAL_CLONE / "packaging" / "windows" / "build.py"


def _load():
    spec = importlib.util.spec_from_file_location("build_stage2_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path, data="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


@pytest.fixture
def rig(tmp_path, monkeypatch, capsys):
    """(build, clone, work, iscc, events, run) with run(argv) -> (rc, stdout)."""
    build = _load()
    clone = tmp_path / "clone"
    _write(clone / "variety_lib" / "varietyconfig.py", '__license__ = "GPL-3"\n__version__ = "9.8.7"\n')
    _write(clone / "packaging" / "windows" / "variety.iss", "; fixture\n")
    for name in ("magick.exe", "LICENSE.txt", "NOTICE.txt"):
        _write(clone / "dist" / "Variety" / "imagemagick" / name)
    _write(clone / "dist" / "Variety" / "Variety.exe")
    for rel in build.EXIV2_FILES:
        _write(clone / rel)
    iscc = tmp_path / "InnoSetup" / "ISCC.exe"
    _write(iscc)
    work = tmp_path / "work"
    events = []
    codes = {"stage1": None, "freeze": 0, "notices": 0, "iscc": 0}

    def stage1(w):
        events.append(("stage1", Path(w)))
        if codes["stage1"]:
            raise build.BuildError(codes["stage1"])

    def freeze(list_path):
        events.append(("freeze", Path(list_path)))
        return codes["freeze"]

    def notices(list_path):
        events.append(("notices", Path(list_path)))
        return codes["notices"]

    def run_iscc(argv, env):
        events.append(("iscc", list(argv), dict(env), Path(os.getcwd())))
        return codes["iscc"]

    monkeypatch.setattr(build, "CLONE", clone)
    monkeypatch.setattr(build, "stage1", stage1)
    monkeypatch.setattr(build, "run_freeze_check", freeze)
    monkeypatch.setattr(build, "run_notices_map", notices)
    monkeypatch.setattr(build, "run_iscc", run_iscc)
    monkeypatch.setattr(build, "default_iscc", lambda: iscc)
    build.codes = codes

    def run(argv):
        rc = build.main(argv)
        return rc, capsys.readouterr().out

    return build, clone, work, iscc, events, run


def test_bs2_iscc_argv(rig):
    r"""[iscc_argv] `<ISCC.exe> /DAppVersion=9.8.7 /O<clone>\dist\installer
    packaging\windows\variety.iss` (the fixture version, so a literal `0.9.2` fails);
    TEMP and TMP under `--work`; `--iscc` wins over the default; without `--iscc` the default
    path is used; `--stage 2` with a `--work` inside the clone → exit 1, `build error:`, no
    step."""
    build, clone, work, iscc, events, run = rig
    other = iscc.parent / "Other" / "ISCC.exe"
    _write(other)
    rc, out = run(["--stage", "2", "--work", str(work), "--iscc", str(other)])
    assert rc == 0, out
    calls = [e for e in events if e[0] == "iscc"]
    assert len(calls) == 1, events
    _tag, argv, env, cwd = calls[0]
    assert Path(argv[0]) == other, argv
    assert argv[1] == "/DAppVersion=9.8.7", argv
    assert argv[2].startswith("/O"), argv
    assert Path(argv[2][2:]).resolve() == (clone / "dist" / "installer").resolve(), argv
    assert (cwd / argv[3]).resolve() == (clone / "packaging" / "windows" / "variety.iss").resolve()
    assert len(argv) == 4, argv
    for name in ("TEMP", "TMP"):
        assert Path(env[name]).resolve().is_relative_to(work.resolve()), env.get(name)
    events.clear()
    rc, out = run(["--stage", "2", "--work", str(work)])
    assert rc == 0, out
    assert Path([e for e in events if e[0] == "iscc"][0][1][0]) == iscc
    events.clear()
    rc, out = run(["--stage", "2", "--work", str(clone / "w")])
    assert rc == 1 and "build error:" in out, out
    assert events == [], events


def test_bs2_iscc_missing(rig):
    """[iscc_missing] an ISCC path that does not exist → `BuildError: ISCC not found: <path>`;
    ISCC not called."""
    build, _clone, work, iscc, events, run = rig
    gone = iscc.parent / "absent" / "ISCC.exe"
    with pytest.raises(build.BuildError) as info:
        build.stage2(work, iscc=gone)
    assert str(info.value) == "ISCC not found: %s" % gone, str(info.value)
    assert not [e for e in events if e[0] == "iscc"], events
    rc, out = run(["--stage", "2", "--work", str(work), "--iscc", str(gone)])
    assert rc == 1 and "build error: ISCC not found: %s" % gone in out, out


def test_bs2_all_order(rig):
    """[all_order] `--stage all`: stage 1, freeze-output check, notices map, ISCC in order; a
    failing step stops the run and exits 1."""
    build, _clone, work, _iscc, events, run = rig
    rc, out = run(["--stage", "all", "--work", str(work)])
    assert rc == 0, out
    assert [e[0] for e in events] == ["stage1", "freeze", "notices", "iscc"], events
    assert events[1][1] == events[2][1], "notices map reads another list than the check wrote"
    assert events[1][1].resolve().is_relative_to(work.resolve()), events[1]
    for failing, seen in (("freeze", ["stage1", "freeze"]),
                          ("notices", ["stage1", "freeze", "notices"]),
                          ("iscc", ["stage1", "freeze", "notices", "iscc"])):
        events.clear()
        build.codes.update({"freeze": 0, "notices": 0, "iscc": 0})
        build.codes[failing] = 1
        rc, out = run(["--stage", "all", "--work", str(work)])
        assert rc == 1, (failing, out)
        assert "build error:" in out, out
        assert [e[0] for e in events] == seen, (failing, events)
    events.clear()
    build.codes.update({"freeze": 0, "notices": 0, "iscc": 0, "stage1": "stage 1 failed"})
    rc, out = run(["--stage", "all", "--work", str(work)])
    assert rc == 1 and [e[0] for e in events] == ["stage1"], events


def test_bs2_kb_magick(rig):
    r"""[kb_magick] `dist\Variety\imagemagick` absent → BuildError naming it; no step runs."""
    build, clone, work, _iscc, events, _run = rig
    folder = clone / "dist" / "Variety" / "imagemagick"
    for p in folder.iterdir():
        p.unlink()
    folder.rmdir()
    with pytest.raises(build.BuildError) as info:
        build.stage2(work)
    assert "imagemagick" in str(info.value), str(info.value)
    assert events == [], events


def test_bs2_kb_notice(rig):
    r"""[kb_notice] `dist\Variety\imagemagick\NOTICE.txt` absent → BuildError naming it."""
    build, clone, work, _iscc, events, _run = rig
    (clone / "dist" / "Variety" / "imagemagick" / "NOTICE.txt").unlink()
    with pytest.raises(build.BuildError) as info:
        build.stage2(work)
    assert "NOTICE.txt" in str(info.value), str(info.value)
    assert events == [], events


def test_bs2_kb_exiv2(rig):
    """[kb_exiv2] the exiv2 notice or the source-offer file absent → BuildError naming it."""
    build, clone, work, _iscc, events, _run = rig
    files = tuple(build.EXIV2_FILES)
    assert len(files) == 2, files
    assert any("exiv2" in Path(f).name.lower() for f in files), files
    for rel in files:
        assert Path(rel).parts[:3] == ("packaging", "windows", "notices"), rel
    for rel in files:
        path = clone / rel
        path.unlink()
        with pytest.raises(build.BuildError) as info:
            build.stage2(work)
        assert Path(rel).name in str(info.value), (rel, str(info.value))
        _write(path)
    assert events == [], events
