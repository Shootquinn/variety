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

r"""ISS-01: the Inno Setup script `packaging/windows/variety.iss` read as text. No compiler
runs.

Interface under test:
- The script lives at `packaging\windows\variety.iss`. Sections `[Name]`; `key=value` lines in
  `[Setup]`; `;` starts a comment line; entry lines in `[Files]` and `[Icons]` are
  `Param: value; Param: "value"; ...` (Inno Setup's parameter form).
- `AppId={{<GUID>}`: Inno Setup doubles the opening brace of a literal brace;
  `build.APP_ID` is `{<GUID>}` with upper-case hex, the one source for the uninstall key
  `<APP_ID>_is1` (Inno Setup help, `topic_setup_appid`). The GUID is written once, in the
  `.iss`; `build.APP_ID` is read from the `.iss` text and `build.py` holds no GUID literal.
- No `OutputDir`: ISCC `/O<clone>\dist\installer` alone sets the output folder.
- `MinVersion=10.0`: the bundle carries no Universal CRT; Windows 10 and 11 ship it.
- `build.app_version()` returns `__version__` read from `variety_lib/varietyconfig.py:21`
  (text read; no import), the value `build.py` passes as `/DAppVersion=`
  (`test_build_stage2.py` [iscc_argv]).
- Relative paths in the script resolve from the script's folder (no `SourceDir`).
- The notices file is `dist\Variety\THIRD_PARTY_NOTICES.txt` (`notices_map.py --out`); the
  `[Files]` wildcard installs it to `{app}`.
"""

import importlib.util
import re
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
ISS = CLONE / "packaging" / "windows" / "variety.iss"
BUILD = CLONE / "packaging" / "windows" / "build.py"
CONFIG = CLONE / "variety_lib" / "varietyconfig.py"
GUID = re.compile(r"^\{[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\}$")
ANY_GUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _text():
    return ISS.read_text(encoding="utf-8-sig")


def _sections(text):
    """{section name (lower case): [line, ...]} without blank and `;` comment lines."""
    out, name = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"^\[([A-Za-z]+)\]$", line)
        if m:
            name = m.group(1).lower()
            out.setdefault(name, [])
        elif name and line and not line.startswith(";"):
            out[name].append(line)
    return out


def _setup(text):
    """`[Setup]` as {key (lower case): value}."""
    pairs = {}
    for line in _sections(text).get("setup", []):
        if "=" in line:
            k, v = line.split("=", 1)
            pairs[k.strip().lower()] = v.strip()
    return pairs


def _entry(line):
    """`Name: "a"; Filename: "b"` → {"name": "a", "filename": "b"}."""
    out = {}
    for part in line.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip().strip('"')
    return out


def _resolve(value):
    return (ISS.parent / value.replace("\\", "/")).resolve()


def _version():
    m = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', CONFIG.read_text(encoding="utf-8"),
                  re.M)
    return m.group(1)


