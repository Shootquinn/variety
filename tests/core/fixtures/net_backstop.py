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

"""Network backstop for HL-01 and the HL-03 probe.

`install()` adds a `sys.addaudithook` hook on `socket.getaddrinfo` / `socket.connect`. A
non-loopback event writes `net backstop: <event> <host>` to stderr and raises
`BackstopBlocked` (an OSError) before the lookup or connect runs. Audit hooks run in
registration order and the first raise aborts the event, so installed after
the network hook of `tests/_harness/child.py` (which absorbed `run_guarded.py`)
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
