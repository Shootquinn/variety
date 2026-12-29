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

r"""Single-instance names, the user SID and the instance mutex.

Names (one helper, reused by the autostart value name `Variety-<pid>`): `<sid>` is the user
SID string, `<pid>` the first 16 hex digits of SHA-256 of `profile_key(profile)`; mutex `Local\Variety-<sid>-<pid>`
(`Local\` scopes it to the session, the SID to the user), pipe `\\.\pipe\variety-<sid>-<pid>`.
Win32 through `_win32.kernel32()` / `_win32.advapi32()`, read at call time, so tests replace them.

`acquire(profile)`: `CreateMutexW(NULL, FALSE, name)`; NULL → OSError with the last error;
last error ERROR_ALREADY_EXISTS (183) → the handle is closed and None returned; else an
`InstanceLock` whose `release()` closes the handle once. `mutex_exists(profile)`:
`OpenMutexW(SYNCHRONIZE, FALSE, name)` non-NULL (the handle is closed at once).
"""

import ctypes
import hashlib
from ctypes import wintypes

from variety.platform.base import profile_key
from variety.platform.windows import _win32

ERROR_ALREADY_EXISTS = 183
ERROR_INSUFFICIENT_BUFFER = 122
TOKEN_QUERY = 0x0008
TOKEN_USER_CLASS = 1  # TOKEN_INFORMATION_CLASS TokenUser (winnt.h)
SYNCHRONIZE = 0x00100000


class _SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]


class _TOKEN_USER(ctypes.Structure):
    _fields_ = [("User", _SID_AND_ATTRIBUTES)]


def _error(call):
    err = ctypes.get_last_error()
    e = ctypes.WinError(err)
    return OSError(e.errno, "%s failed: %s" % (call, e.strerror), None, err)


def user_sid():
    """The current user's SID string (`S-1-5-21-...`). Raises OSError naming the failed call."""
    k32, adv = _win32.kernel32(), _win32.advapi32()
    token = wintypes.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        raise _error("OpenProcessToken")
    try:
        size = wintypes.DWORD(0)
        if not adv.GetTokenInformation(token, TOKEN_USER_CLASS, None, 0, ctypes.byref(size)):
            if ctypes.get_last_error() != ERROR_INSUFFICIENT_BUFFER:
                raise _error("GetTokenInformation")
        buf = ctypes.create_string_buffer(max(size.value, ctypes.sizeof(_TOKEN_USER)))
        if not adv.GetTokenInformation(token, TOKEN_USER_CLASS, buf, len(buf),
                                       ctypes.byref(size)):
            raise _error("GetTokenInformation")
        psid = _TOKEN_USER.from_buffer(buf).User.Sid
        text = ctypes.c_wchar_p()
        if not adv.ConvertSidToStringSidW(psid, ctypes.byref(text)):
            raise _error("ConvertSidToStringSidW")
        try:
            return text.value
        finally:
            k32.LocalFree(ctypes.cast(text, ctypes.c_void_p))
    finally:
        k32.CloseHandle(token)


def profile_id(profile):
    """First 16 hex digits of SHA-256 of `profile_key(profile)`."""
    return hashlib.sha256(profile_key(profile).encode("utf-8")).hexdigest()[:16]


def names(profile):
    """(mutex name, pipe name) for the profile and the current user."""
    tail = "%s-%s" % (user_sid(), profile_id(profile))
    return "Local\\Variety-" + tail, "\\\\.\\pipe\\variety-" + tail


class InstanceLock:
    """The held instance mutex; `release()` closes its handle once."""

    def __init__(self, handle):
        self._handle = handle

    def release(self):
        handle, self._handle = self._handle, None
        if handle:
            _win32.kernel32().CloseHandle(handle)


def acquire(profile):
    """An `InstanceLock`, or None when another instance holds the profile. Raises OSError when
    the mutex cannot be created."""
    k32 = _win32.kernel32()
    handle = k32.CreateMutexW(None, False, names(profile)[0])
    err = ctypes.get_last_error()
    if not handle:
        e = ctypes.WinError(err)
        raise OSError(e.errno, "CreateMutexW failed: %s" % e.strerror, None, err)
    if err == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(handle)
        return None
    return InstanceLock(handle)


def mutex_exists(profile):
    """True when an instance mutex for the profile exists in this session."""
    k32 = _win32.kernel32()
    handle = k32.OpenMutexW(SYNCHRONIZE, False, names(profile)[0])
    if not handle:
        return False
    k32.CloseHandle(handle)
    return True
