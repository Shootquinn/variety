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

r"""PF-01..PF-04, PK-01: profile roots (DELTAS DL-9).

Behavior under test:
- `set_profile_path(p, *, default=None, profiles=None)`: falsy `p` → `default` (None →
  upstream `~/.config/variety/`). `p` is a path when `os.path.isabs(p)` or it holds `/` or
  `os.sep`; otherwise a name → `profiles.rstrip("/\\") + "/" + p` (None → upstream
  `~/.config/variety-profiles`). A trailing `/` is appended unless the value ends in `/` or
  `\`. Every call sets the profile path and both roots.
- `is_default_profile()` compares the profile path against the `default` of the last call
  by key: `_profile_key(p)` = `normcase(abspath(expanduser(p)))`, the formula of
  `variety.platform.base.profile_key`.
- `variety/profile.py` imports nothing from `variety.platform`.

The `profile_globals` fixture saves every module-level value of `variety.profile` that is
not a function, class or module, and puts each back after the test.
"""

import ast
import os
import types
from pathlib import Path

import pytest

from variety import profile
from variety.platform import base

CLONE = Path(__file__).resolve().parents[2]
PROFILE_PY = CLONE / "variety" / "profile.py"

D = r"X:\Roaming\variety"
P = r"X:\Roaming\variety-profiles"


@pytest.fixture(autouse=True)
def profile_globals():
    saved = {k: v for k, v in vars(profile).items()
             if not (k.startswith("__") and k.endswith("__"))
             and not isinstance(v, (types.FunctionType, types.ModuleType, type))}
    yield
    for k, v in saved.items():
        setattr(profile, k, v)


# ---------------------------------------------------------------- PF-01


def test_pf01_relative_separator_path_is_path():
    """PF-01 (DELTAS DL-9): a relative value holding the native separator is a path;
    upstream reads it as a name under ~/.config/variety-profiles."""
    profile.set_profile_path("p\\q")
    assert profile.get_profile_path(expanded=False) == "p\\q/"


# ---------------------------------------------------------------- PF-02


@pytest.mark.parametrize("case", ["name_profiles", "none_default", "is_default", "no_keywords"])
def test_pf02_keyword_roots(case):
    """PF-02 (upstream raises `TypeError` on the keywords): [name_profiles] a name lands under `profiles`;
    [none_default] None lands on `default`; [is_default] `is_default_profile()` follows the
    stored `default`; [no_keywords] a call without keywords restores the upstream roots (the
    frozen GTK shell and CHAR call without them)."""
    if case == "name_profiles":
        profile.set_profile_path("work", default=D, profiles=P)
        assert profile.get_profile_path(expanded=False) == P + "/work/"
    elif case == "none_default":
        profile.set_profile_path(None, default=D, profiles=P)
        assert profile.get_profile_path(expanded=False) == D + "/"
    elif case == "is_default":
        profile.set_profile_path(None, default=D, profiles=P)
        first = profile.is_default_profile()
        profile.set_profile_path("work", default=D, profiles=P)
        assert (first, profile.is_default_profile()) == (True, False)
    else:
        profile.set_profile_path("work", default=D, profiles=P)
        profile.set_profile_path("work")
        named = profile.get_profile_path(expanded=False)
        profile.set_profile_path(None, default=D, profiles=P)
        profile.set_profile_path(None)
        assert (named, profile.get_profile_path(expanded=False), profile.is_default_profile()) == (
            "~/.config/variety-profiles/work/", "~/.config/variety/", True)


# ---------------------------------------------------------------- PF-03 (commit 3)


def _platform_imports(source):
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names
                      if a.name == "variety.platform" or a.name.startswith("variety.platform.")]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module == "variety.platform" or node.module.startswith("variety.platform."):
                found.append(node.module)
            elif node.module == "variety":
                found += ["variety." + a.name for a in node.names if a.name == "platform"]
    return found


def test_pf03_profile_is_platform_free():
    """PF-03 (invariant; known-bad: a planted `from variety.platform import get_platform`
    in a scratch copy fails): no import of variety.platform."""
    assert _platform_imports(PROFILE_PY.read_bytes()) == []


# ---------------------------------------------------------------- PF-04, PK-01


@pytest.mark.parametrize("case", ["case", "relative", "trailing_sep"])
def test_pf04_default_profile_by_key(case, tmp_path, monkeypatch):
    """PF-04 ([case], [relative] differ from upstream; [trailing_sep] invariant): a path
    naming the default folder is the default profile, whatever its letter case, relative
    form or trailing separator (upstream compared `normpath`, case-sensitive)."""
    d = str(tmp_path / "variety") + os.sep
    if case == "case":
        p = d.upper()
    elif case == "relative":
        monkeypatch.chdir(tmp_path)
        p = "variety" + os.sep
    else:
        p = d.rstrip(os.sep)
    profile.set_profile_path(p, default=d, profiles=str(tmp_path / "variety-profiles"))
    assert profile.is_default_profile(), (p, d)


def test_pk01_one_key_formula():
    """PK-01: `profile._profile_key` equals
    `platform.base.profile_key` over a table, so the two homes cannot drift."""
    inputs = ["~/x", "C:/A/b/", r"c:\a\B", r"rel\p", r"C:\p\q/"]
    differing = [(p, profile._profile_key(p), base.profile_key(p)) for p in inputs
                 if profile._profile_key(p) != base.profile_key(p)]
    assert differing == []
