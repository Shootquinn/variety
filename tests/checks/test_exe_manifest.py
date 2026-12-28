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

r"""MFR-01: the manifest reader `scripts/checks/exe_manifest.py` (Qt
`qwindowscontext.cpp:424-447`).

Interface:
- `exe_manifest.read_manifest(path) -> str | None`: the text of the file's first RT_MANIFEST
  (type 24) resource through `LoadLibraryExW` (`LOAD_LIBRARY_AS_DATAFILE |
  LOAD_LIBRARY_AS_IMAGE_RESOURCE`), `FindResourceW`, `LoadResource`, `SizeofResource`; None
  when the file has none.
- `exe_manifest.verdict(text) -> {"dpiAware", "dpiAwareness", "effective", "verdict"}` for a
  manifest text or None: `dpiAwareness` when present (first known value of its list), else
  `dpiAware` (`true` → System, `true/pm` or `per monitor` → PerMonitor), else `none`;
  `verdict` `OK` for `none` or `PerMonitorV2`, else `CONFLICT`.
- `exe_manifest.main(argv) -> int` for `<exe>`: prints `manifest: none` when absent, and the
  lines `dpiAware: ...`, `dpiAwareness: ...`, `effective: ...`, `verdict: ...`; exit 1 on
  CONFLICT, else 0.

Fixture files: `.venv\Scripts\
python.exe` holds one RT_MANIFEST (id 1, 1,499 bytes, no DPI entry); `.venv\Lib\
site-packages\shiboken6\vcruntime140.dll` holds none.
"""

import importlib.util
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "checks" / "exe_manifest.py"
WITH_MANIFEST = CLONE / ".venv" / "Scripts" / "python.exe"
NO_MANIFEST = CLONE / ".venv" / "Lib" / "site-packages" / "shiboken6" / "vcruntime140.dll"

ASM = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
       '<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">'
       '<application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>%s'
       '</windowsSettings></application></assembly>')
PMV2 = ('<dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">'
        'PerMonitorV2</dpiAwareness>')
SYSTEM = '<dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware>'


def _load():
    spec = importlib.util.spec_from_file_location("exe_manifest_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mfr01_read():
    """[read] `.venv\\Scripts\\python.exe` → manifest text holding `<assembly`."""
    em = _load()
    if not WITH_MANIFEST.is_file():
        pytest.skip("no project venv")
    text = em.read_manifest(str(WITH_MANIFEST))
    assert text is not None and "<assembly" in text, text


@pytest.mark.parametrize("body, effective, want", [
    ("", "none", "OK"),
    (PMV2, "PerMonitorV2", "OK"),
    (SYSTEM, "System", "CONFLICT"),
], ids=["none", "pmv2", "dpiaware_true"])
def test_mfr01_verdict(body, effective, want):
    """[verdict] none → OK; `<dpiAwareness>PerMonitorV2</dpiAwareness>` → OK;
    `<dpiAware>true</dpiAware>` alone → CONFLICT."""
    em = _load()
    v = em.verdict(ASM % body)
    assert v["effective"] == effective and v["verdict"] == want, v


def test_mfr01_no_manifest(capsys):
    """[no_manifest] a DLL with no RT_MANIFEST → `manifest: none`, verdict OK, exit 0."""
    em = _load()
    if not NO_MANIFEST.is_file():
        pytest.skip("no project venv")
    assert em.read_manifest(str(NO_MANIFEST)) is None
    rc = em.main([str(NO_MANIFEST)])
    lines = capsys.readouterr().out.splitlines()
    assert rc == 0 and "manifest: none" in lines and "verdict: OK" in lines, lines
