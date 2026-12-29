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

r"""DS-01..DS-10, RB-01: capture-and-restore wrapper and restore script, mocked.

Interface:
- `tests/live/_desktop_state.py`: `preserved_desktop_state(items=("wallpaper", "style", "run",
  "history"))` context manager yielding the captured state; `StaleSnapshot`;
  `DesktopStateMismatch` (an AssertionError naming item, captured and found); `snapshot_path()`
  = `%LOCALAPPDATA%\variety-test\desktop_state.json`, read at call time;
  `compare_readback(expected, found)` → None when equal under `normcase(normpath(...))`, else a
  message naming both paths; `RESTORE_ORDER` (restore steps in order; DS-08's fault reorders
  it); `SETTLE_S` (Explorer settle time, 0 here). A captured `BackgroundType` other than 0
  refuses entry with `DesktopStateMismatch` before the snapshot write (DS-10).
- Snapshot JSON: `{"wallpaper": str, "WallpaperStyle": [value, type], "TileWallpaper": [value,
  type], "run": {name: [value, type]}, "history": {name: [value, type]}}` (`run` holds the
  `Variety*` values of `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`; `history` holds
  `BackgroundType` and `BackgroundHistoryPath0..4` of `...\Explorer\Wallpapers`).
- `scripts/win/restore_desktop_state.py`: `main(argv)` with `[--snapshot PATH]`: exit 0 restored
  and verified (file deleted), 1 verify failed or snapshot unreadable (file kept), 2 no
  snapshot (`no snapshot:` on stderr). Runs as a plain script.
- Reads and writes go through `winreg.<name>` and `_win32.user32()` by attribute, so a fake can
  replace them;
  `tests/harness/_fake_desktop.py` fakes both. LOCALAPPDATA is redirected to `tmp_path`.
"""

import importlib.util
import json
import subprocess
import sys
import winreg

import pytest

from tests.harness._fake_desktop import DESKTOP, RUN, WALLPAPERS, FakeDesktop
from tests.harness._support import CLONE

RESTORE_SCRIPT = CLONE / "scripts" / "win" / "restore_desktop_state.py"
STANDALONE = CLONE / "tests" / "harness" / "fixtures" / "restore_standalone.py"
CHILD = CLONE / "tests" / "_harness" / "child.py"
WRITE_OPS = ("SetValueEx", "DeleteValue", "SPI_SET", "CreateKey")


def _ds():
    from tests.live import _desktop_state
    return _desktop_state


