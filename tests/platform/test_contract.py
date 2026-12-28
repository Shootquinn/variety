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

"""PC-01..PC-22: the Platform contract and its hook precedence.

Every row except PC-01/PC-02 runs against `platform_factory(root)`
(tests/platform/conftest.py). Hook precedence rows observe
the backend through instance spies, so they hold for any backend: `run_hook`
is replaced by a scripted runner and `_apply_wallpaper`, `_read_wallpaper`,
`_apply_lock_screen` by recorders. The template methods on the base class
(`set_wallpaper`, `get_wallpaper`, `set_lock_screen`) must call
`self.resolve_hook`, `self.run_hook`, `self.capabilities` and those three.

API under test:
`variety.platform` exports `Platform`, `DisplayGeometry`, `Capabilities`,
`HookResult(rc, stdout, timed_out)`, `NoInstance`. Hook files are
`<known_folders()["config"]>/scripts/<name><ext>`. `run_hook(path, args, *,
timeout=10) -> HookResult`. `acquire_instance(profile)` returns a lock
with `release()` or None. `ipc_serve(profile, handler)` returns a server
with `close()`; `handler(argv) -> str | None`. FakePlatform: `calls` is a list
of `(name, args_tuple)`; `set_tool`, `set_font`.

Profiles: `profile` is a profile directory path,
keyed by `profile_key` (normcase, abspath, expanduser); `get_autostart(profile)`,
`set_autostart(enabled, profile)`; `resolve_hook(name, *, script=None)` with a
configured `script` authoritative; the three precedence bodies take `script=`
and pass it to `resolve_hook`; `known_folders()` gains `profiles`.

Imports are inside each test so a missing package fails each case.
"""

import dataclasses
import importlib
import inspect
import os
from pathlib import Path

import pytest

