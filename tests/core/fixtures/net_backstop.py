"""Network backstop for HL-01 and the HL-03 probe (TP-3.3; S16 F-26, C-61).

`install()` adds a `sys.addaudithook` hook on `socket.getaddrinfo` / `socket.connect`. A
non-loopback event writes `net backstop: <event> <host>` to stderr and raises
`BackstopBlocked` (an OSError) before the lookup or connect runs. Audit hooks run in
registration order and the first raise aborts the event, so installed after
the network hook of `tests/_harness/child.py` (which absorbed `run_guarded.py` at `[5.1a]`)
it fires only on an event the hook let through. `_host` and `_loopback` are the one copy;
`child.py` imports them.
"""

import ipaddress
import sys

EVENTS = ("socket.getaddrinfo", "socket.connect")


class BackstopBlocked(OSError):
    """A non-loopback lookup or connect that reached the backstop."""


def _host(event, args):
    if event == "socket.getaddrinfo":
        host = args[0]
    else:
        address = args[1]
        host = address[0] if isinstance(address, tuple) else address
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    return host


def _loopback(host):
    if host is None or host == "localhost":
        return True
    try:
        return ipaddress.ip_address(str(host).split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _hook(event, args):
    if event not in EVENTS:
        return
    host = _host(event, args)
    if _loopback(host):
        return
    sys.stderr.write("net backstop: %s %s\n" % (event, host))
    sys.stderr.flush()
    raise BackstopBlocked("net backstop: %s %r blocked" % (event, host))


def install():
    sys.addaudithook(_hook)
