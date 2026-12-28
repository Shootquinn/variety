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

r"""Capture-and-restore wrapper for live desktop tests.

`preserved_desktop_state(items)` refuses to start when a snapshot from an earlier run exists
(`StaleSnapshot`), captures the desktop, refuses when `BackgroundType` is not 0 (a slideshow or
Spotlight desktop, which a restore of the picture path would not give back;
`DesktopStateMismatch`, nothing written), writes the snapshot atomically to
`snapshot_path()`, runs the body, then restores and verifies with types. Items:

- `wallpaper`: the SPI_GETDESKWALLPAPER path;
- `style`: `WallpaperStyle`, `TileWallpaper` under `HKCU\Control Panel\Desktop`;
- `run`: `Variety*` values under `HKCU\...\CurrentVersion\Run`;
- `history`: `BackgroundType`, `BackgroundHistoryPath0..4` under `HKCU\...\Explorer\Wallpapers`
  (Explorer's recent-images list; an SPI set may rewrite it, so it is written after the set).

Snapshot JSON: `{"wallpaper": str, "WallpaperStyle": [value, type], "TileWallpaper": [value,
type], "run": {name: [value, type]}, "history": {name: [value, type]}}`. A `run` or `history`
name absent at capture is deleted at restore. Restore steps run in `RESTORE_ORDER`, each
attempted whatever an earlier one raised; any step error or verify difference raises
`DesktopStateMismatch` (chained to a body exception) and keeps the snapshot for
`scripts\win\restore_desktop_state.py`. A verified restore deletes the snapshot, then its
directory when empty.

Reads and writes go through `winreg.<name>` and `_win32.user32()` at call time: the
mocked tests fake both, and the desktop guard sees every real call.
"""

import contextlib
import json
import os
import time
import winreg
from pathlib import Path

DESKTOP = "Control Panel\\Desktop"
RUN = "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
WALLPAPERS = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Wallpapers"
STYLE_NAMES = ("WallpaperStyle", "TileWallpaper")
HISTORY_NAMES = ("BackgroundType",) + tuple("BackgroundHistoryPath%d" % i for i in range(5))
RUN_PREFIX = "Variety"
ITEMS = ("wallpaper", "style", "run", "history")
# Restore order: the SPI set may push onto Explorer's history, so `history` comes after it.
RESTORE_ORDER = ("style", "run", "wallpaper", "history")
# Seconds to let Explorer handle the restore's WM_SETTINGCHANGE before writing `history` and
# again before the verify. The mocked tests set 0.
SETTLE_S = 1.0
ERROR_NO_MORE_ITEMS = 259
RESTORE_CMD = "py scripts\\win\\restore_desktop_state.py"

_TYPE_NAMES = {getattr(winreg, n): n for n in (
    "REG_NONE", "REG_SZ", "REG_EXPAND_SZ", "REG_BINARY", "REG_DWORD", "REG_MULTI_SZ",
    "REG_QWORD")}


class StaleSnapshot(RuntimeError):
    """A snapshot from an earlier run exists: it is the only record of the original state."""


class DesktopStateMismatch(AssertionError):
    """A restore step failed or a re-read differs from the capture (value or type)."""


def snapshot_path():
    return Path(os.environ["LOCALAPPDATA"]) / "variety-test" / "desktop_state.json"


def compare_readback(expected, found):
    """None when both paths are equal under normcase(normpath); else a message naming both."""
    if found is not None and _norm(expected) == _norm(found):
        return None
    return "read-back differs: expected %r, found %r" % (expected, found)


def _norm(p):
    return os.path.normcase(os.path.normpath(p))


def _fmt(pair):
    if pair is None:
        return "absent"
    value, typ = pair
    return "%r %s" % (value, _TYPE_NAMES.get(typ, "type %s" % typ))


# ------------------------------------------------------------------ reads


def _spi():
    from variety.platform.windows import _win32, wallpaper
    return _win32.user32(), wallpaper


def read_wallpaper():
    """SPI_GETDESKWALLPAPER; raises OSError on a 0 return."""
    import ctypes
    user32, wp = _spi()
    buf = ctypes.create_unicode_buffer(wp.MAX_PATH)
    if not user32.SystemParametersInfoW(wp.SPI_GETDESKWALLPAPER, wp.MAX_PATH, buf, 0):
        raise OSError(None, "SystemParametersInfoW(SPI_GETDESKWALLPAPER) failed", None,
                      ctypes.get_last_error())
    return buf.value


