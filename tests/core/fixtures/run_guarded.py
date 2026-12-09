"""Network guard wrapper for HL-02/HL-03 (TP-3.3; S14 C-53; UNV-7, S2 P-a).

Usage: run_guarded.py --report <json> -m <module> [args...]

Writes `{"events": []}` to the report at start, installs a `sys.addaudithook` hook on
`socket.getaddrinfo` and `socket.connect`, and runs <module> as `__main__` with
`sys.argv = [<module>, args...]`. A non-loopback lookup or connect is recorded as
`[event, host]`, the report is rewritten (a force-exit kill skips `finally`), and the hook
raises `GuardBlocked` (an OSError) before the lookup or connect runs, so the caller sees a
network failure. Loopback: `ipaddress.ip_address(host).is_loopback` or `localhost`; a host of
None is allowed. Exit code = the module's.
"""

import ipaddress
import json
import runpy
import sys

EVENTS = ("socket.getaddrinfo", "socket.connect")


class GuardBlocked(OSError):
    """A non-loopback lookup or connect under run_guarded.py."""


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


def main(argv):
    if len(argv) < 4 or argv[0] != "--report" or argv[2] != "-m":
        print(__doc__, file=sys.stderr)
        return 2
    report, module, args = argv[1], argv[3], argv[4:]
    events = []

    def write():
        with open(report, "w", encoding="utf-8") as f:
            json.dump({"events": events}, f)

    def hook(event, hargs):
        if event not in EVENTS:
            return
        host = _host(event, hargs)
        if _loopback(host):
            return
        events.append([event, host])
        write()
        raise GuardBlocked("run_guarded: %s %r blocked" % (event, host))

    write()
    sys.addaudithook(hook)
    sys.argv = [module, *args]
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    except SystemExit as e:
        if e.code is None:
            return 0
        return e.code if isinstance(e.code, int) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
