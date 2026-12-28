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

r"""BS-01: build stage 1 of `packaging/windows/build.py`.

Interface:
- `build.CLONE`: the clone root every step reads (`po\`, `vendor\imagemagick\`, the spec) and
  writes (`variety\locale\`, `dist\`); the nodes set it to a fixture clone.
- `build.run_pyinstaller(argv)`: the one in-process PyInstaller call
  (`PyInstaller.__main__.run(argv)`); the nodes replace it with a recorder.
- `build.stage1(work)`: the stage 1 steps of the `build.py` docstring in order; raises
  `build.BuildError` (message naming the cause) on a `work` inside `CLONE` before any step,
  and on a missing `magick.exe`, `LICENSE.txt` or `NOTICE.txt`, naming each. `TEMP` and `TMP`
  are set under `work` for the PyInstaller call and restored after.
- `.mo` output `CLONE\variety\locale\<lang>\LC_MESSAGES\variety.mo` by
  `packaging\windows\msgfmt.py`; dist `CLONE\dist\Variety`.
"""

import importlib.util
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from tests.checks._po import entry, po_text, read_mo

REAL_CLONE = Path(__file__).resolve().parents[2]
SCRIPT = REAL_CLONE / "packaging" / "windows" / "build.py"
MAGICK = ("magick.exe", "LICENSE.txt", "NOTICE.txt")


