"""H-07: network guard (Step Details, Network guard; S1 D-7; RFC 5737).

Each case asserts guard_installed() before touching a socket, so without the
guard the case fails before any real connection is attempted.
"""

import socket
import threading

import pytest

from tests.harness._support import harness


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
