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

"""HL-03 known-bad input, run under `tests/_harness/child.py --net-report`:
a name lookup, a direct-IP connect (TEST-NET-1, no lookup)
and a loopback lookup. The backstop is installed first, behind the guard: an event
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
