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

"""Opt-in run flags: --run-network, --run-live, --run-irreversible. The default run passes none."""

import pytest

from tests.harness._support import PLUGIN, harness, pytester_env

NO_FLAGS = {"run_network": False, "run_live": False, "run_irreversible": False}


def _flags(**on):
    f = dict(NO_FLAGS)
    f.update(on)
    return f


@pytest.mark.parametrize(
    "marker, flags, runs",
    [
        ("network", _flags(), False),
        ("network", _flags(run_network=True), True),
        ("live_windows", _flags(), False),
        ("live_windows", _flags(run_live=True), True),
        ("live_irreversible", _flags(run_live=True), False),
        ("live_irreversible", _flags(run_irreversible=True), False),
        ("live_irreversible", _flags(run_live=True, run_irreversible=True), True),
    ],
    ids=[
        "network-none", "network-run_network", "live_windows-none",
        "live_windows-run_live", "live_irreversible-run_live_only",
        "live_irreversible-run_irreversible_only",
        "live_irreversible-run_live+run_irreversible",
    ],
)
def test_skip_reason(marker, flags, runs):
    """skip_reason(markers, flags) -> None (run) or a reason string (skip)."""
    plugin = harness("plugin")
    reason = plugin.skip_reason({marker}, flags)
    if runs:
        assert reason is None, reason
    else:
        assert isinstance(reason, str) and reason, reason


_INNER_NET = """
import pathlib
import pytest


@pytest.mark.network
def test_net():
    pathlib.Path("side_effect.txt").write_text("body ran")
"""


def test_no_flag_end_to_end(pytester, monkeypatch):
    """No flags -> a network test is skipped and its body never runs."""
    pytester_env(monkeypatch)
    pytester.makepyfile(test_inner=_INNER_NET)
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA")
    r.assert_outcomes(skipped=1)
    assert not (pytester.path / "side_effect.txt").exists()