def _read_values(sub, names):
    """{name: [value, type]} for each name present; {} when the key is absent."""
    out = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ)
    except FileNotFoundError:
        return out
    try:
        for name in names:
            try:
                value, typ = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                continue
            out[name] = [value, typ]
    finally:
        winreg.CloseKey(key)
    return out


def _read_run():
    out = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_READ)
    except FileNotFoundError:
        return out
    try:
        i = 0
        while True:
            try:
                name, value, typ = winreg.EnumValue(key, i)
            except OSError as e:
                if getattr(e, "winerror", None) == ERROR_NO_MORE_ITEMS:
                    break
                raise
            if name.startswith(RUN_PREFIX):
                out[name] = [value, typ]
            i += 1
    finally:
        winreg.CloseKey(key)
    return out


def capture(items=ITEMS):
    """The current state of `items` in snapshot form."""
    state = {}
    if "wallpaper" in items:
        state["wallpaper"] = read_wallpaper()
    if "style" in items:
        style = _read_values(DESKTOP, STYLE_NAMES)
        for name in STYLE_NAMES:
            state[name] = style.get(name)
    if "run" in items:
        state["run"] = _read_run()
    if "history" in items:
        state["history"] = _read_values(WALLPAPERS, HISTORY_NAMES)
    return state


# ------------------------------------------------------------------ writes


def _write_values(sub, want, names):
    """Write each captured name with its type; delete a name in `names` absent from `want`."""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0,
                             winreg.KEY_READ | winreg.KEY_SET_VALUE)
    except FileNotFoundError:
        if want:
            raise
        return
    try:
        for name in names:
            if name in want:
                value, typ = want[name]
                winreg.SetValueEx(key, name, 0, typ, value)
            else:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
    finally:
        winreg.CloseKey(key)


def _restore_style(snap):
    want = {n: snap[n] for n in STYLE_NAMES if snap.get(n) is not None}
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP, 0, winreg.KEY_SET_VALUE)
    try:
        for name, (value, typ) in want.items():
            winreg.SetValueEx(key, name, 0, typ, value)
    finally:
        winreg.CloseKey(key)


def _restore_run(snap):
    want = snap["run"]
    names = set(_read_run()) | set(want)
    _write_values(RUN, want, sorted(names))


def _restore_wallpaper(snap):
    user32, wp = _spi()
    if not user32.SystemParametersInfoW(wp.SPI_SETDESKWALLPAPER, 0, snap["wallpaper"],
                                        wp.SPIF_UPDATEINIFILE | wp.SPIF_SENDCHANGE):
        import ctypes
        raise OSError(None, "SystemParametersInfoW(SPI_SETDESKWALLPAPER) failed for %r"
                      % snap["wallpaper"], None, ctypes.get_last_error())
    if SETTLE_S:
        time.sleep(SETTLE_S)


def _restore_history(snap):
    _write_values(WALLPAPERS, snap["history"], HISTORY_NAMES)


_STEPS = {"style": ("WallpaperStyle", _restore_style), "run": ("run", _restore_run),
          "wallpaper": ("wallpaper", _restore_wallpaper),
          "history": ("history", _restore_history)}


def _present(snap):
    """Restore steps whose item the snapshot holds."""
    keys = {"style": "WallpaperStyle", "run": "run", "wallpaper": "wallpaper",
            "history": "history"}
    return [s for s in RESTORE_ORDER if keys[s] in snap]


def restore(snap):
    """Run every restore step for the items in `snap`; return [(item, error message)]."""
    errors = []
    for step in _present(snap):
        label, fn = _STEPS[step]
        try:
            fn(snap)
        except Exception as e:  # noqa: BLE001 - every step runs; each error is reported
            errors.append((label, "%s: %s" % (type(e).__name__, e)))
    return errors


