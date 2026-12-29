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

r"""NM-01, SID-01, MX-01, PP-01, PP-02, AK-01, CR-01, QD-01, SV-01, ER-01, DP-01,
PP-02 [host], PP-03, ER-04: single instance and IPC on Windows.

Win32 goes through `_win32` accessors read at call time, so the mocked rows replace
`_win32.kernel32` / `_win32.advapi32` with fakes (`monkeypatch.setattr(..., raising=False)`).
Pipe rows use real `AF_PIPE` listeners in-process (the harness does not block pipes) with the SID replaced by `S-1-5-21-1-2-3-1001`, a per-test profile under
`tmp_path` and `VARIETY_IPC_KEY_DIR` = `tmp_path`, so nothing is written under
`%LOCALAPPDATA%`. Round trips that need the instance mutex replace `instance.mutex_exists`.

Interfaces this suite pins:
- `variety.platform.windows.instance`: `user_sid() -> str` (`OpenProcessToken`,
  `GetTokenInformation(TokenUser)` size query then fill, `ConvertSidToStringSidW`, `LocalFree`,
  `CloseHandle`; `ctypes.get_last_error()`), `profile_id(profile) -> 16 hex`,
  `names(profile) -> (mutex, pipe)`, `acquire(profile) -> lock | None` (behind
  `WindowsPlatform.acquire_instance`), `mutex_exists(profile) -> bool` (`OpenMutexW`).
- `variety.platform.windows.ipc`: `KEY_ENV = "VARIETY_IPC_KEY_DIR"`, `key_dir(cache_dir) -> str`,
  `read_key(key_dir) -> bytes`, module names `Listener` and `Client` (from
  `multiprocessing.connection`), `_monotonic` and `_sleep` (the retry clock), a server with
  `close()` and `thread`.
- `variety.host.make_ipc_handler(engine) -> handler(argv) -> str`.
"""

import ast
import ctypes
import gc
import hashlib
import re
import time
from multiprocessing.connection import AuthenticationError, Client as RealClient
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[3]
SID = "S-1-5-21-1-2-3-1001"
ERROR_ALREADY_EXISTS = 183
ERROR_INSUFFICIENT_BUFFER = 122
ERROR_PIPE_BUSY = 231


def _instance():
    from variety.platform.windows import instance
    return instance


def _ipc():
    from variety.platform.windows import ipc
    return ipc


def _platform():
    from variety.platform.windows import WindowsPlatform
    return WindowsPlatform()


def _target(ref):
    if hasattr(ref, "_obj"):
        return ref._obj
    if hasattr(ref, "contents"):
        return ref.contents
    return ref


def _pid(profile):
    from variety.platform.base import profile_key
    return hashlib.sha256(profile_key(profile).encode("utf-8")).hexdigest()[:16]


@pytest.fixture
def sid(monkeypatch):
    monkeypatch.setattr(_instance(), "user_sid", lambda: SID)


@pytest.fixture
def keydir(tmp_path, monkeypatch):
    d = tmp_path / "keys"
    d.mkdir()
    monkeypatch.setenv("VARIETY_IPC_KEY_DIR", str(d))
    return d


@pytest.fixture
def mutex_present(monkeypatch):
    monkeypatch.setattr(_instance(), "mutex_exists", lambda profile: True)


def _profile(tmp_path, name="p"):
    p = tmp_path / name
    p.mkdir(exist_ok=True)
    return str(p)


# ---------------------------------------------------------------- NM-01


