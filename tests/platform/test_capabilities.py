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

"""CP-01, CP-02, HS-01..HS-03: Windows capabilities and the hidden lock-screen path.

`WindowsPlatform().capabilities()`: no lock screen (Windows has no lock-screen backend;
the option is hidden), slideshow and fortune only when their tools are found, trash True.
"""

import pytest


def test_cp01_windows_capabilities_all_false():
    """CP-01: `tool_path` patched to None on the instance, so the value does not depend on
    the host PATH; lock_screen, slideshow and fortune False, trash True."""
    from variety.platform.base import Capabilities
    from variety.platform.windows import WindowsPlatform

    p = WindowsPlatform()
    p.tool_path = lambda name: None
    assert p.capabilities() == Capabilities(
        lock_screen=False, slideshow=False, fortune=False, trash=True)


@pytest.mark.parametrize("case", ["present", "absent", "raises"])
def test_cp02_capabilities_computed(case):
    """CP-02: `tool_path` patched on the instance. [present]
    `variety-slideshow` and `fortune` found → slideshow True,
    fortune True; [absent] (invariant) → both False; [raises] (invariant) `tool_path` raising
    RuntimeError → both False, no raise ("`capabilities()` never raises"). lock_screen False and
    trash True in every case."""
    from variety.platform.base import Capabilities
    from variety.platform.windows import WindowsPlatform

    p = WindowsPlatform()
    asked = []

    def tool_path(name):
        asked.append(name)
        if case == "raises":
            raise RuntimeError("tool_path failed")
        return ("C:\\t\\%s.exe" % name) if case == "present" else None

    p.tool_path = tool_path
    found = case == "present"
    assert p.capabilities() == Capabilities(
        lock_screen=False, slideshow=found, fortune=found, trash=True), asked
    if case == "present":
        # The stub answers any name, so the names asked are pinned.
        assert sorted(asked) == ["fortune", "variety-slideshow"], asked


# ---------------------------------------------------------------- HS-01..HS-03

import ast  # noqa: E402
from pathlib import Path  # noqa: E402


from tests.core.conftest import scheduler, ui  # noqa: E402,F401 - fixtures for HS-02

WINDOWS_PKG = Path(__file__).resolve().parents[2] / "variety" / "platform" / "windows"


def test_hs01_no_windows_lock_screen_apply():
    """HS-01 (invariant; lock screen hidden on Windows): no module in variety/platform/windows/
    defines `_apply_lock_screen`; `WindowsPlatform._apply_lock_screen` is the base body
    (which raises); `set_lock_screen` is a super-return (BO-01)."""
    from tests.platform.windows.test_wallpaper_mapping import _is_super_return, _windows_class_ast
    from variety.platform.base import Platform
    from variety.platform.windows import WindowsPlatform

    modules = sorted(WINDOWS_PKG.glob("*.py"))
    assert modules, WINDOWS_PKG
    defs = [(p.name, n.lineno) for p in modules
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == "_apply_lock_screen"]
    assert defs == [], defs
    assert WindowsPlatform._apply_lock_screen is Platform._apply_lock_screen
    methods = {n.name: n for n in _windows_class_ast().body if isinstance(n, ast.FunctionDef)}
    assert "set_lock_screen" in methods and _is_super_return(methods["set_lock_screen"])


@pytest.mark.parametrize("case", ["false", "true"])
def test_hs02_engine_lock_screen_path(case, tmp_path, monkeypatch, scheduler, ui):  # noqa: F811
    """HS-02 (hook precedence): engine on FakePlatform through do_set_wp with
    change_lock_screen on and no set_lock_screen hook. [false] (zero, invariant)
    lock_screen=False → set_lock_screen called once and returns False, _apply_wallpaper
    once, _apply_lock_screen never. [true] (standing known-bad control) lock_screen=True →
    _apply_lock_screen once."""
    from tests.core._engine_support import (_engine, _engine_cls, _images, _on_thread,
                                            _platform_names)
    from variety.platform import get_platform

    a, _b = _images(tmp_path)
    engine, _runs = _engine(tmp_path, monkeypatch, scheduler, ui, current=None, auto_changed=False)
    engine.options.change_lock_screen = True
    engine.options.set_lock_screen_script = str(tmp_path / "none")
    platform = get_platform()
    platform.set_capabilities(lock_screen=(case == "true"))
    real = platform.set_lock_screen
    results = []

    def set_lock_screen(path, mode, *, auto="manual", original=None, script=None):
        results.append(real(path, mode, auto=auto, original=original, script=script))
        return results[-1]

    monkeypatch.setattr(platform, "set_lock_screen", set_lock_screen)
    try:
        _on_thread(lambda: engine.do_set_wp(a, _engine_cls().RefreshLevel.ALL))
    finally:
        engine.stop()
    assert len(_platform_names("_apply_wallpaper")) == 1, platform.calls
    assert _platform_names("run_hook") == [], platform.calls
    if case == "false":
        assert results == [False], results
        assert _platform_names("_apply_lock_screen") == [], platform.calls
    else:
        assert results == [True], results
        assert len(_platform_names("_apply_lock_screen")) == 1, platform.calls


def test_hs03_windows_set_lock_screen_without_hook(tmp_path):
    """HS-03 (invariant): WindowsPlatform.set_lock_screen with no hook
    (`script` absent) returns False; run_hook, _apply_wallpaper and _apply_lock_screen are
    never called. No registry or SPI call is reached, so no lift."""
    from variety.platform.windows import WindowsPlatform

    platform = WindowsPlatform()
    calls = []
    for name in ("run_hook", "_apply_wallpaper", "_apply_lock_screen"):
        setattr(platform, name, lambda *a, _n=name, **k: calls.append((_n, a, k)))
    result = platform.set_lock_screen(str(tmp_path / "a.jpg"), "zoom",
                                      script=str(tmp_path / "none"))
    assert (result, calls) == (False, []), (result, calls)
