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

r"""The GTK and D-Bus detector `scripts/checks/ac10_grep.py`: GTK and D-Bus
packages and paths absent from the requirements, the venv and the frozen output; zero and
known-bad lines.

Interface:
- `ac10_grep.main(argv) -> int` for `[--requirements PATH]... [--venv] [--dist DIR]`. Exit 1
  with one line `hit: <source>: <entry>` per hit and `hits: <n>`; exit 0 with `hits: 0`.
- Package targets `pygobject`, `pycairo`, `dbus-python`, matched on the PEP 503 normalized
  name. `--requirements` reads a requirements file (one requirement a line, `#` comments,
  `-r` lines skipped) or, when the file name is `pyproject.toml`, its
  `project.dependencies`. `--venv` reads `importlib.metadata.distributions()` of the running
  interpreter (no subprocess).
- Path targets `gi`, `cairo`, `dbus`, `_gi`, `_dbus_bindings`: `ac10_grep.path_hit(relpath)
  -> bool` is True when a path component equals a target, or a `.py`, `.pyc`, `.pyd` or
  `.dll` component's text before its first `.` equals a target.
- `--dist DIR` walks every file under DIR. Without `--dist`, `ac10_grep.DEFAULT_DIST`
  (`<clone>\dist\Variety\_internal`) is read when present, with the line `dist: <path>`;
  when absent the line is `dist: not present`.
"""

import importlib.util
import subprocess
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "checks" / "ac10_grep.py"
REQS = ("requirements-windows.txt", "requirements-core.txt", "requirements-dev-windows.txt")
UPSTREAM = "07dab4c"

NEAR_MISS = ("PySide6/plugins/imageformats/qgif.dll", "magic/x.py", "logic.pyd",
             "dbusmenu-qt.dll")
CLEAN = ("PySide6/Qt6Core.dll", "variety/data/media/variety.svg", "python314.dll",
         "base_library.zip")
PKG = ("PyGObject==3.50", "pycairo", "dbus_python")
PATHS = ("gi/overrides/Gtk.pyc", "cairo/__init__.pyc", "dbus/bus.pyc",
         "_gi.cp314-win_amd64.pyd", "_dbus_bindings.pyd")


def _load():
    spec = importlib.util.spec_from_file_location("ac10_grep_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tree(root, relpaths):
    for rel in relpaths:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    return root


def _run(module, argv, capsys):
    rc = module.main(argv)
    return rc, capsys.readouterr().out


def test_a10_zero_real(capsys):
    """[zero_real] the three requirement files and `--venv` → exit 0, `hits: 0`."""
    ac10 = _load()
    argv = []
    for name in REQS:
        argv += ["--requirements", str(CLONE / name)]
    rc, out = _run(ac10, argv + ["--venv"], capsys)
    assert rc == 0 and "hits: 0" in out.splitlines(), out


def test_a10_near_miss(tmp_path, capsys):
    """[near_miss] qgif.dll, magic/x.py, logic.pyd, dbusmenu-qt.dll → exit 0."""
    ac10 = _load()
    dist = _tree(tmp_path / "_internal", NEAR_MISS)
    rc, out = _run(ac10, ["--dist", str(dist)], capsys)
    assert rc == 0 and "hits: 0" in out.splitlines(), out


@pytest.mark.parametrize("entry", PKG)
def test_a10_pkg(entry, tmp_path, capsys):
    """[pkg] a planted requirement line → exit 1, one `hit:` line naming it."""
    ac10 = _load()
    req = tmp_path / "requirements-planted.txt"
    req.write_text("requests\n%s\n" % entry, encoding="utf-8")
    rc, out = _run(ac10, ["--requirements", str(req)], capsys)
    hits = [ln for ln in out.splitlines() if ln.startswith("hit: ")]
    assert rc == 1 and len(hits) == 1 and entry in hits[0], out
    assert "hits: 1" in out.splitlines(), out


@pytest.mark.parametrize("rel", PATHS)
def test_a10_path(rel, tmp_path, capsys):
    """[path] a planted path component under `--dist` → exit 1, one `hit:` line naming it."""
    ac10 = _load()
    dist = _tree(tmp_path / "_internal", CLEAN + (rel,))
    rc, out = _run(ac10, ["--dist", str(dist)], capsys)
    hits = [ln for ln in out.splitlines() if ln.startswith("hit: ")]
    assert rc == 1 and len(hits) == 1, out
    assert Path(rel).name in hits[0], hits


def test_a10_baseline(tmp_path, capsys):
    """[baseline] upstream pyproject.toml (`git show 07dab4c:pyproject.toml`) → 3 hits."""
    ac10 = _load()
    text = subprocess.run(["git", "-C", str(CLONE), "show", UPSTREAM + ":pyproject.toml"],
                          capture_output=True, text=True, check=True).stdout
    path = tmp_path / "pyproject.toml"
    path.write_text(text, encoding="utf-8")
    rc, out = _run(ac10, ["--requirements", str(path)], capsys)
    hits = [ln for ln in out.splitlines() if ln.startswith("hit: ")]
    assert rc == 1 and len(hits) == 3, out
    joined = "\n".join(hits).lower()
    for name in ("pygobject", "pycairo", "dbus-python"):
        assert name in joined, (name, hits)


def test_a10_in_process(monkeypatch, capsys):
    """[in_process] `--venv` with `subprocess.run` and `subprocess.Popen` replaced by raisers
    → exit 0 (no pip call). The script loads after the patch, so a module-level
    `from subprocess import run` binds the raiser."""

    def raiser(*a, **k):
        raise AssertionError("ac10_grep started a process: %r" % (a,))

    monkeypatch.setattr(subprocess, "run", raiser)
    monkeypatch.setattr(subprocess, "Popen", raiser)
    ac10 = _load()
    rc, out = _run(ac10, ["--venv"], capsys)
    assert rc == 0 and "hits: 0" in out.splitlines(), out


def test_a10_dist_absent(monkeypatch, tmp_path, capsys):
    """[dist_absent] no `--dist`, DEFAULT_DIST absent → `dist: not present`, exit 0."""
    ac10 = _load()
    monkeypatch.setattr(ac10, "DEFAULT_DIST", tmp_path / "no_such" / "_internal")
    rc, out = _run(ac10, ["--requirements", str(CLONE / REQS[0])], capsys)
    assert rc == 0 and "dist: not present" in out.splitlines(), out


def test_a10_dist_present(monkeypatch, tmp_path, capsys):
    """[dist_present] no `--dist`, DEFAULT_DIST a clean fixture `_internal` → read
    (`dist: <path>`), exit 0; the same tree with a planted `gi` file → exit 1."""
    ac10 = _load()
    dist = _tree(tmp_path / "_internal", CLEAN)
    monkeypatch.setattr(ac10, "DEFAULT_DIST", dist)
    rc, out = _run(ac10, ["--requirements", str(CLONE / REQS[0])], capsys)
    lines = out.splitlines()
    assert rc == 0 and "hits: 0" in lines, out
    assert any(ln.startswith("dist: ") and str(dist) in ln for ln in lines), out
    _tree(dist, ("gi/__init__.pyc",))
    rc, out = _run(ac10, ["--requirements", str(CLONE / REQS[0])], capsys)
    assert rc == 1, out
