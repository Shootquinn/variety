"""EX-01, XC-01: example hooks and the `$HOME` map (TP-5.3, `[5.3b]`; gameplan 5.3 "stop copying
bash scripts", "ship commented example hooks"; S8 N-4).

`prepare_config_folder` runs on an engine built without `__init__` (it reads the profile path
and, from [5.4c], the platform's known folders, and sets the folder attributes) against a profile in `tmp_path`; the profile module's
globals are restored by monkeypatch. On Windows (`os.name == "nt"`) the scripts folder gets
`set_wallpaper.bat.example`, `get_wallpaper.bat.example`, `set_lock_screen.bat.example` when
absent and never the extensionless bash scripts.
"""

import ast
import inspect
import os
import textwrap

import pytest

EXAMPLES = ("set_wallpaper.bat.example", "get_wallpaper.bat.example",
            "set_lock_screen.bat.example")
BASH = ("set_wallpaper", "get_wallpaper", "set_lock_screen")


def _prepared(tmp_path, monkeypatch, before=None):
    from tests.core._engine_support import _engine_cls
    from variety import profile as profile_mod

    for name in ("__profile_path", "__default_path", "__profiles_root"):
        monkeypatch.setattr(profile_mod, name, getattr(profile_mod, name))
    profile = tmp_path / "profile"
    if before:
        (profile / "scripts").mkdir(parents=True)
        for name, text in before.items():
            (profile / "scripts" / name).write_text(text, encoding="utf-8")
    profile_mod.set_profile_path(str(profile), default=str(tmp_path / "default"),
                                 profiles=str(tmp_path / "profiles"))
    cls = _engine_cls()
    engine = cls.__new__(cls)
    # prepare_config_folder reads known_folders() for ${system_wallpapers} ([5.4c])
    from variety.platform.fake import FakePlatform

    engine.platform = FakePlatform(tmp_path / "fake")
    engine.prepare_config_folder()
    return profile / "scripts"


@pytest.mark.parametrize("case", ["copied", "kept"])
def test_ex01_example_hooks(case, tmp_path, monkeypatch):
    """EX-01: [copied] empty profile → the three `.bat.example` files exist and no
    extensionless script; [kept] an existing `set_wallpaper.bat.example` with user text is not
    overwritten."""
    assert os.name == "nt"
    if case == "copied":
        scripts = _prepared(tmp_path, monkeypatch)
        assert sorted(p.name for p in scripts.iterdir() if p.name in EXAMPLES) == sorted(EXAMPLES)
        assert [n for n in BASH if (scripts / n).exists()] == []
        # `[8.3] fix 2` (review S17r-11; W2-SE1 F-6): the example names the option and its file
        text = (scripts / "set_lock_screen.bat.example").read_text(encoding="utf-8")
        assert "change_lock_screen" in text and "variety.conf" in text, text
    else:
        user = "REM my hook\n"
        scripts = _prepared(tmp_path, monkeypatch, {"set_wallpaper.bat.example": user})
        assert (scripts / "set_wallpaper.bat.example").read_text(encoding="utf-8") == user


def test_xc01_no_home_map():
    """XC-01 (S8 N-4): `engine._maybe_copy_script` holds no `"$HOME"` string constant."""
    from tests.core._engine_support import _engine_cls

    src = textwrap.dedent(inspect.getsource(_engine_cls()._maybe_copy_script))
    consts = [n.value for n in ast.walk(ast.parse(src))
              if isinstance(n, ast.Constant) and isinstance(n.value, str) and "$HOME" in n.value]
    assert consts == [], consts
