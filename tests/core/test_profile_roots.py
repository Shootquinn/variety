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