def verify(snap):
    """[(item, captured, found)] for every captured value that differs on re-read."""
    if SETTLE_S:
        time.sleep(SETTLE_S)
    items = [i for i, k in (("wallpaper", "wallpaper"), ("style", "WallpaperStyle"),
                            ("run", "run"), ("history", "history")) if k in snap]
    try:
        now = capture(items)
    except Exception as e:  # noqa: BLE001 - an unreadable state is a difference
        return [("re-read", "readable", "%s: %s" % (type(e).__name__, e))]
    diffs = []
    if "wallpaper" in snap and now["wallpaper"] != snap["wallpaper"]:
        diffs.append(("wallpaper", repr(snap["wallpaper"]), repr(now["wallpaper"])))
    for name in STYLE_NAMES:
        if name in snap and _pair(now.get(name)) != _pair(snap[name]):
            diffs.append((name, _fmt(_pair(snap[name])), _fmt(_pair(now.get(name)))))
    for item in ("run", "history"):
        if item not in snap:
            continue
        for name in sorted(set(snap[item]) | set(now[item])):
            a, b = _pair(snap[item].get(name)), _pair(now[item].get(name))
            if a != b:
                diffs.append(("%s %s" % (item, name), _fmt(a), _fmt(b)))
    return diffs


def _pair(v):
    return None if v is None else (v[0], v[1])


def mismatch_message(errors, diffs):
    lines = ["desktop state not restored (snapshot kept; run %s):" % RESTORE_CMD]
    lines += ["  %s: restore step failed: %s" % e for e in errors]
    lines += ["  %s: captured %s, found %s" % d for d in diffs]
    return "\n".join(lines)


# ------------------------------------------------------------------ snapshot


def write_snapshot(path, snap):
    """Exclusive create of `<path>.tmp`, write, flush, fsync, os.replace onto `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "x", encoding="utf-8") as f:
        json.dump(snap, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def delete_snapshot(path):
    """Delete the snapshot, then its directory when it holds nothing; a directory holding
    anything (a leftover `.tmp`) stays, with no error."""
    path.unlink()
    parent = path.parent
    if not any(parent.iterdir()):
        parent.rmdir()


def read_snapshot(path):
    """The snapshot dict; ValueError when it is not one."""
    snap = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(snap, dict):
        raise ValueError("snapshot is not an object")
    if "wallpaper" in snap and not isinstance(snap["wallpaper"], str):
        raise ValueError("wallpaper is not a string")
    for name in STYLE_NAMES:
        if name in snap and snap[name] is not None and not _is_pair(snap[name]):
            raise ValueError("%s is not [value, type]" % name)
    for item in ("run", "history"):
        if item in snap and not (isinstance(snap[item], dict)
                                 and all(_is_pair(v) for v in snap[item].values())):
            raise ValueError("%s is not {name: [value, type]}" % item)
    return snap


def _is_pair(v):
    return isinstance(v, list) and len(v) == 2 and isinstance(v[1], int)


def refuse_non_static(snap):
    """Raise DesktopStateMismatch when the captured (or current) `BackgroundType` is not 0."""
    if "history" in snap:
        bt = snap["history"].get("BackgroundType")
    else:
        bt = _read_values(WALLPAPERS, ("BackgroundType",)).get("BackgroundType")
    if bt is not None and bt[0] != 0:
        raise DesktopStateMismatch(
            "live run refused: BackgroundType is %s, not 0 (the desktop is not a static "
            "picture); set Personalization > Background to Picture first. No snapshot "
            "written, nothing changed" % _fmt(bt))


@contextlib.contextmanager
def preserved_desktop_state(items=ITEMS):
    """Capture `items`, refuse a non-static background, snapshot to disk, run the body,
    restore and verify (see module doc)."""
    path = snapshot_path()
    if path.exists():
        raise StaleSnapshot("snapshot from an earlier run exists: %s; restore it with %s "
                            "before any live run" % (path, RESTORE_CMD))
    snap = capture(items)
    refuse_non_static(snap)
    write_snapshot(path, snap)
    body_exc = None
    try:
        yield json.loads(json.dumps(snap))
    except BaseException as e:
        body_exc = e
        raise
    finally:
        errors = restore(snap)
        diffs = verify(snap)
        if errors or diffs:
            raise DesktopStateMismatch(mismatch_message(errors, diffs)) from body_exc
        delete_snapshot(path)
