"""PC-01..PC-19: the Platform contract (TP-2.3; Design Notes, Hook precedence).

Every row except PC-01/PC-02 runs against `platform_factory(root)`
(tests/platform/conftest.py; FakePlatform now). Hook precedence rows observe
the backend through instance spies, so they hold for any backend: `run_hook`
is replaced by a scripted runner and `_apply_wallpaper`, `_read_wallpaper`,
`_apply_lock_screen` by recorders. The template methods on the base class
(`set_wallpaper`, `get_wallpaper`, `set_lock_screen`) must call
`self.resolve_hook`, `self.run_hook`, `self.capabilities` and those three.

API under test (DECLARED at the 2.3 red stage; frozen at the suite review):
`variety.platform` exports `Platform`, `DisplayGeometry`, `Capabilities`,
`HookResult(rc, stdout, timed_out)`, `NoInstance`. Hook files are
`<known_folders()["config"]>/scripts/<name><ext>`. `run_hook(path, args, *,
timeout=10) -> HookResult`. `acquire_instance(profile_id)` returns a lock
with `release()` or None. `ipc_serve(profile_id, handler)` returns a server
with `close()`; `handler(argv) -> str | None`. FakePlatform: `calls` is a list
of `(name, args_tuple)`; `set_tool`, `set_font`.

Imports are inside each test so a missing package fails each case.
"""

import dataclasses
import importlib
import inspect
from pathlib import Path

import pytest

ABSTRACT_20 = {
    "get_wallpaper", "set_wallpaper", "resolve_hook", "run_hook", "set_lock_screen",
    "acquire_instance", "ipc_serve", "ipc_send", "get_autostart", "set_autostart",
    "open_path", "open_url", "edit_file", "trash", "known_folders", "tool_path",
    "subprocess_kwargs", "display_geometry", "find_font_file", "capabilities",
}
MODES = ("os", "zoom", "centered", "scaled", "stretched", "spanned", "wallpaper")
HOOK_EXTS = (".bat", ".cmd", ".ps1", ".py")
HOOK_TIMEOUT = 10

WP = "C:/pics/wall.jpg"
ORIG = "C:/pics/original.jpg"
BACKEND = "C:/backend/current.jpg"


def _pkg():
    return importlib.import_module("variety.platform")


def build_backend(factory, root):
    """The contract fixture's constructor: a class that cannot be built fails naming itself."""
    try:
        return factory(root)
    except TypeError as e:
        pytest.fail("contract: %s does not implement Platform: %s" % (factory.__name__, e))


@pytest.fixture
def platform(platform_factory, tmp_path):
    root = tmp_path / "platform_root"
    root.mkdir()
    return build_backend(platform_factory, root)


class Probe:
    """Scripted hooks and recorded backend calls on one platform instance."""

    def __init__(self, p, monkeypatch):
        self.p = p
        self.log = []
        self.results = {}
        self.read_value = BACKEND
        self.caps = None
        default = inspect.signature(type(p).run_hook).parameters.get("timeout")
        self._default_timeout = None if default is None else default.default

        def run_hook(path, args, **kw):
            name = Path(path).stem
            self.log.append(("hook", name, [str(a) for a in args],
                             kw.get("timeout", self._default_timeout)))
            rc, stdout, timed_out = self.results[name]
            return _pkg().HookResult(rc=rc, stdout=stdout, timed_out=timed_out)

        def apply_wallpaper(path, mode):
            self.log.append(("apply", str(path), mode))

        def read_wallpaper():
            self.log.append(("read",))
            return self.read_value

        def apply_lock_screen(path, mode):
            self.log.append(("apply_lock", str(path), mode))

        monkeypatch.setattr(p, "run_hook", run_hook)
        monkeypatch.setattr(p, "_apply_wallpaper", apply_wallpaper)
        monkeypatch.setattr(p, "_read_wallpaper", read_wallpaper)
        monkeypatch.setattr(p, "_apply_lock_screen", apply_lock_screen)

    def scripts(self):
        d = Path(self.p.known_folders()["config"]) / "scripts"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def hook(self, name, rc=0, stdout="", timed_out=False, ext=".bat"):
        (self.scripts() / (name + ext)).write_text("rem hook\n", encoding="utf-8")
        self.results[name] = (rc, stdout, timed_out)

    def set_caps(self, monkeypatch, lock_screen):
        caps = _pkg().Capabilities(lock_screen=lock_screen, slideshow=False, fortune=False,
                                   trash=True)
        monkeypatch.setattr(self.p, "capabilities", lambda: caps)

    def kinds(self):
        return [e[0] for e in self.log]


