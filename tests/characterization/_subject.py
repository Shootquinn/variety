"""Characterization adapter (Design Notes, Characterization adapter; TP-1.3, TP-1.4).

Characterization tests never construct a subject or name a patch target
directly; they call the functions in this module. In 1.3-1.4 the adapter
binds to upstream (`variety.Util`, `VarietyWindow.__new__`, ...); in 2.4, 3.1
and 3.2 it rebinds to the new seams. Test bodies and expected values do not
change from tag `characterization-baseline` through the Step 3 gate; this file
is the one place that may change, and each change is a Process Learning row.

Layout (three Engineers build 1.3, 1.4a and 1.4b in parallel worktrees):

- Shared header (this docstring through the `=== 1.3 ===` marker): paths,
  the patch registry, nothing else. Changed only by an SWE-ruled commit.
- `# === 1.3 ===`, `# === 1.4a ===`, `# === 1.4b ===`: each sub-task adds code
  only between its own marker and the next one. Imports a section needs go at
  the top of that section, not in the shared header, so no two sections touch
  the same hunk. Keep the blank lines above each marker.

Patching rule: every patch goes through `_patch` / `_setenv` / `_delenv`
(a module-level pytest.MonkeyPatch). tests/characterization/conftest.py calls
`undo_patches()` after every test, so no patch outlives its test.

Cross-section dependencies (ER-1 §2): 1.4a's `make_engine_subject` uses 1.3's
`make_options`; 1.4b's `dispatch` uses 1.4a's `make_engine_subject`, `ui` and
`sync_timers`. Those names are owned by the section that defines them; a
later section calls them by name and does not redefine them.
"""

import os  # noqa: F401  (shared: sections may use without re-importing)
import random  # noqa: F401
import sys  # noqa: F401
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
TESTS = CLONE / "tests"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

_mp = pytest.MonkeyPatch()


def _patch(target, name, value):
    """setattr(target, name, value) until the end of the current test."""
    _mp.setattr(target, name, value)


def _setenv(name, value):
    _mp.setenv(name, value)


def _delenv(name):
    _mp.delenv(name, raising=False)


def undo_patches():
    """Undo every _patch/_setenv/_delenv. Called by the characterization conftest."""
    _mp.undo()






# === 1.3 ===
# Owner: sub-task 1.3 (TP-1.3 "Adapter functions introduced in 1.3"):
# patch_display_size, patch_image_size, patch_pixbuf_formats, set_home,
# profile_state, make_options, make_quotes_engine, display_modes, seed_random.






# === 1.4a ===
# Owner: sub-task 1.4a (TP-1.4 "Adapter functions added in 1.4", 1.4a share):
# _Subject (strict), make_engine_subject, ui, sync_timers, patch_metadata,
# patch_rating, patch_colors, patch_time.






# === 1.4b ===
# Owner: sub-task 1.4b (TP-1.4, 1.4b share):
# patch_subprocess, patch_executable, patch_magick, patch_fonts, dispatch.
