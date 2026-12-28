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

r"""IPC over a named pipe: key file, listener thread, client.

Key file: `<key_dir>\ipc.key`; `key_dir(cache_dir)` is `VARIETY_IPC_KEY_DIR` when set and
absolute, else `cache_dir` (`known_folders()["cache"]`). `read_key` creates the file with 32
random bytes (`open(..., "xb")`; a racing creator's file is read) and raises ValueError when it
holds fewer than 32.

`serve(pipe, key, handler)`: `Listener(pipe, family="AF_PIPE", authkey=key)` (the first pipe
handle carries FILE_FLAG_FIRST_PIPE_INSTANCE, so a second listener on the name gets
PermissionError). A daemon thread loops `accept()`; an `AuthenticationError` or
OSError from one accept is logged at WARNING and the loop goes on. Each connection:
`argv = conn.recv()` (a list of str, else reply ""), `reply = handler(argv)` (None → ""),
`conn.send(reply)`, close. `Server.close()` sets the stop flag, connects once to its own pipe
to wake `accept()` (it waits INFINITE), joins the thread for up to 2 s and closes the listener.

`send(pipe, key, argv)`: `Client(pipe, family="AF_PIPE", authkey=key)` retried every 100 ms on
FileNotFoundError for up to 5 s (the stdlib retries only on ERROR_SEM_TIMEOUT and
ERROR_PIPE_BUSY); then `NoInstance`. Sends `list(argv)`, returns `recv()`. The caller checks
the instance mutex first (`instance.mutex_exists`).
"""

import logging
import os
import secrets
import threading
import time
from multiprocessing.connection import AuthenticationError, Client, Listener

from variety.platform.base import NoInstance

logger = logging.getLogger("variety")

KEY_ENV = "VARIETY_IPC_KEY_DIR"
KEY_FILE = "ipc.key"
KEY_BYTES = 32
CLIENT_RETRY_S = 5.0
CLIENT_POLL_S = 0.1
CLOSE_JOIN_S = 2.0

_monotonic = time.monotonic
_sleep = time.sleep


def key_dir(cache_dir):
    """`VARIETY_IPC_KEY_DIR` when set and absolute, else `cache_dir`."""
    value = os.environ.get(KEY_ENV, "")
    return value if value and os.path.isabs(value) else cache_dir


def read_key(directory):
    """The key bytes of `<directory>\\ipc.key`, created with 32 random bytes when missing.
    Raises ValueError when the file holds fewer than 32 bytes."""
    path = os.path.join(directory, KEY_FILE)
    if not os.path.exists(path):
        os.makedirs(directory, exist_ok=True)
        try:
            with open(path, "xb") as f:
                f.write(secrets.token_bytes(KEY_BYTES))
        except FileExistsError:
            pass
    with open(path, "rb") as f:
        key = f.read()
    if len(key) < KEY_BYTES:
        raise ValueError("ipc.key holds %d bytes; %d or more required" % (len(key), KEY_BYTES))
    return key


ACCEPT_RETRY_S = 0.1  # pause after a non-authentication accept() failure


class Server:
    """A running pipe server; `close()` stops it and returns within about 2 s."""

    def __init__(self, pipe, key, handler):
        self._pipe, self._key, self._handler = pipe, key, handler
        self._stop = threading.Event()
        self._listener = Listener(pipe, family="AF_PIPE", authkey=key)
        self.thread = threading.Thread(target=self._loop, name="variety-ipc", daemon=True)
        self.thread.start()

    def _loop(self):
        while not self._stop.is_set():
            try:
                conn = self._listener.accept()
            except (AuthenticationError, OSError, EOFError) as e:
                if self._stop.is_set():
                    return
                logger.warning("ipc: accept failed: %s: %s", type(e).__name__, e)
                if not isinstance(e, AuthenticationError):
                    # A persistent listener error must not spin a core.
                    self._stop.wait(ACCEPT_RETRY_S)
                continue
            if self._stop.is_set():
                conn.close()
                return
            self._serve_one(conn)

    def _serve_one(self, conn):
        try:
            argv = conn.recv()
            if isinstance(argv, list) and all(isinstance(a, str) for a in argv):
                reply = self._handler(argv)
            else:
                reply = ""
            conn.send("" if reply is None else reply)
        except Exception:
            logger.exception("ipc: request failed")
        finally:
            conn.close()

    def close(self):
        if self._stop.is_set():
            return
        self._stop.set()
        try:
            # The wake connects without the handshake. With the key, a wake that lands on the
            # listener's pre-created pipe instance after the loop has seen the stop flag waits
            # for a challenge nobody sends.
            Client(self._pipe, family="AF_PIPE").close()
        except Exception:
            pass
        self.thread.join(CLOSE_JOIN_S)
        self._listener.close()


def serve(pipe, key, handler):
    return Server(pipe, key, handler)


def send(pipe, key, argv):
    """Send argv; the server's reply. Raises NoInstance when the pipe stays absent 5 s."""
    deadline = _monotonic() + CLIENT_RETRY_S
    while True:
        try:
            conn = Client(pipe, family="AF_PIPE", authkey=key)
            break
        except FileNotFoundError:
            if _monotonic() >= deadline:
                raise NoInstance("no pipe %s within %.0f s" % (pipe, CLIENT_RETRY_S))
            _sleep(CLIENT_POLL_S)
    try:
        conn.send(list(argv))
        return conn.recv()
    finally:
        conn.close()