ABSTRACT_21 = {
    "get_wallpaper", "set_wallpaper", "resolve_hook", "run_hook", "set_lock_screen",
    "acquire_instance", "ipc_serve", "ipc_send", "get_autostart", "set_autostart",
    "open_path", "open_url", "edit_file", "trash", "known_folders", "tool_path",
    "subprocess_kwargs", "display_geometry", "find_font_file", "text_scale", "capabilities",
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
    """PC-01: `Platform.__abstractmethods__` equals the 21-name literal (`text_scale`
    follows `find_font_file`)."""
    assert len(ABSTRACT_21) == 21
    assert set(_pkg().Platform.__abstractmethods__) == ABSTRACT_21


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


@pytest.fixture
def profiles(tmp_path):
    """Two profile directory paths under tmp_path (`profile` is a directory path)."""
    return str(tmp_path / "profiles" / "default"), str(tmp_path / "profiles" / "work")


@pytest.mark.parametrize("case", ["same_profile", "independent", "normalized"])
def test_pc10_single_instance(platform, profiles, case):
    """PC-10: first acquire wins, second None, release then reacquire wins; two profiles independent; [normalized] same `profile_key` is the same instance."""
    p, q = profiles
    if case == "same_profile":
        first = platform.acquire_instance(p)
        assert first is not None
        assert platform.acquire_instance(p) is None
        first.release()
        again = platform.acquire_instance(p)
        assert again is not None
        again.release()
    elif case == "independent":
        a = platform.acquire_instance(p)
        b = platform.acquire_instance(q)
        assert a is not None and b is not None
        a.release()
        b.release()
    else:
        held = platform.acquire_instance(p)
        assert held is not None
        try:
            assert platform.acquire_instance(p.upper() + os.sep) is None
        finally:
            held.release()


@pytest.mark.parametrize("case", ["reply", "none_reply", "no_server"])
def test_pc11_ipc(platform, profiles, case):
    """PC-11: `ipc_send` returns the handler's string; handler None → ""; no server → NoInstance."""
    pkg = _pkg()
    p = profiles[0]
    if case == "no_server":
        with pytest.raises(pkg.NoInstance):
            platform.ipc_send(p, ["--next"])
        return
    seen = []

    def handler(argv):
        seen.append(list(argv))
        return None if case == "none_reply" else "ok: " + " ".join(argv)

    server = platform.ipc_serve(p, handler)
    try:
        rv = platform.ipc_send(p, ["--next", "--quiet"])
    finally:
        server.close()
    assert seen == [["--next", "--quiet"]]
    assert rv == ("" if case == "none_reply" else "ok: --next --quiet")


# ------------------------------------------------------------ shell actions


@pytest.mark.parametrize("case", ["round_trip", "per_profile"])
def test_pc12_autostart(platform, profiles, case):
    """PC-12: set True → get True; set False → get False (profile = config); [per_profile] state is per profile."""
    config = platform.known_folders()["config"]
    if case == "round_trip":
        platform.set_autostart(True, config)
        assert platform.get_autostart(config) is True
        platform.set_autostart(False, config)
        assert platform.get_autostart(config) is False
    else:
        a = profiles[1]
        platform.set_autostart(True, a)
        assert platform.get_autostart(a) is True
        assert platform.get_autostart(config) is False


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
    """PC-15: keys exactly config, cache, pictures, system_wallpapers, profiles; all absolute."""
    folders = platform.known_folders()
    assert set(folders) == {"config", "cache", "pictures", "system_wallpapers", "profiles"}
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


# ------------------------------------------------------------ configured hook paths


@pytest.mark.parametrize("case", ["ext_added", "ext_given", "extless_only", "authoritative"])
def test_pc20_configured_hook_path(platform, tmp_path, case):
    """PC-20: a configured `script` path is the hook base: extension added or given; extensionless never a hook; no fallback to the default folder."""
    custom = tmp_path / "custom"
    custom.mkdir()
    default = Path(platform.known_folders()["config"]) / "scripts"
    default.mkdir(parents=True, exist_ok=True)
    (default / "set_wallpaper.bat").write_text("rem default\n", encoding="utf-8")
    script = custom / "hook"
    if case == "ext_added":
        (custom / "hook").write_text("#!/bin/bash\n", encoding="utf-8")
        (custom / "hook.cmd").write_text("rem custom\n", encoding="utf-8")
        want = custom / "hook.cmd"
    elif case == "ext_given":
        script = custom / "hook.ps1"
        script.write_text("# custom\n", encoding="utf-8")
        want = script
    elif case == "extless_only":
        (custom / "hook").write_text("#!/bin/bash\n", encoding="utf-8")
        want = None
    else:
        want = None
    got = platform.resolve_hook("set_wallpaper", script=str(script))
    if want is None:
        assert got is None
    else:
        assert got is not None and Path(got) == want


@pytest.mark.parametrize("member", ["set_wallpaper", "get_wallpaper", "set_lock_screen"])
def test_pc21_precedence_passes_script(probe, monkeypatch, member):
    """PC-21: each precedence body calls `resolve_hook(<name>, script=<script>)`."""
    seen = []

    def resolve_hook(name, *, script=None):
        seen.append((name, script))
        return None

    monkeypatch.setattr(probe.p, "resolve_hook", resolve_hook)
    probe.set_caps(monkeypatch, lock_screen=True)
    s = "C:/cfg/custom/%s_hook" % member
    if member == "get_wallpaper":
        probe.p.get_wallpaper(script=s)
    else:
        getattr(probe.p, member)(WP, "zoom", script=s)
    assert seen == [(member, s)]


@pytest.mark.parametrize("case", ["default", "set"])
def test_pc22_text_scale(case, tmp_path):
    """PC-22: `Platform.text_scale() -> float`, the OS text factor,
    1.0 to `TEXT_SCALE_MAX` (2.25, `variety/platform/base.py`). [default] the fake returns the
    float 1.0; [set] after `set_text_scale(1.5)` it returns 1.5 and records
    `("text_scale", ())` in `calls`."""
    from variety.platform import base
    from variety.platform.fake import FakePlatform

    assert base.TEXT_SCALE_MAX == 2.25
    fake = FakePlatform(str(tmp_path))
    if case == "set":
        fake.set_text_scale(1.5)
    got = fake.text_scale()
    assert type(got) is float and got == (1.5 if case == "set" else 1.0), got
    assert fake.calls[-1] == ("text_scale", ()), fake.calls[-3:]
