r"""PF-01..PF-03: profile roots (TP-4.1a; D-13-5; W2-SE2 F-3).

Behavior under test:
- `set_profile_path(p, *, default=None, profiles=None)`: falsy `p` → `default` (None →
  upstream `~/.config/variety/`). `p` is a path when `os.path.isabs(p)` or it holds `/` or
  `os.sep`; otherwise a name → `profiles.rstrip("/\\") + "/" + p` (None → upstream
  `~/.config/variety-profiles`). A trailing `/` is appended unless the value ends in `/` or
  `\`. Every call sets the profile path and both roots.
- `is_default_profile()` compares `normpath` against the `default` of the last call.
- `variety/profile.py` imports nothing from `variety.platform`.

The `profile_globals` fixture saves every module-level value of `variety.profile` that is
not a function, class or module, and puts each back after the test.
"""

import ast
import types
from pathlib import Path

import pytest

from variety import profile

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


# ---------------------------------------------------------------- PF-01 (commit 2)


def test_pf01_relative_separator_path_is_path():
    """PF-01 (RED-B, D-13-5): a relative value holding the native separator is a path;
    upstream reads it as a name under ~/.config/variety-profiles."""
    profile.set_profile_path("p\\q")
    assert profile.get_profile_path(expanded=False) == "p\\q/"


# ---------------------------------------------------------------- PF-02 (commit 3)


@pytest.mark.parametrize("case", ["name_profiles", "none_default", "is_default", "no_keywords"])
def test_pf02_keyword_roots(case):
    """PF-02 (RED-B, `TypeError` today): [name_profiles] a name lands under `profiles`;
    [none_default] None lands on `default`; [is_default] `is_default_profile()` follows the
    stored `default`; [no_keywords] a call without keywords restores the upstream roots (the
    frozen GTK shell and CHAR call without them; S6 FIX-6)."""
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
    in a scratch copy fails, control in ER-4): no import of variety.platform."""
    assert _platform_imports(PROFILE_PY.read_bytes()) == []