@pytest.mark.parametrize("case", ["mutex", "pipe", "pid", "case_sep", "backslash"])
def test_nm01_names(case, sid, tmp_path):
    """NM-01: [mutex] `Local\\Variety-<sid>-<16 hex>`; [pipe] `\\\\.\\pipe\\variety-<sid>-<16 hex>`;
    [pid] <pid> = first 16 hex of SHA-256 of profile_key; [case_sep] `C:\\P\\Q` and `c:/p/q/` →
    one <pid>; [backslash] a path with `\\` and spaces → no `\\` after the prefix, charset."""
    inst = _instance()
    if case == "case_sep":
        assert inst.profile_id("C:\\P\\Q") == inst.profile_id("c:/p/q/")
        return
    profile = str(tmp_path / "my profile" / "sub dir")
    mutex, pipe = inst.names(profile)
    pid = _pid(profile)
    if case == "mutex":
        assert re.fullmatch(r"Local\\Variety-%s-[0-9a-f]{16}" % re.escape(SID), mutex), mutex
    elif case == "pipe":
        assert re.fullmatch(r"\\\\\.\\pipe\\variety-%s-[0-9a-f]{16}" % re.escape(SID), pipe), pipe
    elif case == "pid":
        assert inst.profile_id(profile) == pid
        assert mutex.endswith("-" + pid) and pipe.endswith("-" + pid), (mutex, pipe)
    else:
        assert "\\" not in mutex[len("Local\\"):], mutex
        assert "\\" not in pipe[len("\\\\.\\pipe\\"):], pipe
        for name in (mutex, pipe):
            assert re.fullmatch(r"[A-Za-z0-9\\.\-:]+", name), name


# ---------------------------------------------------------------- SID-01


class _FakeKernel32:
    def __init__(self):
        self.calls = []
        self.create_result = (7, 0)
        self.open_result = 0

    def GetCurrentProcess(self):
        return -1

    def CloseHandle(self, h):
        self.calls.append(("CloseHandle", h))
        return 1

    def LocalFree(self, p):
        self.calls.append(("LocalFree", p))
        return None

    def CreateMutexW(self, attrs, owner, name):
        handle, err = self.create_result
        self.calls.append(("CreateMutexW", name))
        ctypes.set_last_error(err)
        return handle

    def OpenMutexW(self, access, inherit, name):
        self.calls.append(("OpenMutexW", name))
        return self.open_result


class _FakeAdvapi32:
    def __init__(self, open_ok=True):
        self.open_ok = open_ok
        self.calls = []

    def OpenProcessToken(self, process, access, token):
        self.calls.append("OpenProcessToken")
        if not self.open_ok:
            ctypes.set_last_error(5)
            return 0
        _target(token).value = 0x55
        return 1

    def GetTokenInformation(self, token, klass, buf, size, ret):
        self.calls.append(("GetTokenInformation", size))
        if not size:
            _target(ret).value = 64
            ctypes.set_last_error(ERROR_INSUFFICIENT_BUFFER)
            return 0
        return 1

    def ConvertSidToStringSidW(self, psid, out):
        self.calls.append("ConvertSidToStringSidW")
        self._keep = ctypes.c_wchar_p(SID)
        _target(out).value = SID
        return 1


@pytest.mark.parametrize("case", ["ok", "fail"])
def test_sid01_user_sid(case, monkeypatch):
    """SID-01: [ok] token calls mocked → the SID string, `LocalFree` once; [fail]
    `OpenProcessToken` returns 0 → OSError naming the call."""
    from variety.platform.windows import _win32

    k32, adv = _FakeKernel32(), _FakeAdvapi32(open_ok=(case == "ok"))
    monkeypatch.setattr(_win32, "kernel32", lambda: k32, raising=False)
    monkeypatch.setattr(_win32, "advapi32", lambda: adv, raising=False)
    inst = _instance()
    if case == "ok":
        assert inst.user_sid() == SID
        assert [c for c in k32.calls if c[0] == "LocalFree"].__len__() == 1, k32.calls
    else:
        with pytest.raises(OSError, match="OpenProcessToken"):
            inst.user_sid()


# ---------------------------------------------------------------- MX-01


@pytest.mark.parametrize("case", ["first", "exists", "release", "release_twice", "null"])
def test_mx01_acquire_instance(case, sid, tmp_path, monkeypatch):
    """MX-01 (mocked kernel32): [first] handle 7, error 0 → lock; [exists] error 183 → None and
    CloseHandle(7); [release] → CloseHandle(7) once; [release_twice] no second call; [null]
    NULL → OSError carrying the last error."""
    from variety.platform.windows import _win32

    k32 = _FakeKernel32()
    monkeypatch.setattr(_win32, "kernel32", lambda: k32, raising=False)
    p = _platform()
    profile = _profile(tmp_path)
    closes = lambda: [c for c in k32.calls if c[0] == "CloseHandle"]  # noqa: E731
    if case == "exists":
        k32.create_result = (7, ERROR_ALREADY_EXISTS)
        assert p.acquire_instance(profile) is None
        assert closes() == [("CloseHandle", 7)], k32.calls
        return
    if case == "null":
        k32.create_result = (0, 5)
        with pytest.raises(OSError) as e:
            p.acquire_instance(profile)
        assert 5 in (getattr(e.value, "winerror", None), e.value.errno), e.value
        return
    lock = p.acquire_instance(profile)
    assert lock is not None and closes() == [], k32.calls
    assert ("CreateMutexW", _instance().names(profile)[0]) in k32.calls, k32.calls
    if case in ("release", "release_twice"):
        lock.release()
        assert closes() == [("CloseHandle", 7)], k32.calls
    if case == "release_twice":
        lock.release()
        assert closes() == [("CloseHandle", 7)], k32.calls


