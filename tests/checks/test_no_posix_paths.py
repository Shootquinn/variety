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

r"""NP-01: no POSIX paths in the Core-boundary list or the shipped `variety.conf`; zero and
known-bad cases.

Checker `scripts/checks/no_posix_paths.py [PATH ...]`: scans the given files,
or with no PATH the Core-boundary list (`boundary_files()` from the sibling `core_boundary.py`)
plus `variety/data/config/variety.conf`. In `.py` files it reads string constants (docstrings
excluded); in other files every line. A hit is a value matching `^/(usr|etc|home|tmp|var|opt|bin)/`
or containing `~/.config`. Exclusions are named in the script with reasons. Prints
`posix: <path>:<line>: <text>` per hit and exits 1 on any, else 0.
"""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
CHECKER = CLONE / "scripts" / "checks" / "no_posix_paths.py"
OPEN = "1e747dd"  # branch base of the Core-boundary work
CONF = "variety/data/config/variety.conf"


def _run(*paths):
    assert CHECKER.is_file(), "checker missing: %s" % CHECKER
    return subprocess.run([sys.executable, str(CHECKER), *map(str, paths)],
                          capture_output=True, text=True, cwd=CLONE, timeout=120)


def _hits(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("posix: ")]


def _scanned():
    sys.path.insert(0, str(CLONE / "scripts" / "checks"))
    try:
        from core_boundary import boundary_files
    finally:
        sys.path.pop(0)
    return [p.relative_to(CLONE).as_posix() for p in boundary_files()] + [CONF]


@pytest.mark.parametrize("case", ["zero", "fixture", "baseline"])
def test_np01_no_posix_paths(case, tmp_path):
    """NP-01: [zero] the tree at the commit → exit 0, no hit; [fixture] a fixture module
    holding `"/usr/share/backgrounds"` → 1 hit naming the file and line 2, exit 1; [baseline]
    the checker over `git show <open>:` copies of the scanned files → exit 1 (list printed)."""
    if case == "zero":
        r = _run()
        assert _hits(r) == [] and r.returncode == 0, (r.stdout, r.stderr)
    elif case == "fixture":
        bad = tmp_path / "bad_posix.py"
        bad.write_text('"""Docstring /usr/share/doc is not a constant."""\n'
                       'FOLDER = "/usr/share/backgrounds"\n', encoding="utf-8")
        r = _run(bad)
        hits = _hits(r)
        assert r.returncode == 1 and len(hits) == 1, (r.stdout, r.stderr)
        assert "bad_posix.py:2:" in hits[0], hits
    else:
        copies = []
        for rel in _scanned():
            r = subprocess.run(["git", "show", "%s:%s" % (OPEN, rel)], capture_output=True,
                               cwd=CLONE, timeout=60)
            if r.returncode != 0:
                continue  # file added after <open>
            dest = tmp_path / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.stdout)
            copies.append(dest)
        assert copies, "no baseline copies"
        r = _run(*copies)
        print("NP-01 [baseline] hits at %s:\n%s" % (OPEN, "\n".join(_hits(r))))
        assert r.returncode == 1 and _hits(r), (r.stdout, r.stderr)


# ---------------------------------------------------------------- CL-01

PARSER = CLONE / "variety" / "VarietyOptionParser.py"


def _help_strings():
    """{option: help text} for `--profile` and `--set-option` from the parser source (AST)."""
    found = {}
    for node in ast.walk(ast.parse(PARSER.read_text(encoding="utf-8"))):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_option" and node.args
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value in ("--profile", "--set-option")):
            continue
        for k in node.keywords:
            if k.arg == "help":
                found[node.args[0].value] = "".join(
                    n.value for n in ast.walk(k.value)
                    if isinstance(n, ast.Constant) and isinstance(n.value, str))
    return found


def test_cl01_cli_help():
    """CL-01: `--profile` and `--set-option` help holds no `~/.config`;
    `no_posix_paths.EXCLUSIONS` holds no `VarietyOptionParser.py` key; NP-01 [zero] still 0."""
    helps = _help_strings()
    assert set(helps) == {"--profile", "--set-option"}, helps
    assert all("~/.config" not in h for h in helps.values()), helps
    sys.path.insert(0, str(CLONE / "scripts" / "checks"))
    try:
        import no_posix_paths
    finally:
        sys.path.pop(0)
    keys = [k for k in no_posix_paths.EXCLUSIONS if k[0] == "variety/VarietyOptionParser.py"]
    assert keys == [], keys
    r = _run()
    assert _hits(r) == [] and r.returncode == 0, (r.stdout, r.stderr)


# ---------------------------------------------------------------- NP-02

TEXTS = "variety/Texts.py"


def test_np03_texts_tip():
    """NP-03 (`variety/Texts.py:82`): no tip of `Texts.TIPS` holds
    `~/.config`; the tip on `favorite_quotes.txt` names
    `{PROFILE_PATH}pluginconfig/quotes/`, the placeholder the sentence before it uses
    (upstream `variety/PreferencesVarietyDialog.py:335-342` substitutes it);
    `no_posix_paths.EXCLUSIONS` holds no key for `variety/Texts.py`; the checker over the
    tree exits 0 with no hit."""
    from variety import Texts

    assert [tip for tip in Texts.TIPS if "~/.config" in tip] == []
    tips = [tip for tip in Texts.TIPS if "favorite_quotes.txt" in tip]
    assert len(tips) == 1, tips
    assert "{PROFILE_PATH}pluginconfig/quotes/" in tips[0], tips[0]
    assert tips[0].count("{PROFILE_PATH}") == 2, tips[0]
    sys.path.insert(0, str(CLONE / "scripts" / "checks"))
    try:
        import no_posix_paths
    finally:
        sys.path.pop(0)
    assert [k for k in no_posix_paths.EXCLUSIONS if k[0] == TEXTS] == []
    r = _run()
    assert _hits(r) == [] and r.returncode == 0, (r.stdout, r.stderr)


LEGACY = "variety/plugins/builtin/display_modes/LegacyDisplayModesPlugin.py"


def test_np02_legacy_mode_text(tmp_path, monkeypatch):
    """NP-02 (`LegacyDisplayModesPlugin.py:23-24`; `scripts/checks/no_posix_paths.py:
    31-34`): no string constant of the plugin module holds `~/.config`;
    `no_posix_paths.EXCLUSIONS` holds no key for the module; the checker over the tree
    exits 0 with no hit; the description the Wallpaper tab shows for the mode `os` names
    the `scripts` folder of the profile in use (`variety.profile.get_profile_path()`)."""
    import variety.profile as profile_module

    source = (CLONE / LEGACY).read_text(encoding="utf-8")
    constants = [n.value for n in ast.walk(ast.parse(source))
                 if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert [c for c in constants if "~/.config" in c] == []
    sys.path.insert(0, str(CLONE / "scripts" / "checks"))
    try:
        import no_posix_paths
    finally:
        sys.path.pop(0)
    assert [k for k in no_posix_paths.EXCLUSIONS if k[0] == LEGACY] == []
    r = _run()
    assert _hits(r) == [] and r.returncode == 0, (r.stdout, r.stderr)
    profile = (tmp_path / "np02 profile").as_posix() + "/"
    monkeypatch.setattr(profile_module, "__profile_path", profile)
    from variety.plugins.builtin.display_modes.LegacyDisplayModesPlugin import (
        LegacyDisplayModesPlugin,
    )

    modes = LegacyDisplayModesPlugin().display_modes()
    assert [m.id for m in modes] == ["os"], modes
    text = modes[0].description.replace("\\", "/")
    assert "~" not in text and profile + "scripts" in text, text