def _build():
    spec = importlib.util.spec_from_file_location("build_for_iss", BUILD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_iss01_privileges():
    """[privileges] `PrivilegesRequired=lowest`; no `PrivilegesRequiredOverridesAllowed`."""
    text = _text()
    setup = _setup(text)
    assert setup.get("privilegesrequired") == "lowest", setup
    assert "privilegesrequiredoverridesallowed" not in setup, setup
    assert "privilegesrequiredoverridesallowed" not in text.lower()


def test_iss01_dir():
    r"""[dir] `DefaultDirName={localappdata}\Programs\Variety`."""
    setup = _setup(_text())
    assert setup.get("defaultdirname") == r"{localappdata}\Programs\Variety", setup


def test_iss01_appid():
    """[appid] `AppId={{GUID}` and `build.APP_ID` == `{GUID}` (one source); `build.py` holds no
    8-4-4-4-12 hex GUID."""
    setup = _setup(_text())
    build = _build()
    assert GUID.match(build.APP_ID), build.APP_ID
    assert setup.get("appid") == "{" + build.APP_ID, (setup.get("appid"), build.APP_ID)
    hits = ANY_GUID.findall(BUILD.read_text(encoding="utf-8"))
    assert hits == [], "GUID literal in build.py: %s" % hits


def _minversion_problems(text):
    """Problems of the `[Setup]` `MinVersion` value: it must be `10.0`."""
    value = _setup(text).get("minversion")
    return [] if value == "10.0" else ["MinVersion=%s, expected 10.0" % value]


def test_iss01_minversion():
    """[minversion] `MinVersion=10.0` (no Universal CRT ships; Windows 10 and 11 carry
    it). Known-bad in the node: the same text with `MinVersion=6.1` planted fails."""
    text = _text()
    assert _minversion_problems(text) == [], _minversion_problems(text)
    planted = re.sub(r"(?im)^MinVersion=.*$", "MinVersion=6.1", text)
    assert "MinVersion=6.1" in planted
    assert _minversion_problems(planted) == ["MinVersion=6.1, expected 10.0"]


def test_iss01_version():
    """[version] `AppVersion={#AppVersion}`; no literal version in the script; `build.py` reads
    the version from `varietyconfig.py`."""
    text = _text()
    setup = _setup(text)
    version = _version()
    assert setup.get("appversion") == "{#AppVersion}", setup
    assert version not in text, "literal version %s in the .iss" % version
    assert _build().app_version() == version


def test_iss01_output():
    r"""[output] no `OutputDir` key (ISCC `/O` alone sets the folder);
    `OutputBaseFilename=VarietySetup-{#AppVersion}`."""
    setup = _setup(_text())
    assert "outputdir" not in setup, setup
    assert setup.get("outputbasefilename") == "VarietySetup-{#AppVersion}", setup


def test_iss01_icons():
    r"""[icons] one entry `{userprograms}\Variety\Variety` → `{app}\Variety.exe`; none names
    `variety-cli.exe`."""
    lines = _sections(_text()).get("icons", [])
    assert len(lines) == 1, lines
    e = _entry(lines[0])
    assert e.get("name") == r"{userprograms}\Variety\Variety", e
    assert e.get("filename") == r"{app}\Variety.exe", e
    assert "variety-cli.exe" not in lines[0].lower()


def test_iss01_uninstall_run():
    """[uninstall_run] `[Code]` holds `CurUninstallStepChanged` naming the HKCU Run key, the
    value-name listing, the delete and the `Variety` prefix."""
    code = "\n".join(_sections(_text()).get("code", []))
    assert "CurUninstallStepChanged" in code, code[:200]
    body = code[code.index("CurUninstallStepChanged"):]
    assert RUN_KEY in body, "Run key not named"
    assert "HKEY_CURRENT_USER" in body or "HKCU" in body, "HKCU not named"
    assert "RegGetValueNames" in body, "no value-name listing"
    assert "RegDeleteValue" in body, "no value delete"
    assert "'Variety'" in body, "no Variety prefix literal"


def test_iss01_license_files():
    r"""[license_files] `LicenseFile` resolves to `dist\Variety\THIRD_PARTY_NOTICES.txt`;
    `[Files]` takes `dist\Variety\*` to `{app}` with `recursesubdirs`."""
    text = _text()
    setup = _setup(text)
    notices = (CLONE / "dist" / "Variety" / "THIRD_PARTY_NOTICES.txt").resolve()
    assert "licensefile" in setup and _resolve(setup["licensefile"]) == notices, setup
    files = [_entry(line) for line in _sections(text).get("files", [])]
    hits = [e for e in files if e.get("source", "").replace("/", "\\").endswith(r"dist\Variety\*")]
    assert len(hits) == 1, files
    e = hits[0]
    assert _resolve(e["source"][:-1]) == (CLONE / "dist" / "Variety").resolve(), e
    assert e.get("destdir") == "{app}", e
    assert "recursesubdirs" in e.get("flags", "").lower().split(), e
