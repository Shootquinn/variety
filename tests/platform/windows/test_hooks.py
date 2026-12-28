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

r"""RN-01..RN-06, the lock-screen hook, ER-03, PW-01, FZ-01: Windows hook runners.

Interface under test (`variety/platform/windows/hooks.py`; `subprocess` used by attribute):
- `hooks.run_hook(path, args, *, timeout)`; `WindowsPlatform.run_hook` delegates.
- Every hook run is `proc = hooks.subprocess.Popen(cmd, stdout=PIPE, stderr=PIPE,
  text=True, creationflags=CREATE_NO_WINDOW[, env=env])`, then `proc.communicate(timeout=timeout)`;
  on `TimeoutExpired`: `hooks.subprocess.run(["taskkill.exe", "/F", "/T", "/PID", str(pid)], …,
  timeout=5)`, then `proc.communicate(timeout=5)`, `HookResult(None, "", True)`.
- `.bat` / `.cmd`: `cmd` is one string `cmd.exe /d /s /c ""<path>" <E>"`, `<E>` =
  `subprocess.list2cmdline(args)` with `^` before each of `( ) % ! ^ " < > & |`.
- `.ps1`: `["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path, *args]`;
  rc not in (0, 3) → one `["powershell.exe", "-NoProfile", "-Command",
  "Get-ExecutionPolicy -List"]` run, its stdout logged at WARNING.
- `.py`: source `[sys.executable, path, *args]`; frozen: first `py.exe`, else `python.exe`,
  found by scanning `os.environ["PATH"]` with `hooks._isfile`, skipping
  `<LOCALAPPDATA>\Microsoft\WindowsApps`; none → WARNING, `HookResult(None, "", False)`.
- Four args → `VARIETY_WALLPAPER`, `VARIETY_AUTO`, `VARIETY_ORIGINAL`, `VARIETY_DISPLAY_MODE` in
  `env` (a copy of `os.environ`).

RN-03: `subprocess.run(timeout=)` waits for grandchildren holding the pipe
(`subprocess.py:559-566`), so the runner kills the tree with `taskkill /F /T`.
"""

import ast
import logging
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[3]
HOOKS_PY = CLONE / "variety" / "platform" / "windows" / "hooks.py"
VARS = ("VARIETY_WALLPAPER", "VARIETY_AUTO", "VARIETY_ORIGINAL", "VARIETY_DISPLAY_MODE")
PS_POLICY = ["powershell.exe", "-NoProfile", "-Command", "Get-ExecutionPolicy -List"]


class _Proc:
    def __init__(self, owner, result):
        self.owner, self.result, self.pid, self.returncode = owner, result, 4242, None

    def communicate(self, input=None, timeout=None):
        self.owner.calls.append(("communicate", timeout))
        r, self.result = self.result, (None, "")
        if isinstance(r, BaseException):
            raise r
        self.returncode, out = r
        return out, ""

    def poll(self):
        return self.returncode

    def kill(self):
        self.owner.calls.append(("kill", self.pid))

    def wait(self, timeout=None):
        return self.returncode


class FakeSubprocess:
    """`subprocess` stand-in. `Popen` results in order (the last repeats): `(rc, stdout)`; an
    OSError instance is raised by `Popen`; any other exception by the first `communicate`.
    `run` results likewise (`run_results`). Every call recorded in `calls` as
    `("Popen" | "run", cmd, kwargs)` or `("communicate", timeout)`."""

    def __init__(self, *results, run_results=((0, ""),)):
        self.results = list(results) or [(0, "")]
        self.run_results = list(run_results)
        self.calls = []

    @staticmethod
    def _next(seq):
        return seq.pop(0) if len(seq) > 1 else seq[0]

    def Popen(self, cmd, *args, **kwargs):
        self.calls.append(("Popen", cmd, kwargs))
        r = self._next(self.results)
        if isinstance(r, OSError):
            raise r
        return _Proc(self, r)

    def run(self, cmd, *args, **kwargs):
        self.calls.append(("run", cmd, kwargs))
        r = self._next(self.run_results)
        if isinstance(r, BaseException):
            raise r
        rc, out = r
        return subprocess.CompletedProcess(cmd, rc, out, "")

    def popens(self):
        return [c for c in self.calls if c[0] == "Popen"]

    def runs(self):
        return [c for c in self.calls if c[0] == "run"]

    def __getattr__(self, name):
        if name in ("call", "check_call", "check_output"):
            raise AssertionError("hooks used subprocess.%s" % name)
        return getattr(subprocess, name)


def _hooks():
    import importlib

    return importlib.import_module("variety.platform.windows.hooks")


@pytest.fixture
def rig(monkeypatch):
    """(platform, install): `install(*results)` puts a FakeSubprocess on `hooks.subprocess`."""
    from variety.platform.windows import WindowsPlatform

    hooks = _hooks()

    def install(*results, **kwargs):
        fake = FakeSubprocess(*results, **kwargs)
        monkeypatch.setattr(hooks, "subprocess", fake)
        return fake

    return WindowsPlatform(), install


