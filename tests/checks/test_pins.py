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

"""PIN-01, PPM-01: requirement pins and platform markers.

PIN-01 reads the three requirement files and the running interpreter's distributions through
`importlib.metadata` (no `pip` call). The runtime direct set is the nine
distributions below; the runtime file holds their closure over `importlib.metadata.requires()`
with markers evaluated for this interpreter and no extras (17). PPM-01 reads
`pyproject.toml` `project.dependencies` with `packaging.requirements.Requirement`.
"""

import importlib.metadata
import re
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement

CLONE = Path(__file__).resolve().parents[2]
WINDOWS = CLONE / "requirements-windows.txt"
CORE = CLONE / "requirements-core.txt"
DEV = CLONE / "requirements-dev-windows.txt"
WHEELHOUSE = CLONE / "vendor" / "wheelhouse"

DIRECT = ("beautifulsoup4", "lxml", "configobj", "requests", "pillow", "httplib2", "packaging",
          "PySide6_Essentials", "pyexiv2")
TOOLKIT = ("pyside6-essentials", "shiboken6")
DEV_PINS = {
    "pytest": "9.2.0",
    "pytest-timeout": "2.4.0",
    "pylint": "4.1.5",
    "pyinstaller": "6.22.3",
    "pyinstaller-hooks-contrib": "2026.10",
    "winrt-runtime": "4.2.1",
    "winrt-windows-system-userprofile": "4!10.0.28000.2957",
    "winrt-windows-storage": "4!10.0.28000.2957",
}
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+)$")
WIN_MARKER = 'sys_platform == "win32"'


def _norm(name):
    """PEP 503 normalized name."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _lines(path):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def _pins(path):
    """{normalized name: version} of a file whose every line is a pin; asserts the form."""
    pins = {}
    for line in _lines(path):
        if line.startswith("-r "):
            continue
        m = PIN.match(line)
        assert m, "%s: not name==version: %r" % (path.name, line)
        pins[_norm(m.group(1))] = m.group(2)
    return pins


def _closure(direct):
    """Normalized names of `direct` and every distribution they require, markers evaluated
    for this interpreter with no extras."""
    seen, todo = set(), [_norm(n) for n in direct]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for spec in importlib.metadata.requires(name) or []:
            req = Requirement(spec)
            if req.marker is not None and not req.marker.evaluate({"extra": ""}):
                continue
            todo.append(_norm(req.name))
    return seen


def test_pin01_windows():
    """PIN-01 [windows]: every non-comment line of requirements-windows.txt is name==version;
    the name set equals the closure of the direct set (17)."""
    pins = _pins(WINDOWS)
    want = _closure(DIRECT)
    assert len(want) == 17, sorted(want)
    assert set(pins) == want, (sorted(set(pins) - want), sorted(want - set(pins)))


def test_pin01_core():
    """PIN-01 [core]: requirements-core.txt = the windows set less PySide6_Essentials and
    shiboken6, each pinned to the same version (15)."""
    win = _pins(WINDOWS)
    core = _pins(CORE)
    want = {n: v for n, v in win.items() if n not in TOOLKIT}
    assert len(want) == 15 and core == want, (sorted(core), sorted(want))


def test_pin01_dev():
    """PIN-01 [dev]: the dev file is `-r requirements-windows.txt` plus the eight pins."""
    lines = _lines(DEV)
    assert lines and lines[0] == "-r requirements-windows.txt", lines[:1]
    assert _pins(DEV) == DEV_PINS, _pins(DEV)
    assert len(lines) == 1 + len(DEV_PINS), lines


def test_pin01_venv_match():
    """PIN-01 [venv_match]: each pin of the windows and dev files equals
    `importlib.metadata.version(name)` in this interpreter."""
    pins = dict(_pins(WINDOWS))
    pins.update(_pins(DEV))
    assert len(pins) == 17 + len(DEV_PINS), sorted(pins)
    wrong = {n: (v, importlib.metadata.version(n)) for n, v in pins.items()
             if importlib.metadata.version(n) != v}
    assert wrong == {}, wrong


def test_pin01_wheelhouse():
    """PIN-01 [wheelhouse]: each core pin has `vendor/wheelhouse/<name>-<version>-*.whl`
    (wheel names compared normalized); skipped when vendor/wheelhouse is absent."""
    if not WHEELHOUSE.is_dir():
        pytest.skip("vendor/wheelhouse absent")
    core = _pins(CORE)
    assert len(core) == 15, sorted(core)
    have = set()
    for whl in WHEELHOUSE.glob("*.whl"):
        name, version = whl.name.split("-")[:2]
        have.add((_norm(name), version))
    missing = sorted((n, v) for n, v in core.items() if (n, v) not in have)
    assert missing == [], missing


def _dependencies():
    data = tomllib.loads((CLONE / "pyproject.toml").read_text(encoding="utf-8"))
    return [Requirement(s) for s in data["project"]["dependencies"]]


def test_ppm01_win32():
    """PPM-01 [win32]: project.dependencies holds PySide6_Essentials and pyexiv2, each with
    the marker `sys_platform == "win32"`, True for {"sys_platform": "win32"}."""
    reqs = {_norm(r.name): r for r in _dependencies()}
    for name in ("pyside6-essentials", "pyexiv2"):
        assert name in reqs, (name, sorted(reqs))
        marker = reqs[name].marker
        assert marker is not None and str(marker) == WIN_MARKER, (name, marker)
        assert marker.evaluate({"sys_platform": "win32"}) is True, name


def test_ppm01_other():
    """PPM-01 [other]: both evaluate False for linux; the seven other entries carry no marker
    and no `==`."""
    reqs = {_norm(r.name): r for r in _dependencies()}
    for name in ("pyside6-essentials", "pyexiv2"):
        assert name in reqs, (name, sorted(reqs))
        assert reqs[name].marker.evaluate({"sys_platform": "linux"}) is False, name
    others = [r for n, r in reqs.items() if n not in ("pyside6-essentials", "pyexiv2")]
    assert len(others) == 7, [r.name for r in others]
    for r in others:
        assert r.marker is None and "==" not in str(r.specifier), str(r)