@pytest.fixture
def probe(platform, monkeypatch):
    return Probe(platform, monkeypatch)


# ------------------------------------------------------------ interface


def test_pc01_abstract_member_set():
    """PC-01: `Platform.__abstractmethods__` equals the 20-name literal."""
    assert set(_pkg().Platform.__abstractmethods__) == ABSTRACT_20


def test_pc02_broken_fake_rejected(tmp_path):
    """PC-02 (known-bad): BrokenFake without `get_wallpaper` cannot be built; the contract fixture names it."""
    from tests.platform.fixtures.broken_fake import BrokenFake
    with pytest.raises(TypeError, match="get_wallpaper"):
        BrokenFake(tmp_path)
    with pytest.raises(pytest.fail.Exception, match=r"contract: BrokenFake does not implement"):
        build_backend(BrokenFake, tmp_path)


# ------------------------------------------------------------ wallpaper


@pytest.mark.parametrize("case", ["round_trip", "bad_mode"])
def test_pc03_round_trip_and_mode_set(platform, case):
    """PC-03: set then get returns the path for each of the 7 modes; another mode → ValueError."""
    if case == "round_trip":
        for i, mode in enumerate(MODES):
            path = "C:/pics/w%d.jpg" % i
            platform.set_wallpaper(path, mode)
            assert platform.get_wallpaper() == path, mode
    else:
        with pytest.raises(ValueError):
            platform.set_wallpaper(WP, "tiled")


@pytest.mark.parametrize("present, winner", [
    (HOOK_EXTS, ".bat"),
    (HOOK_EXTS[1:], ".cmd"),
    (HOOK_EXTS[2:], ".ps1"),
    (HOOK_EXTS[3:], ".py"),
    ((), None),
], ids=["bat", "cmd", "ps1", "py", "bash_only"])
def test_pc04_resolve_hook_order(platform, present, winner):
    """PC-04: `.bat` > `.cmd` > `.ps1` > `.py`; an extensionless (bash) `set_wallpaper` alone → None."""
    d = Path(platform.known_folders()["config"]) / "scripts"
    d.mkdir(parents=True, exist_ok=True)
    (d / "set_wallpaper").write_text("#!/bin/bash\n", encoding="utf-8")
    for ext in present:
        (d / ("set_wallpaper" + ext)).write_text("x\n", encoding="utf-8")
    got = platform.resolve_hook("set_wallpaper")
    if winner is None:
        assert got is None
    else:
        assert got is not None and Path(got).name == "set_wallpaper" + winner
        assert Path(got).parent == d


@pytest.mark.parametrize("case, expected", [
    ("no_hook", ["apply"]),
    ("rc0", ["hook", "apply"]),
    ("rc3", ["hook"]),
    ("rc1", ["hook", "apply"]),
    ("timeout", ["hook", "apply"]),
])
def test_pc05_set_precedence(probe, case, expected):
    """PC-05: no hook → apply once; rc 0 → hook then apply; rc 3 → hook only; rc 1 → hook then apply; timeout → apply."""
    if case == "rc0":
        probe.hook("set_wallpaper", rc=0)
    elif case == "rc3":
        probe.hook("set_wallpaper", rc=3)
    elif case == "rc1":
        probe.hook("set_wallpaper", rc=1)
    elif case == "timeout":
        probe.hook("set_wallpaper", rc=None, timed_out=True)
    probe.p.set_wallpaper(WP, "zoom")
    assert probe.kinds() == expected, probe.log
    if "apply" in expected:
        assert probe.log[-1] == ("apply", WP, "zoom")