# ---------------------------------------------------------------- PP-01, PP-02


@pytest.mark.parametrize("case", ["args", "second_listener"])
def test_pp01_listener(case, sid, keydir, tmp_path, monkeypatch):
    """PP-01: [args] the Listener gets address `names()[1]`, family AF_PIPE, authkey = the key
    bytes; [second_listener] a second `ipc_serve` on the profile while the first is open →
    PermissionError (winerror 5)."""
    ipc = _ipc()
    profile = _profile(tmp_path)
    seen = []
    real = ipc.Listener

    def recorder(*args, **kwargs):
        seen.append((args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(ipc, "Listener", recorder)
    p = _platform()
    server = p.ipc_serve(profile, lambda argv: "")
    try:
        if case == "args":
            (args, kwargs), = seen
            address = args[0] if args else kwargs.get("address")
            assert address == _instance().names(profile)[1], seen
            assert kwargs.get("family") == "AF_PIPE", seen
            assert kwargs.get("authkey") == ipc.read_key(str(keydir)), seen
        else:
            with pytest.raises(PermissionError) as e:
                p.ipc_serve(profile, lambda argv: "")
            assert getattr(e.value, "winerror", None) == 5, e.value
    finally:
        server.close()


def test_pp02_wrong_key(sid, keydir, mutex_present, tmp_path):
    """PP-02: a client with a different 32-byte key → AuthenticationError at the client; the
    next client with the right key gets its reply."""
    profile = _profile(tmp_path)
    p = _platform()
    server = p.ipc_serve(profile, lambda argv: "pong")
    try:
        with pytest.raises(AuthenticationError):
            RealClient(_instance().names(profile)[1], family="AF_PIPE", authkey=b"x" * 32)
        assert p.ipc_send(profile, ["--get"]) == "pong"
    finally:
        server.close()


class _HostScheduler:
    def call_soon(self, fn, *args):
        pass

    def stop(self, timeout=None):
        pass


def test_pp02_wrong_key_host(sid, keydir, mutex_present, tmp_path, monkeypatch, capsys):
    """PP-02 [host]: primary key A, client key B → `ipc_send` raises
    `OSError` naming the refusal; `host.run` as the second process writes one stderr line and
    returns 2."""
    import variety.host as host
    from variety import profile as profile_mod

    profile = _profile(tmp_path)
    p = _platform()
    server = p.ipc_serve(profile, lambda argv: "pong")
    try:
        other = tmp_path / "keys_b"
        other.mkdir()
        monkeypatch.setenv("VARIETY_IPC_KEY_DIR", str(other))
        with pytest.raises(OSError) as e:
            p.ipc_send(profile, ["--next"])
        assert "refused" in str(e.value), e.value
        assert not isinstance(e.value, AuthenticationError), type(e.value)

        for name in ("__profile_path", "__default_path", "__profiles_root"):
            monkeypatch.setattr(profile_mod, name, getattr(profile_mod, name))
        monkeypatch.setattr(p, "acquire_instance", lambda prof: None)
        monkeypatch.setattr(host, "get_platform", lambda: p)
        monkeypatch.setattr(host, "set_current", lambda s: None)
        capsys.readouterr()
        code = host.run(["--profile", profile, "--next"], scheduler=_HostScheduler(),
                        make_ui=object, run_loop=lambda engine, ui, platform: None)
        err = capsys.readouterr().err
        assert code == 2, err
        assert len(err.strip().splitlines()) == 1, err
        assert "refused" in err, err
    finally:
        server.close()


@pytest.mark.parametrize("case", [
    "recv",
    # The chained BrokenPipeError keeps a memoryview over a BytesIO in
    # `Connection.send`; its release can still report an unraisable BufferError.
    pytest.param("send", marks=pytest.mark.filterwarnings(
        "ignore::pytest.PytestUnraisableExceptionWarning")),
])
def test_pp03_no_reply(case, sid, keydir, mutex_present, tmp_path, monkeypatch):
    """PP-03: a listener that accepts
    with the right key and closes without a reply (the `Server._loop` stop path) → `ipc_send`
    raises `OSError` naming "no reply". [recv] the listener reads the argv then closes: the
    client write precedes the close, cause `EOFError` at recv. [send] the listener closes before
    the client write (the client is held on the close event through `ipc.Client`): cause
    `BrokenPipeError` winerror 232 at the send. Each case pins its branch through `__cause__`."""
    import threading
    from multiprocessing.connection import Listener as RealListener

    ipc = _ipc()
    profile = _profile(tmp_path)
    listener = RealListener(_instance().names(profile)[1], family="AF_PIPE",
                            authkey=ipc.read_key(str(keydir)))
    closed = threading.Event()

    def serve_once():
        try:
            conn = listener.accept()
            if case == "recv":
                conn.recv()
            conn.close()
        except Exception:
            pass
        finally:
            closed.set()

    if case == "send":
        def held_client(*a, **k):
            conn = RealClient(*a, **k)
            assert closed.wait(5)
            return conn

        monkeypatch.setattr(ipc, "Client", held_client)

    t = threading.Thread(target=serve_once, daemon=True)
    t.start()
    try:
        with pytest.raises(OSError) as e:
            _platform().ipc_send(profile, ["--next"])
        assert "no reply" in str(e.value), e.value
        if case == "recv":
            assert isinstance(e.value.__cause__, EOFError), repr(e.value.__cause__)
        else:
            assert isinstance(e.value.__cause__, BrokenPipeError), repr(e.value.__cause__)
            assert e.value.__cause__.winerror == 232, e.value.__cause__.winerror
            # Drop the chained traceback (frames of `Connection.send` hold the
            # buffer view) and collect here, inside this test.
            cause = e.value.__cause__
            cause.__traceback__ = None
            e.value.__cause__ = None
            del cause, e
            gc.collect()
    finally:
        t.join(5)
        listener.close()


# ---------------------------------------------------------------- AK-01


@pytest.mark.parametrize("case", ["create", "reuse", "short", "relative"])
def test_ak01_key_file(case, sid, keydir, tmp_path, monkeypatch):
    """AK-01: [create] empty key dir → `ipc.key` of 32 bytes; [reuse] the same bytes on a
    second call; [short] a 16-byte file → ValueError naming 16 from `ipc_serve` and
    `ipc_send`; [relative] a relative variable is ignored for the cache folder."""
    ipc = _ipc()
    if case == "create":
        key = ipc.read_key(str(keydir))
        assert len(key) == 32 and (keydir / "ipc.key").read_bytes() == key
    elif case == "reuse":
        assert ipc.read_key(str(keydir)) == ipc.read_key(str(keydir))
    elif case == "short":
        (keydir / "ipc.key").write_bytes(b"k" * 16)
        monkeypatch.setattr(_instance(), "mutex_exists", lambda profile: True)
        p = _platform()
        profile = _profile(tmp_path)
        with pytest.raises(ValueError, match="16"):
            p.ipc_serve(profile, lambda argv: "")
        with pytest.raises(ValueError, match="16"):
            p.ipc_send(profile, ["--get"])
    else:
        from variety.platform.fake import FakePlatform

        cache = FakePlatform(tmp_path / "fake").known_folders()["cache"]
        monkeypatch.setenv("VARIETY_IPC_KEY_DIR", "rel\\dir")
        assert ipc.key_dir(cache) == cache


# ---------------------------------------------------------------- CR-01


class _Clock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t = round(self.t + s, 6)  # 50 × 0.1 lands on 5.0, not 4.999…


class _Conn:
    def send(self, obj):
        self.sent = obj

    def recv(self):
        return "ok"

    def close(self):
        pass


@pytest.mark.parametrize("case", ["no_mutex", "late_pipe", "never", "busy"])
def test_cr01_client_retry(case, sid, keydir, tmp_path, monkeypatch):
    """CR-01 (clock and Client mocked): [no_mutex] → NoInstance, 0 Client calls, < 0.5 s;
    [late_pipe] FileNotFoundError for 1.0 s then success → reply; [never] → NoInstance after
    ≥ 5.0 s mock time, ≤ 51 attempts; [busy] ERROR_PIPE_BUSY from the stdlib is not caught."""
    from variety.platform.base import NoInstance

    ipc = _ipc()
    clock = _Clock()
    calls = []
    monkeypatch.setattr(ipc, "_monotonic", clock.monotonic)
    monkeypatch.setattr(ipc, "_sleep", clock.sleep)
    monkeypatch.setattr(_instance(), "mutex_exists", lambda profile: case != "no_mutex")

    def client(*args, **kwargs):
        calls.append(clock.t)
        if case == "busy":
            e = OSError("pipe busy")
            e.winerror = ERROR_PIPE_BUSY
            raise e
        if case == "late_pipe" and clock.t >= 1.0:
            return _Conn()
        raise FileNotFoundError(2, "no pipe")

    monkeypatch.setattr(ipc, "Client", client)
    p = _platform()
    profile = _profile(tmp_path)
    start = time.monotonic()
    if case == "no_mutex":
        with pytest.raises(NoInstance):
            p.ipc_send(profile, ["--next"])
        assert calls == [] and time.monotonic() - start < 0.5
    elif case == "late_pipe":
        assert p.ipc_send(profile, ["--next"]) == "ok"
        assert 1.0 <= clock.t < 5.0, clock.t
    elif case == "never":
        with pytest.raises(NoInstance):
            p.ipc_send(profile, ["--next"])
        assert clock.t >= 5.0 and len(calls) <= 51, (clock.t, len(calls))
    else:
        with pytest.raises(OSError) as e:
            p.ipc_send(profile, ["--next"])
        assert not isinstance(e.value, NoInstance) and len(calls) == 1, (e.value, calls)


# ---------------------------------------------------------------- QD-01


class _FakeEngine:
    def __init__(self, query_result="", query_exc=None):
        self.calls = []
        self.query_result, self.query_exc = query_result, query_exc
        self.scheduler = self

    def call_soon(self, fn, *args):
        fn(*args)

    def query(self, argv):
        self.calls.append(("query", list(argv)))
        if self.query_exc is not None:
            raise self.query_exc
        return self.query_result

    def dispatch(self, argv, initial_run):
        self.calls.append(("dispatch", list(argv), initial_run))


@pytest.mark.parametrize("case", ["order", "get_empty", "systemexit"])
def test_qd01_handler(case, sid, keydir, mutex_present, tmp_path):
    """QD-01: [order] `["--next"]` → query then dispatch(["--next"], False), reply ""; [get_empty]
    query None → ""; [systemexit] query raises SystemExit(0) → "", no dispatch, server alive."""
    from variety import host

    if case == "order":
        eng = _FakeEngine()
        assert host.make_ipc_handler(eng)(["--next"]) == ""
        assert eng.calls == [("query", ["--next"]), ("dispatch", ["--next"], False)], eng.calls
    elif case == "get_empty":
        eng = _FakeEngine(query_result=None)
        assert host.make_ipc_handler(eng)(["--get"]) == ""
    else:
        eng = _FakeEngine(query_exc=SystemExit(0))
        profile = _profile(tmp_path)
        p = _platform()
        server = p.ipc_serve(profile, host.make_ipc_handler(eng))
        try:
            assert p.ipc_send(profile, ["--help"]) == ""
            assert all(c[0] != "dispatch" for c in eng.calls), eng.calls
            assert server.thread.is_alive()
            assert p.ipc_send(profile, ["--help"]) == ""  # served again
        finally:
            server.close()


# ---------------------------------------------------------------- SV-01


def test_sv01_close_wakes_accept(sid, keydir, tmp_path):
    """SV-01: real pipe, no client: `close()` returns in ≤ 2.0 s and the thread is dead."""
    p = _platform()
    server = p.ipc_serve(_profile(tmp_path), lambda argv: "")
    time.sleep(0.1)
    start = time.monotonic()
    server.close()
    assert time.monotonic() - start <= 2.0
    assert not server.thread.is_alive()


# ---------------------------------------------------------------- ER-01


def test_er01_raises_lines():
    """ER-01: `base.py` docstrings of acquire_instance, ipc_serve, ipc_send each hold a line
    starting `Raises` or `Never raises`."""
    tree = ast.parse((CLONE / "variety" / "platform" / "base.py").read_text(encoding="utf-8"))
    docs = {n.name: ast.get_docstring(n) or "" for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef)
            and n.name in ("acquire_instance", "ipc_serve", "ipc_send")}
    assert set(docs) == {"acquire_instance", "ipc_serve", "ipc_send"}, docs
    bad = [k for k, d in docs.items()
           if not any(ln.strip().startswith(("Raises", "Never raises")) for ln in d.splitlines())]
    assert bad == [], docs


def test_er04_raises_lines():
    """ER-04: the `base.py` `ipc_send` docstring holds a `Raises`
    line naming `OSError`; `set_lock_screen` and `resolve_hook` each hold a line starting
    `Raises` or `Never raises`."""
    tree = ast.parse((CLONE / "variety" / "platform" / "base.py").read_text(encoding="utf-8"))
    docs = {n.name: ast.get_docstring(n) or "" for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef)
            and n.name in ("ipc_send", "set_lock_screen", "resolve_hook")}
    assert set(docs) == {"ipc_send", "set_lock_screen", "resolve_hook"}, docs
    lines = {k: [ln.strip() for ln in d.splitlines()
                 if ln.strip().startswith(("Raises", "Never raises"))] for k, d in docs.items()}
    assert any("OSError" in ln for ln in lines["ipc_send"]), docs["ipc_send"]
    assert lines["set_lock_screen"], docs["set_lock_screen"]
    assert lines["resolve_hook"], docs["resolve_hook"]


