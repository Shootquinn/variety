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

"""Shared helpers for the harness tests. Not a test module.

Harness modules are imported inside each test, not at module level, so that a
missing module fails each case on its own instead of erroring the file.
"""

import importlib
import os
import subprocess
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
TESTS = CLONE / "tests"
TEST_JPG = TESTS / "test.jpg"
PLUGIN = "tests._harness.plugin"

# Upstream test files: never edited, never imported by name here.
UPSTREAM_GLOBS = ("Test*.py", "test_lint.py")


def harness(name):
    """Import tests._harness.<name>."""
    return importlib.import_module("tests._harness.%s" % name)


def upstream_files():
    out = []
    for g in UPSTREAM_GLOBS:
        out.extend(sorted(TESTS.glob(g)))
    return out


def run_pytest(*args, cwd=CLONE, timeout=300):
    """Run pytest in a fresh interpreter (same venv). Returns CompletedProcess."""
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
        errors="replace", env=env, timeout=timeout,
    )


def collected_ids(stdout):
    """Node ids from `pytest --collect-only -q` output."""
    return [ln.strip() for ln in stdout.splitlines() if "::" in ln and not ln.startswith(" ")]


def pytester_env(monkeypatch):
    """Inner pytester subprocess runs can import the clone's tests package."""
    monkeypatch.setenv("PYTHONPATH", str(CLONE))
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