# ---------------------------------------------------------------- RN-01 .. RN-06


@pytest.mark.parametrize("ext", [".bat", ".cmd"])
def test_rn01_cmd_runner(ext, rig):
    """RN-01: path with a space, args `a b`, `a&b`, `%PATH%`, `zoom` → one command
    string `cmd.exe /d /s /c ""<path>" ^"a b^" a^&b ^%PATH^% zoom"`."""
    p, install = rig
    fake = install()
    path = "C:\\h k\\set_wallpaper" + ext
    p.run_hook(path, ["a b", "a&b", "%PATH%", "zoom"], timeout=10)
    assert len(fake.popens()) == 1 and fake.runs() == [], fake.calls
    want = 'cmd.exe /d /s /c ""%s" ^"a b^" a^&b ^%%PATH^%% zoom"' % path
    assert fake.popens()[0][1] == want, (fake.popens()[0][1], want)
    assert ("communicate", 10) in fake.calls, fake.calls


@pytest.mark.parametrize("case", ["four", "other"])
def test_rn02_environment(case, rig):
    """RN-02: [four] 4 args → the four `VARIETY_*` keys equal the args; [other] 2 args → none
    of the keys added."""
    p, install = rig
    fake = install()
    args = ["C:\\a b.jpg", "true", "C:\\o.jpg", "zoom"] if case == "four" else ["x", "y"]
    p.run_hook("C:\\h\\hook.bat", args, timeout=10)
    env = fake.popens()[0][2].get("env")
    if case == "four":
        assert env is not None and [env.get(k) for k in VARS] == args, env
    else:
        assert env is None or not any(k in env for k in VARS), env


def test_rn03_timeout(rig):
    """RN-03: `communicate(timeout=10)` raises TimeoutExpired → `run` of
    `["taskkill.exe", "/F", "/T", "/PID", "<pid>"]`, then a second `communicate` with
    `timeout=5`, `HookResult(None, "", True)`, no raise."""
    from variety.platform.base import HookResult

    p, install = rig
    fake = install(subprocess.TimeoutExpired("cmd.exe", 10))
    assert p.run_hook("C:\\h\\hook.bat", [], timeout=10) == HookResult(None, "", True)
    assert [c[1] for c in fake.runs()] == [["taskkill.exe", "/F", "/T", "/PID", "4242"]], \
        fake.calls
    assert [c for c in fake.calls if c[0] == "communicate"] == [("communicate", 10),
                                                                ("communicate", 5)], fake.calls


@pytest.mark.parametrize("case", ["rc", "oserror", "sh"])
def test_rn04_result_and_errors(case, rig, caplog):
    """RN-04: [rc] rc 1, stdout `x` → `HookResult(1, "x", False)`; [oserror] FileNotFoundError
    → `HookResult(-1, "", False)` and a WARNING; [sh] `.sh` → `HookResult(None, "", False)`, a
    WARNING, no `run` call."""
    from variety.platform.base import HookResult

    p, install = rig
    if case == "rc":
        install((1, "x"))
        assert p.run_hook("C:\\h\\hook.bat", [], timeout=10) == HookResult(1, "x", False)
        return
    fake = install(FileNotFoundError(2, "absent"))
    path = "C:\\h\\hook.bat" if case == "oserror" else "C:\\h\\hook.sh"
    with caplog.at_level(logging.WARNING):
        r = p.run_hook(path, [], timeout=10)
    assert r == (HookResult(-1, "", False) if case == "oserror" else HookResult(None, "", False))
    assert any(rec.levelno == logging.WARNING for rec in caplog.records), caplog.text
    if case == "sh":
        assert fake.calls == [], fake.calls
    else:
        assert len(fake.popens()) == 1, fake.calls


def test_rn05_no_console_window(rig, monkeypatch):
    """RN-05: `.bat`, `.cmd` and source `.py` runs each carry
    `creationflags=subprocess.CREATE_NO_WINDOW` and `errors="replace"`."""
    p, install = rig
    fake = install()
    monkeypatch.delattr(sys, "frozen", raising=False)
    for path in ("C:\\h\\a.bat", "C:\\h\\a.cmd", "C:\\h\\a.py"):
        p.run_hook(path, [], timeout=10)
    assert len(fake.popens()) == 3, fake.calls
    assert all(k.get("creationflags") == subprocess.CREATE_NO_WINDOW
               and k.get("errors") == "replace" for _n, _c, k in fake.popens()), fake.calls


def test_rn06_attribute_binding():
    """RN-06: `hooks.py` exists, has no `from subprocess import`, and uses
    `subprocess.Popen` and `subprocess.run` by attribute, so tests can patch them."""
    assert HOOKS_PY.is_file(), HOOKS_PY
    tree = ast.parse(HOOKS_PY.read_text(encoding="utf-8"))
    bad = [n.lineno for n in ast.walk(tree)
           if isinstance(n, ast.ImportFrom) and n.module == "subprocess"]
    assert bad == [], bad
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
             and isinstance(n.value, ast.Name) and n.value.id == "subprocess"}
    assert {"Popen", "run"} <= attrs, attrs