# ---------------------------------------------------------------- DP-01

# The 24 option dests of `process_command` (VarietyOptionParser.py lines).
IPC_DESTS = [
    (["--quit"], "VarietyOptionParser.py:95"),
    (["--set-option", "change_on_start", "false"], ":254-258"),
    (["--trash"], ":142-146"),
    (["--favorite"], ":152-156"),
    (["--move-to-favorites"], ":162-165"),
    (["--set-wallpaper", "C:\\img\\a.jpg"], ":119-123"),
    (["--fast-forward"], ":135-138"),
    (["--next"], ":128"),
    (["--previous"], ":132"),
    (["--pause"], ":172"),
    (["--resume"], ":176"),
    (["--toggle-pause"], ":179-182"),
    (["--toggle-no-effects"], ":186-189"),
    (["--history"], ":226"),
    (["--downloads"], ":229-232"),
    (["--selector"], ":244-248"),
    (["--preferences"], ":236-240"),
    (["--quotes-fast-forward"], ":204-207"),
    (["--quotes-next"], ":194"),
    (["--quotes-previous"], ":197-200"),
    (["--quotes-toggle-pause"], ":211-214"),
    (["--quotes-save-favorite"], ":218-221"),
    (["--meta"], ":110-113"),
    (["--get"], ":98-104"),
]


@pytest.mark.parametrize("case", ["dests", "urls"])
def test_dp01_dests_through_pipe(case, sid, keydir, mutex_present, tmp_path):
    """DP-01: `host.make_ipc_handler` on a FakeEngine; real `ipc_serve` / `ipc_send`: [dests]
    the 24 option argvs each arrive at dispatch equal; [urls] a URL and a variety:// URL
    arrive equal."""
    from variety import host

    assert len(IPC_DESTS) == 24
    eng = _FakeEngine()
    profile = _profile(tmp_path)
    p = _platform()
    server = p.ipc_serve(profile, host.make_ipc_handler(eng))
    sent = ([argv for argv, _src in IPC_DESTS] if case == "dests"
            else [["https://example.invalid/a.jpg"], ["variety://set?image=a.jpg"]])
    try:
        for argv in sent:
            p.ipc_send(profile, argv)
        deadline = time.monotonic() + 5
        while (time.monotonic() < deadline
               and len([c for c in eng.calls if c[0] == "dispatch"]) < len(sent)):
            time.sleep(0.02)
    finally:
        server.close()
    got = [c[1] for c in eng.calls if c[0] == "dispatch"]
    assert got == sent, (got, sent)