@pytest.mark.parametrize("case", ["explicit", "original_none"])
def test_pc06_hook_argv(probe, case):
    """PC-06: the hook gets `[path, auto, original, mode]`; original None → path; timeout 10 s."""
    probe.hook("set_wallpaper", rc=0)
    if case == "explicit":
        probe.p.set_wallpaper(WP, "spanned", auto="refresh", original=ORIG)
        want = [WP, "refresh", ORIG, "spanned"]
    else:
        probe.p.set_wallpaper(WP, "spanned")
        want = [WP, "manual", WP, "spanned"]
    hooks = [e for e in probe.log if e[0] == "hook"]
    assert hooks == [("hook", "set_wallpaper", want, HOOK_TIMEOUT)], probe.log


@pytest.mark.parametrize("case, hook, expected", [
    ("no_hook", None, BACKEND),
    ("rc0_stdout", (0, "  C:/hook/wall.jpg \r\n"), "C:/hook/wall.jpg"),
    ("rc0_empty", (0, " \r\n"), BACKEND),
    ("rc_nonzero", (1, "C:/hook/wall.jpg\n"), BACKEND),
])
def test_pc07_get_precedence(probe, case, hook, expected):
    """PC-07: no hook → backend; rc 0 non-empty stdout → stripped stdout; rc 0 empty → backend; rc ≠ 0 → backend."""
    if hook is not None:
        probe.hook("get_wallpaper", rc=hook[0], stdout=hook[1])
    assert probe.p.get_wallpaper() == expected
    if hook is not None:
        assert probe.log[0][:2] == ("hook", "get_wallpaper"), probe.log


@pytest.mark.parametrize("case, cap, hook_rc, expected_log, expected_rv", [
    ("cap_no_hook", True, None, ["apply_lock"], True),
    ("cap_hook_rc3", True, 3, ["hook"], True),
    ("nocap_hook", False, 0, ["hook"], True),
    ("nocap_no_hook", False, None, [], False),
])
def test_pc08_lock_screen(probe, monkeypatch, case, cap, hook_rc, expected_log, expected_rv):
    """PC-08: lock screen follows the set rule with the capability; without it the hook alone runs, else False and no call."""
    probe.set_caps(monkeypatch, lock_screen=cap)
    if hook_rc is not None:
        probe.hook("set_lock_screen", rc=hook_rc)
    rv = probe.p.set_lock_screen(WP, "zoom")
    assert probe.kinds() == expected_log, probe.log
    assert rv is expected_rv
    for e in probe.log:
        if e[0] == "hook":
            assert e[1:3] == ("set_lock_screen", [WP, "manual", WP, "zoom"])