def _load():
    spec = importlib.util.spec_from_file_location("build_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fixture_clone(root, magick=MAGICK):
    (root / "po").mkdir(parents=True)
    (root / "po" / "de.po").write_text(po_text(entry("Open", "Öffnen")), encoding="utf-8")
    (root / "po" / "fr.po").write_text(po_text(entry("Open", "Ouvrir")), encoding="utf-8")
    (root / "po" / "variety.pot").write_text(po_text(entry("Open", "")), encoding="utf-8")
    (root / "packaging" / "windows").mkdir(parents=True)
    (root / "packaging" / "windows" / "variety.spec").write_text("# fixture\n", encoding="utf-8")
    (root / "variety").mkdir()
    im = root / "vendor" / "imagemagick"
    im.mkdir(parents=True)
    for name in magick:
        (im / name).write_bytes(name.encode())
    stale = root / "dist" / "Variety" / "stale.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("old", encoding="utf-8")
    return root


@pytest.fixture
def rig(tmp_path, monkeypatch):
    """(build module, fixture clone, work folder, recorded calls)."""
    build = _load()
    clone = _fixture_clone(tmp_path / "clone")
    work = tmp_path / "work"
    calls = []

    def recorder(argv):
        calls.append({"argv": list(argv), "cwd": Path(os.getcwd()),
                      "TEMP": os.environ.get("TEMP"), "TMP": os.environ.get("TMP"),
                      "stale": (clone / "dist" / "Variety" / "stale.txt").exists()})
        (clone / "dist" / "Variety" / "_internal").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(build, "CLONE", clone)
    monkeypatch.setattr(build, "run_pyinstaller", recorder)
    return build, clone, work, calls


def _after(argv, flag):
    assert flag in argv, (flag, argv)
    return argv[argv.index(flag) + 1]


def test_bs01_argv(rig):
    """[argv] spec path, `--noconfirm`, `--clean`, `--workpath <work>\\pyi_work`,
    `--distpath dist`; TEMP and TMP under `<work>` during the call and restored after;
    `dist\\Variety` removed before it."""
    build, clone, work, calls = rig
    before = (os.environ.get("TEMP"), os.environ.get("TMP"))
    build.stage1(work)
    assert (os.environ.get("TEMP"), os.environ.get("TMP")) == before, "TEMP/TMP not restored"
    assert len(calls) == 1, calls
    c = calls[0]
    argv, cwd = c["argv"], c["cwd"]
    spec = clone / "packaging" / "windows" / "variety.spec"
    assert any((cwd / a).resolve() == spec.resolve() for a in argv if a.endswith(".spec")), argv
    assert "--noconfirm" in argv and "--clean" in argv, argv
    assert Path(_after(argv, "--workpath")) == work / "pyi_work", argv
    assert (cwd / _after(argv, "--distpath")).resolve() == (clone / "dist").resolve(), argv
    for name in ("TEMP", "TMP"):
        assert c[name] and Path(c[name]).resolve().is_relative_to(work.resolve()), c
    assert c["stale"] is False, "dist\\Variety not removed before PyInstaller"


def test_bs01_work_in_clone(rig):
    """[work_in_clone] a `--work` inside the clone → BuildError before any step."""
    build, clone, _work, calls = rig
    with pytest.raises(build.BuildError):
        build.stage1(clone / "build_work")
    assert calls == []
    assert not (clone / "variety" / "locale").exists()
    assert (clone / "dist" / "Variety" / "stale.txt").exists()


def test_bs01_mo(rig):
    """[mo] two fixture `.po` → two `.mo` at `variety\\locale\\<lang>\\LC_MESSAGES\\variety.mo`."""
    build, clone, work, _calls = rig
    build.stage1(work)
    locale = clone / "variety" / "locale"
    found = sorted(p.relative_to(locale).as_posix() for p in locale.rglob("*.mo"))
    assert found == ["de/LC_MESSAGES/variety.mo", "fr/LC_MESSAGES/variety.mo"], found
    assert read_mo(locale / "de" / "LC_MESSAGES" / "variety.mo").gettext("Open") == "Öffnen"


def test_bs01_magick_copy(rig):
    """[magick_copy] `vendor\\imagemagick` → `dist\\Variety\\imagemagick\\` with the three files."""
    build, clone, work, _calls = rig
    build.stage1(work)
    dest = clone / "dist" / "Variety" / "imagemagick"
    for name in MAGICK:
        assert (dest / name).read_bytes() == name.encode(), name


@pytest.mark.parametrize("missing", ["NOTICE.txt", "LICENSE.txt"])
def test_bs01_magick_missing(missing, rig):
    """[magick_missing] a file absent from `vendor\\imagemagick` → BuildError naming it."""
    build, clone, work, _calls = rig
    (clone / "vendor" / "imagemagick" / missing).unlink()
    with pytest.raises(build.BuildError) as info:
        build.stage1(work)
    assert missing in str(info.value), str(info.value)


def _readonly_tree(root):
    """A tree with a read-only directory holding a read-only file (a locale tree
    `build.remove_tree` has to delete)."""
    sub = root / "LC_MESSAGES"
    sub.mkdir(parents=True)
    (sub / "variety.mo").write_bytes(b"mo")
    os.chmod(sub / "variety.mo", stat.S_IREAD)
    os.chmod(sub, stat.S_IREAD)
    os.chmod(root, stat.S_IREAD)
    return root


def test_bs01_readonly_delete(tmp_path):
    """[readonly_delete] `build.remove_tree` deletes a tree whose directories and file
    carry the read-only attribute; control: `shutil.rmtree` without a handler raises
    `PermissionError` on the same planted tree."""
    build = _load()
    control = _readonly_tree(tmp_path / "control" / "bg")
    with pytest.raises(PermissionError):
        shutil.rmtree(control)
    target = _readonly_tree(tmp_path / "locale" / "bg")
    build.remove_tree(target)
    assert not target.exists()
    build.remove_tree(control)
    assert not control.exists()


def test_bs01_pyinstaller_path(rig):
    """[pyinstaller_path] PATH during the PyInstaller call holds only the venv Scripts
    folder, the base interpreter folder and its DLLs folder, System32 and the Windows folder;
    the agent PATH is restored after."""
    build, clone, work, _calls = rig
    seen = []

    def recorder(argv):
        seen.append(os.environ.get("PATH"))
        (clone / "dist" / "Variety").mkdir(parents=True, exist_ok=True)

    build.run_pyinstaller = recorder
    before = os.environ.get("PATH")
    build.stage1(work)
    assert os.environ.get("PATH") == before, "PATH not restored"
    root = os.environ["SystemRoot"]
    want = [str(Path(sys.prefix) / "Scripts"), str(Path(sys.base_prefix)),
            str(Path(sys.base_prefix) / "DLLs"), str(Path(root) / "System32"), root]
    assert len(seen) == 1, seen
    assert [os.path.normcase(os.path.normpath(p)) for p in seen[0].split(os.pathsep)] == \
        [os.path.normcase(os.path.normpath(p)) for p in want], seen[0]