@pytest.fixture
def desk(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    try:
        monkeypatch.setattr(_ds(), "SETTLE_S", 0)
    except ImportError:
        pass  # module absent: each case fails on its own import
    return FakeDesktop(run={"Variety": ("C:\\v\\variety.exe", winreg.REG_SZ),
                            "OneDrive": ("C:\\od.exe /background", winreg.REG_SZ)}).install(
        monkeypatch)


def _snapshot(tmp_path):
    return tmp_path / "variety-test" / "desktop_state.json"


def _set(desk, sub, name, value, typ=winreg.REG_SZ):
    desk.keys[sub][name] = (value, typ)


def test_ds01_zero_noop_body(desk, tmp_path):
    """DS-01 (zero): no-op body → verify passes; the snapshot existed during the body
    with every item; deleted after, and its directory `variety-test` absent;
    state unchanged."""
    before = desk.state()
    snap = _snapshot(tmp_path)
    with _ds().preserved_desktop_state() as captured:
        assert snap.is_file(), snap
        data = json.loads(snap.read_text(encoding="utf-8"))
        assert data == {"wallpaper": "C:\\Win\\Web\\img0.jpg",
                        "WallpaperStyle": ["6", winreg.REG_SZ],
                        "TileWallpaper": ["0", winreg.REG_SZ],
                        "run": {"Variety": ["C:\\v\\variety.exe", winreg.REG_SZ]},
                        "history": {
                            "BackgroundType": [0, winreg.REG_DWORD],
                            "BackgroundHistoryPath0": ["C:\\Win\\Web\\img0.jpg", winreg.REG_SZ],
                            "BackgroundHistoryPath1": ["C:\\Win\\Web\\img19.jpg",
                                                       winreg.REG_SZ]}}, data
        assert captured == data, captured
    assert not snap.exists(), snap
    assert not snap.parent.exists(), snap.parent
    assert desk.state() == before


def test_ds02_body_raises_restore_runs(desk, tmp_path):
    """DS-02 (known-bad 1): the body changes style and wallpaper and raises mid-way →
    restore runs, verify passes, the exception propagates, snapshot deleted."""
    before = desk.state()
    with pytest.raises(RuntimeError, match="mid-way"):
        with _ds().preserved_desktop_state():
            _set(desk, DESKTOP, "WallpaperStyle", "10")
            desk.wallpaper = "C:\\elsewhere\\b.jpg"
            raise RuntimeError("mid-way")
    assert desk.state() == before
    assert not _snapshot(tmp_path).exists()


def test_ds03_restore_skips_tile_verify_fails(desk, tmp_path):
    """DS-03 (known-bad 2): a restore whose TileWallpaper write is lost, body changed
    it → verify fails naming TileWallpaper; snapshot kept."""
    ds = _ds()
    with pytest.raises(ds.DesktopStateMismatch, match="TileWallpaper"):
        with ds.preserved_desktop_state():
            _set(desk, DESKTOP, "TileWallpaper", "1")
            desk.drop_writes.add("TileWallpaper")
    assert _snapshot(tmp_path).is_file()


def test_ds04_restore_writes_dword_verify_fails_on_type(desk, tmp_path):
    """DS-04 (known-bad 3): WallpaperStyle is REG_SZ. A restore that writes WallpaperStyle back as
    REG_DWORD → verify fails on type naming WallpaperStyle; snapshot kept."""
    ds = _ds()
    with pytest.raises(ds.DesktopStateMismatch, match="WallpaperStyle") as ei:
        with ds.preserved_desktop_state():
            _set(desk, DESKTOP, "WallpaperStyle", "10")
            desk.force_type["WallpaperStyle"] = winreg.REG_DWORD
    assert str(winreg.REG_DWORD) in str(ei.value) or "REG_DWORD" in str(ei.value), ei.value
    assert _snapshot(tmp_path).is_file()


def _restore_main():
    assert RESTORE_SCRIPT.is_file(), "missing: %s" % RESTORE_SCRIPT
    spec = importlib.util.spec_from_file_location("restore_desktop_state", RESTORE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.main


@pytest.mark.parametrize("case", ["restore", "no_snapshot", "corrupt", "standalone"])
def test_ds05_restore_script(case, desk, tmp_path, capsys):
    """DS-05: [restore] snapshot on disk, desktop changed → exit 0,
    state equal to the snapshot, file deleted, its directory absent;
    [no_snapshot] → exit 2 with `no snapshot:`;
    [corrupt] truncated JSON → exit 1, file kept, no write recorded; [standalone] the script
    run as a plain command line (`py -I` fixture runner started through `child.py`,
    backstop installed, clone root off
    `sys.path`) with an absent snapshot from `tmp_path` → exit 2, `no snapshot:`, no backstop
    line."""
    snap = tmp_path / "snap.json"
    if case == "standalone":
        assert STANDALONE.is_file(), "fixture missing: %s" % STANDALONE
        assert RESTORE_SCRIPT.is_file(), "missing: %s" % RESTORE_SCRIPT
        r = subprocess.run([sys.executable, "-I", str(CHILD), str(STANDALONE),
                            str(RESTORE_SCRIPT),
                            "--snapshot", str(tmp_path / "absent.json")],
                           cwd=str(tmp_path), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        assert r.returncode == 2, (r.returncode, r.stdout, r.stderr)
        assert "no snapshot:" in r.stderr, r.stderr
        assert "desktop backstop:" not in r.stderr, r.stderr
        return
    main = _restore_main()
    if case == "no_snapshot":
        assert main(["--snapshot", str(snap)]) == 2
        assert "no snapshot:" in capsys.readouterr().err
        return
    if case == "corrupt":
        text = '{"wallpaper": "C:\\\\orig\\\\a.jpg", "WallpaperSty'
        snap.write_text(text, encoding="utf-8")
        before = desk.state()
        assert main(["--snapshot", str(snap)]) == 1
        assert snap.read_text(encoding="utf-8") == text
        assert [op for op in desk.ops if op[0] in WRITE_OPS] == [], desk.ops
        assert desk.state() == before
        return
    snap = _snapshot(tmp_path)
    snap.parent.mkdir()
    history = {"BackgroundType": [0, winreg.REG_DWORD],
               "BackgroundHistoryPath0": ["C:\\orig\\a.jpg", winreg.REG_SZ]}
    snap.write_text(json.dumps({"wallpaper": "C:\\orig\\a.jpg",
                                "WallpaperStyle": ["2", winreg.REG_SZ],
                                "TileWallpaper": ["0", winreg.REG_SZ],
                                "run": {"Variety": ["C:\\v\\variety.exe", winreg.REG_SZ]},
                                "history": history}),
                    encoding="utf-8")
    _set(desk, DESKTOP, "TileWallpaper", "1")
    _set(desk, RUN, "Variety-test", "x")
    assert main(["--snapshot", str(snap)]) == 0
    assert desk.wallpaper == "C:\\orig\\a.jpg"
    assert desk.keys[DESKTOP] == {"WallpaperStyle": ("2", winreg.REG_SZ),
                                  "TileWallpaper": ("0", winreg.REG_SZ)}
    assert desk.keys[RUN] == {"Variety": ("C:\\v\\variety.exe", winreg.REG_SZ),
                              "OneDrive": ("C:\\od.exe /background", winreg.REG_SZ)}
    assert desk.keys[WALLPAPERS] == {k: tuple(v) for k, v in history.items()}
    assert not snap.exists()
    assert not snap.parent.exists(), snap.parent


def test_ds06_run_values_restored(desk, tmp_path):
    """DS-06: the body modifies the captured `Variety` Run value (value and type) and
    adds `Variety-test` → `Variety` restored with its type, `Variety-test` deleted, other Run
    values untouched, verify passes."""
    before = desk.state()
    with _ds().preserved_desktop_state():
        _set(desk, RUN, "Variety", "C:\\other.exe", winreg.REG_EXPAND_SZ)
        _set(desk, RUN, "Variety-test", "C:\\t.exe")
    assert desk.state() == before
    assert ("DeleteValue", "Variety-test") in desk.ops, desk.ops


def test_ds07_stale_snapshot_touches_nothing(desk, tmp_path):
    """DS-07: a snapshot file present at entry → StaleSnapshot naming it and
    restore_desktop_state.py; the fake records no read or write; the file is left."""
    ds = _ds()
    snap = _snapshot(tmp_path)
    snap.parent.mkdir(parents=True)
    snap.write_text("{}", encoding="utf-8")
    with pytest.raises(ds.StaleSnapshot) as ei:
        with ds.preserved_desktop_state():
            pytest.fail("body ran")
    assert str(snap) in str(ei.value) and "restore_desktop_state.py" in str(ei.value), ei.value
    assert desk.ops == [], desk.ops
    assert snap.read_text(encoding="utf-8") == "{}"


def test_ds08_history_restored_after_spi_set(desk, tmp_path, monkeypatch):
    """DS-08: the fake pushes every SPI set onto BackgroundHistoryPath0.
    Body SPI-sets `C:\\b.jpg` → after exit `history` equals the capture with types,
    `BackgroundType` unchanged, verify passes, snapshot deleted. Then the fault (a restore that
    writes `history` before its SPI set, by reordering RESTORE_ORDER) → DesktopStateMismatch
    naming BackgroundHistoryPath; snapshot kept."""
    ds = _ds()
    before = desk.state()
    with ds.preserved_desktop_state():
        desk.SystemParametersInfoW(0x0014, 0, "C:\\b.jpg", 0x03)
        assert desk.keys[WALLPAPERS]["BackgroundHistoryPath0"] == ("C:\\b.jpg", winreg.REG_SZ)
    assert desk.state() == before
    assert desk.keys[WALLPAPERS]["BackgroundType"] == (0, winreg.REG_DWORD)
    assert not _snapshot(tmp_path).exists()

    order = [s for s in ds.RESTORE_ORDER if s != "history"]
    order.insert(order.index("wallpaper"), "history")
    monkeypatch.setattr(ds, "RESTORE_ORDER", tuple(order))
    with pytest.raises(ds.DesktopStateMismatch, match="BackgroundHistoryPath"):
        with ds.preserved_desktop_state():
            desk.SystemParametersInfoW(0x0014, 0, "C:\\b.jpg", 0x03)
    assert _snapshot(tmp_path).is_file()


def test_ds09_restore_spi_fails_later_steps_run(desk, tmp_path):
    """DS-09: the restore's SPI set returns 0 → DesktopStateMismatch naming
    `wallpaper`; style and tile writes recorded, `history` writes recorded after the failed
    set; snapshot kept."""
    ds = _ds()
    with pytest.raises(ds.DesktopStateMismatch, match="wallpaper"):
        with ds.preserved_desktop_state():
            desk.wallpaper = "C:\\elsewhere\\b.jpg"
            _set(desk, DESKTOP, "WallpaperStyle", "10")
            desk.spi_set_fails = True
    names = [op[1] for op in desk.ops if op[0] == "SetValueEx"]
    assert "WallpaperStyle" in names and "TileWallpaper" in names, desk.ops
    spi = max(i for i, op in enumerate(desk.ops) if op[0] == "SPI_SET")
    later = [op[1] for op in desk.ops[spi:] if op[0] == "SetValueEx"]
    assert "BackgroundType" in later and "BackgroundHistoryPath0" in later, desk.ops
    assert desk.keys[DESKTOP]["WallpaperStyle"] == ("6", winreg.REG_SZ)
    assert _snapshot(tmp_path).is_file()


def test_ds10_non_static_background_refused(desk, tmp_path):
    """DS-10: a captured `BackgroundType` 1 REG_DWORD (a background
    that is not a static picture) → entry raises DesktopStateMismatch naming `BackgroundType`
    and 1; no snapshot file; the fake records no write; the body never runs."""
    ds = _ds()
    _set(desk, WALLPAPERS, "BackgroundType", 1, winreg.REG_DWORD)
    ran = []
    with pytest.raises(ds.DesktopStateMismatch) as ei:
        with ds.preserved_desktop_state():
            ran.append(True)
    msg = str(ei.value)
    assert "BackgroundType" in msg and "1" in msg, msg
    assert ran == [], "body ran"
    assert not _snapshot(tmp_path).exists()
    assert [op for op in desk.ops if op[0] in WRITE_OPS] == [], desk.ops


@pytest.mark.parametrize("case", ["equal_normcase", "mismatch_wp_b"])
def test_rb01_compare_readback(case):
    """RB-01 (known-bad): [equal_normcase] `C:\\X\\wp_a.jpg` vs
    `c:/x/WP_A.JPG` → None; [mismatch_wp_b] `...\\wp_a.jpg` vs `...\\wp_b.jpg` → a message
    naming both paths."""
    compare = _ds().compare_readback
    if case == "equal_normcase":
        assert compare("C:\\X\\wp_a.jpg", "c:/x/WP_A.JPG") is None
    else:
        msg = compare("C:\\X\\wp_a.jpg", "C:\\X\\wp_b.jpg")
        assert msg and "wp_a.jpg" in msg and "wp_b.jpg" in msg, msg