def test_pc09_capabilities_record(platform):
    """PC-09: Capabilities is frozen with exactly lock_screen, slideshow, fortune, trash, all bool."""
    pkg = _pkg()
    caps = platform.capabilities()
    assert type(caps) is pkg.Capabilities
    assert dataclasses.is_dataclass(caps)
    assert [f.name for f in dataclasses.fields(caps)] == ["lock_screen", "slideshow", "fortune", "trash"]
    assert all(type(getattr(caps, f)) is bool for f in ("lock_screen", "slideshow", "fortune", "trash"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        caps.trash = not caps.trash


# ------------------------------------------------------------ instance, IPC


@pytest.mark.parametrize("case", ["same_profile", "independent"])
def test_pc10_single_instance(platform, case):
    """PC-10: first acquire wins, second None, release then reacquire wins; two profile ids independent."""
    if case == "same_profile":
        first = platform.acquire_instance("default")
        assert first is not None
        assert platform.acquire_instance("default") is None
        first.release()
        again = platform.acquire_instance("default")
        assert again is not None
        again.release()
    else:
        a = platform.acquire_instance("default")
        b = platform.acquire_instance("profile2")
        assert a is not None and b is not None
        a.release()
        b.release()


@pytest.mark.parametrize("case", ["reply", "none_reply", "no_server"])
def test_pc11_ipc(platform, case):
    """PC-11: `ipc_send` returns the handler's string; handler None → ""; no server → NoInstance."""
    pkg = _pkg()
    if case == "no_server":
        with pytest.raises(pkg.NoInstance):
            platform.ipc_send("default", ["--next"])
        return
    seen = []

    def handler(argv):
        seen.append(list(argv))
        return None if case == "none_reply" else "ok: " + " ".join(argv)

    server = platform.ipc_serve("default", handler)
    try:
        rv = platform.ipc_send("default", ["--next", "--quiet"])
    finally:
        server.close()
    assert seen == [["--next", "--quiet"]]
    assert rv == ("" if case == "none_reply" else "ok: --next --quiet")


# ------------------------------------------------------------ shell actions


def test_pc12_autostart(platform):
    """PC-12: set True → get True; set False → get False."""
    platform.set_autostart(True)
    assert platform.get_autostart() is True
    platform.set_autostart(False)
    assert platform.get_autostart() is False


@pytest.mark.parametrize("member, arg", [
    ("open_path", "C:/pics"),
    ("open_url", "https://example.invalid/page"),
    ("edit_file", "C:/cfg/variety.conf"),
])
def test_pc13_open_actions_recorded(platform, member, arg):
    """PC-13: open_path, open_url, edit_file each recorded once with its argument."""
    getattr(platform, member)(arg)
    assert [c for c in platform.calls if c[0] == member] == [(member, (arg,))]


@pytest.mark.parametrize("case", ["existing", "missing"])
def test_pc14_trash(platform, tmp_path, case):
    """PC-14: trash an existing file → True and gone; a missing file → False."""
    f = tmp_path / "victim.jpg"
    if case == "existing":
        f.write_bytes(b"x")
        assert platform.trash(str(f)) is True
        assert not f.exists()
    else:
        assert platform.trash(str(f)) is False


def test_pc15_known_folders(platform):
    """PC-15: keys exactly config, cache, pictures, system_wallpapers; all absolute."""
    folders = platform.known_folders()
    assert set(folders) == {"config", "cache", "pictures", "system_wallpapers"}
    assert all(Path(v).is_absolute() for v in folders.values()), folders


@pytest.mark.parametrize("case", ["registered", "unknown"])
def test_pc16_tool_path(platform, tmp_path, case):
    """PC-16: a registered tool → its path; an unknown tool → None."""
    if case == "registered":
        exe = tmp_path / "magick.exe"
        platform.set_tool("magick", str(exe))
        assert platform.tool_path("magick") == str(exe)
    else:
        assert platform.tool_path("no-such-tool") is None


def test_pc17_subprocess_kwargs(platform):
    """PC-17: `subprocess_kwargs()` is a dict; FakePlatform's default is {}."""
    kw = platform.subprocess_kwargs()
    assert isinstance(kw, dict)
    if type(platform).__name__ == "FakePlatform":
        assert kw == {}


def test_pc18_display_geometry(platform):
    """PC-18: DisplayGeometry with int sizes, float scale, virtual ≥ primary on both axes."""
    g = platform.display_geometry()
    assert type(g) is _pkg().DisplayGeometry
    assert len(g.primary) == 2 and len(g.virtual) == 2
    assert all(type(v) is int for v in (*g.primary, *g.virtual)), g
    assert type(g.scale) is float
    assert g.virtual[0] >= g.primary[0] and g.virtual[1] >= g.primary[1], g


@pytest.mark.parametrize("case", ["mapped", "unknown"])
def test_pc19_find_font_file(platform, tmp_path, case):
    """PC-19: a mapped family/weight/style → its path; unknown → None."""
    if case == "mapped":
        ttf = tmp_path / "timesbi.ttf"
        platform.set_font("Serif", "bold", "italic", str(ttf))
        assert platform.find_font_file("Serif", "bold", "italic") == str(ttf)
    else:
        assert platform.find_font_file("No Such Family", "normal", "normal") is None
