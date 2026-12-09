"""HL-03 known-bad input (S14 F-23), run under tests/core/fixtures/run_guarded.py: a name
lookup, a direct-IP connect (TEST-NET-1, no lookup) and a loopback lookup."""

import socket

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
