"""H-07: network guard (Step Details, Network guard; S1 D-7; RFC 5737).

Each case asserts guard_installed() before touching a socket, so without the
guard the case fails before any real connection is attempted.
"""

import socket
import threading

import pytest

from tests.harness._support import PLUGIN, harness, pytester_env


def _getaddrinfo(violations):
    # DNS on its own is traffic (S1 D-7, S5 FIX-3): a connect-only guard lets
    # this out.
    with pytest.raises(violations.NetworkBlocked):
        socket.getaddrinfo("example.com", 80)


def _dns_name(violations):
    # Known-bad (c): a hostname connection is blocked (DNS lookup included).
    with pytest.raises(violations.NetworkBlocked):
        socket.create_connection(("example.com", 80), timeout=5)


def _test_net_ip(violations):
    # A non-loopback IP is blocked (192.0.2.1, TEST-NET-1, RFC 5737).
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(5)
        with pytest.raises(violations.NetworkBlocked):
            s.connect(("192.0.2.1", 80))
    finally:
        s.close()


def _loopback(violations):
    # Zero: a loopback listener is reachable with the guard on.
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    t = threading.Thread(target=lambda: srv.accept()[0].close(), daemon=True)
    t.start()
    try:
        socket.create_connection(("127.0.0.1", port), timeout=5).close()
    finally:
        t.join(5)
        srv.close()


@pytest.mark.parametrize(
    "case, blocked",
    [(_getaddrinfo, True), (_dns_name, True), (_test_net_ip, True), (_loopback, False)],
    ids=["getaddrinfo_blocked", "example.com_blocked", "192.0.2.1_blocked",
         "loopback_allowed"],
)
def test_guard(expect_violation, case, blocked):
    netguard = harness("netguard")
    assert netguard.guard_installed(), "network guard not installed"
    violations = harness("violations")
    if blocked:
        with expect_violation("network"):
            case(violations)
    else:
        case(violations)


# ---------------------------------------------------------------- H-15
# --run-network is a per-item opt-in (SE F-5). Inner tests only read guard and
# environment state; none opens a socket, so a broken plugin cannot reach the
# network from these cases.

_INNER_OPT_IN = r'''
import os
import subprocess
import sys

import pytest

from tests._harness import netguard


def _child_pip_no_index():
    """PIP_NO_INDEX as a subprocess (pip, PowerShell, magick) would see it."""
    p = subprocess.run(
        [sys.executable, "-I", "-c", "import os; print(os.environ.get('PIP_NO_INDEX', '<unset>'))"],
        capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


def test_a_unmarked():
    assert netguard.guard_installed(), "guard off in an unmarked test"
    assert os.environ.get("PIP_NO_INDEX") == "1"
    assert _child_pip_no_index() == "1"


@pytest.mark.network
def test_b_marked():
    assert not netguard.guard_installed(), "guard still on in a network test"
    assert "PIP_NO_INDEX" not in os.environ
    assert _child_pip_no_index() == "<unset>"


def test_c_unmarked_after():
    assert netguard.guard_installed(), "guard not reinstalled after the network test"
    assert os.environ.get("PIP_NO_INDEX") == "1"
    assert _child_pip_no_index() == "1"
'''

_OPT_IN_CASES = {
    # case id: (inner args, inner test selected, expected outcomes)
    "flag_unmarked_guarded": (["--run-network"], "test_a_unmarked", {"passed": 1}),
    "flag_marked_lifted_then_restored": (
        ["--run-network"], None, {"passed": 3}),
    "no_flag_pip_no_index": ([], "test_a_unmarked", {"passed": 1}),
}


@pytest.mark.parametrize("case", list(_OPT_IN_CASES))
def test_network_opt_in(pytester, monkeypatch, case):
    """H-15: the guard is lifted, and PIP_NO_INDEX removed, only for the call
    of an item marked `network` under --run-network; both return after it."""
    pytester_env(monkeypatch)
    monkeypatch.delenv("PIP_NO_INDEX", raising=False)
    pytester.makepyfile(test_inner=_INNER_OPT_IN)
    args, select, expected = _OPT_IN_CASES[case]
    target = "test_inner.py" + ("::" + select if select else "")
    r = pytester.runpytest_subprocess("-p", PLUGIN, "-rA", *args, target)
    r.assert_outcomes(**expected)
