"""HL-03 known-bad input (S14 F-23), run under `tests/_harness/child.py --net-report`
(`run_guarded.py` until [5.1a]): a name lookup, a direct-IP connect (TEST-NET-1, no lookup)
and a loopback lookup. The backstop (S16 F-26) is installed first, behind the guard: an event
the guard misses is blocked there and the probe prints `BackstopBlocked`."""

import socket

from tests.core.fixtures.net_backstop import install

install()

try:
    socket.getaddrinfo("example.com", 80)
    print("lookup ran")
except Exception as e:  # the guard raises before the lookup
    print("lookup blocked:", type(e).__name__)

s = socket.socket()
s.settimeout(0.5)
try:
    s.connect(("192.0.2.1", 80))
    print("connect ran")
except Exception as e:  # the guard raises before the connect
    print("connect blocked:", type(e).__name__)
finally:
    s.close()

try:
    socket.getaddrinfo("127.0.0.1", 80)
    print("loopback ran")
except Exception as e:
    print("loopback blocked:", type(e).__name__)
