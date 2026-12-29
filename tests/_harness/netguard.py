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

"""Network guard.

Blocks socket.socket.connect, connect_ex and sendto to non-loopback
addresses, and DNS (socket.getaddrinfo, gethostbyname, gethostbyname_ex) for
non-loopback names, raising NetworkBlocked (logged first). DNS is traffic:
blocking only connect lets getaddrinfo("example.com") out.
Loopback (127.0.0.0/8, ::1, "localhost") and host None/"" are allowed.

The plugin installs the guard at configure time for every run. Under
--run-network it uninstalls it for the call phase of items marked `network`
only, and reinstalls it after.
"""

import ipaddress
import socket

from tests._harness import violations as _v

_ORIG = {}


def _host_ok(host):
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    host = str(host).strip().rstrip(".").lower()
    if host in ("", "localhost") or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _addr_host(address):
    if isinstance(address, tuple) and address:
        return address[0]
    return address  # AF_UNIX path or other: treated as a host string


def _block(what):
    _v.raise_violation("network", _v.NetworkBlocked, what)


def _connect(self, address):
    if not _host_ok(_addr_host(address)):
        _block("connect %r" % (address,))
    return _ORIG["connect"](self, address)


def _connect_ex(self, address):
    if not _host_ok(_addr_host(address)):
        _block("connect_ex %r" % (address,))
    return _ORIG["connect_ex"](self, address)


def _sendto(self, data, *args):
    address = args[-1] if args else None
    if not _host_ok(_addr_host(address)):
        _block("sendto %r" % (address,))
    return _ORIG["sendto"](self, data, *args)


def _getaddrinfo(host, *args, **kwargs):
    if not _host_ok(host):
        _block("getaddrinfo %r" % (host,))
    return _ORIG["getaddrinfo"](host, *args, **kwargs)


def _gethostbyname(host):
    if not _host_ok(host):
        _block("gethostbyname %r" % (host,))
    return _ORIG["gethostbyname"](host)


def _gethostbyname_ex(host):
    if not _host_ok(host):
        _block("gethostbyname_ex %r" % (host,))
    return _ORIG["gethostbyname_ex"](host)


_SOCKET_METHODS = {"connect": _connect, "connect_ex": _connect_ex, "sendto": _sendto}
_MODULE_FUNCS = {
    "getaddrinfo": _getaddrinfo,
    "gethostbyname": _gethostbyname,
    "gethostbyname_ex": _gethostbyname_ex,
}


def install():
    if guard_installed():
        return
    for name, fn in _SOCKET_METHODS.items():
        _ORIG[name] = getattr(socket.socket, name)
        setattr(socket.socket, name, fn)
    for name, fn in _MODULE_FUNCS.items():
        _ORIG[name] = getattr(socket, name)
        setattr(socket, name, fn)


def uninstall():
    if not guard_installed():
        return
    for name in _SOCKET_METHODS:
        setattr(socket.socket, name, _ORIG.pop(name))
    for name in _MODULE_FUNCS:
        setattr(socket, name, _ORIG.pop(name))


def guard_installed():
    return (socket.socket.connect is _connect and socket.getaddrinfo is _getaddrinfo
            and socket.socket.sendto is _sendto and socket.socket.connect_ex is _connect_ex)