def test_n601_lock_screen_hook_runs(tmp_path, rig):
    """Lock-screen hook: capability lock_screen False, hook `set_lock_screen.bat` present →
    the real `run_hook` runs once (subprocess faked), `_apply_lock_screen` never."""
    p, install = rig
    fake = install()
    (tmp_path / "set_lock_screen.bat").write_text("@exit /b 0\n", encoding="utf-8")
    applied = []
    p._apply_lock_screen = lambda *a, **k: applied.append(a)
    result = p.set_lock_screen(str(tmp_path / "img.jpg"), "zoom",
                               script=str(tmp_path / "set_lock_screen"))
    assert len(fake.popens()) == 1 and applied == [], (fake.calls, applied)
    assert result is True


def test_er03_run_hook_never_raises_line():
    """ER-03: the `base.py` `run_hook` docstring holds a line starting
    `Never raises`."""
    tree = ast.parse((CLONE / "variety" / "platform" / "base.py").read_text(encoding="utf-8"))
    docs = [ast.get_docstring(n) or "" for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "run_hook"]
    assert docs and all(any(ln.strip().startswith("Never raises") for ln in d.splitlines())
                        for d in docs), docs


# ---------------------------------------------------------------- PW-01, FZ-01


@pytest.mark.parametrize("case", ["args", "policy"])
def test_pw01_ps1_runner(case, rig, caplog):
    """PW-01: [args] argv `powershell.exe -NoProfile -ExecutionPolicy Bypass -File
    <path> <args>`; [policy] rc 1 → a second run of `Get-ExecutionPolicy -List`, its stdout in
    a WARNING record; rc 0 → no second run."""
    p, install = rig
    path = "C:\\h k\\set_wallpaper.ps1"
    if case == "args":
        fake = install()
        p.run_hook(path, ["a b", "zoom"], timeout=10)
        assert [c[1] for c in fake.popens()] == [["powershell.exe", "-NoProfile",
                                                   "-ExecutionPolicy", "Bypass", "-File", path,
                                                   "a b", "zoom"]], fake.calls
        assert fake.runs() == [], fake.calls
        return
    fake = install((1, ""),
                   run_results=[(0, "MachinePolicy Undefined\nCurrentUser RemoteSigned")])
    with caplog.at_level(logging.WARNING):
        p.run_hook(path, [], timeout=10)
    assert [c[1] for c in fake.runs()] == [PS_POLICY], fake.calls
    assert any("RemoteSigned" in r.getMessage() and r.levelno == logging.WARNING
               for r in caplog.records), caplog.text
    fake = install((0, ""))
    p.run_hook(path, [], timeout=10)
    assert len(fake.popens()) == 1 and fake.runs() == [], fake.calls


@pytest.mark.parametrize("case", ["source", "py", "windowsapps", "none"])
def test_fz01_py_dispatch(case, rig, monkeypatch, caplog):
    """FZ-01 (FC-B2): [source] `[sys.executable, path]`; frozen: [py] PATH `C:\\a;C:\\b` with
    `C:\\b\\py.exe` → `C:\\b\\py.exe`; [windowsapps] only the WindowsApps alias and
    `C:\\c\\python.exe` → `C:\\c\\python.exe`; [none] only the alias → no run, WARNING.
    `sys.executable` is never in a frozen argv."""
    hooks = _hooks()
    p, install = rig
    fake = install()
    alias_dir = "C:\\Users\\u\\AppData\\Local\\Microsoft\\WindowsApps"
    monkeypatch.setenv("LOCALAPPDATA", "C:\\Users\\u\\AppData\\Local")
    files = {"py": {"C:\\b\\py.exe"},
             "windowsapps": {alias_dir + "\\python.exe", "C:\\c\\python.exe"},
             "none": {alias_dir + "\\python.exe"}}.get(case, set())
    path_env = {"py": "C:\\a;C:\\b", "windowsapps": alias_dir + ";C:\\c",
                "none": alias_dir}.get(case, "C:\\a")
    monkeypatch.setenv("PATH", path_env)
    monkeypatch.setattr(hooks, "_isfile", lambda f: f in files)
    if case == "source":
        monkeypatch.delattr(sys, "frozen", raising=False)
    else:
        monkeypatch.setattr(sys, "frozen", True, raising=False)
    with caplog.at_level(logging.WARNING):
        r = p.run_hook("C:\\h\\hook.py", ["x"], timeout=10)
    argvs = [c[1] for c in fake.popens()]
    if case == "source":
        assert argvs == [[sys.executable, "C:\\h\\hook.py", "x"]], argvs
        return
    assert not any(sys.executable in a for a in argvs), argvs
    if case == "none":
        assert argvs == [] and r.rc is None, (argvs, r)
        assert any(rec.levelno == logging.WARNING for rec in caplog.records), caplog.text
    else:
        exe = "C:\\b\\py.exe" if case == "py" else "C:\\c\\python.exe"
        assert argvs == [[exe, "C:\\h\\hook.py", "x"]], argvs
