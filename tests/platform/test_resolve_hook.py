"""RH-01: hook resolution edge cases (TP-5.3, `[5.3]`; RH-2, S12r N-1, S1 ruling; S12 FIX-11).
Base `resolve_hook`, run on FakePlatform."""

import logging

import pytest


@pytest.mark.parametrize("case", ["empty", "blank", "two"])
def test_rh01_resolve_hook(case, tmp_path, monkeypatch, caplog):
    """RH-01: cwd = a `tmp_path` holding a file named `.bat`: [empty] `script=""` → None;
    [blank] `script="  "` → None (no working-directory search); [two] `<tmp>\\s\\set_wallpaper.bat`
    and `.ps1` present, `script=<tmp>\\s\\set_wallpaper` → the `.bat` path and one WARNING
    naming both files (gameplan 5.3 known-bad)."""
    from variety.platform.fake import FakePlatform

    (tmp_path / ".bat").write_text("@echo off\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    p = FakePlatform(tmp_path / "fake")
    if case == "two":
        s = tmp_path / "s"
        s.mkdir()
        for ext in (".bat", ".ps1"):
            (s / ("set_wallpaper" + ext)).write_text("x\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING):
            got = p.resolve_hook("set_wallpaper", script=str(s / "set_wallpaper"))
        assert got == str(s / "set_wallpaper.bat"), got
        warns = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warns) == 1, warns
        assert "set_wallpaper.bat" in warns[0] and "set_wallpaper.ps1" in warns[0], warns
        return
    script = "" if case == "empty" else "  "
    assert p.resolve_hook("set_wallpaper", script=script) is None
