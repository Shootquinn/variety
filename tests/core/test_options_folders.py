"""OF-01: `Options` folders from host state (TP-6.1b `[6.1b1]`; W2-SE1 F-4, S20r; OF-1;
`Options.py:22`, `:467`, `:736`, `:751` at `7826928`).

Interface fixed by this red stage: class attribute `Options.folders_provider` (None by
default); `Options` reads `pictures` and `system_wallpapers` through it and raises
`RuntimeError` naming `folders_provider` when it is None; `variety.host.run` sets it to
`platform.known_folders` after `get_platform()` and restores the previous value on return.
`get_platform` is patched to raise on `variety.platform` and on the modules that bound the name
(`variety.Options`, `variety.Util`; rule 11), so a body that still asks the process-global
platform fails.
"""

import os

import pytest

from tests.core._engine_support import _options
from tests.core.test_host import host_rig  # noqa: F401 - fixture (HM-01 rig; `loop=` S5)
from variety.Options import Options


def _no_global_platform(monkeypatch):
    import variety.Options as options_mod
    import variety.platform as platform_pkg
    import variety.Util as util_mod

    def boom():
        raise AssertionError("OF-01: get_platform() called")

    for mod in (platform_pkg, options_mod, util_mod):
        if hasattr(mod, "get_platform"):
            monkeypatch.setattr(mod, "get_platform", boom)


def _norm(p):
    return os.path.normcase(os.path.normpath(p))


@pytest.mark.parametrize("case", ["provider", "unset"])
def test_of01_options_folders(case, tmp_path, monkeypatch):
    """OF-01 (RED-B): [provider] `Options.folders_provider` = a stub callable, `get_platform`
    raising → `read()` of an empty config gives `slideshow_custom_folder` = the stub
    `pictures`, and `set_defaults()` gives the default folder source = the stub
    `system_wallpapers` (`read()` replaces the default `sources` with the config's and
    `sources.txt`, `Options.py` `read`; S7); [unset] provider None → `read()` raises
    RuntimeError naming `folders_provider`."""
    pictures = str(tmp_path / "stub" / "Pictures")
    walls = str(tmp_path / "stub" / "Wallpapers")
    stub = {"pictures": pictures, "system_wallpapers": walls,
            "config": str(tmp_path / "stub" / "config"),
            "cache": str(tmp_path / "stub" / "cache"),
            "profiles": str(tmp_path / "stub" / "profiles")}
    if case == "provider":
        monkeypatch.setattr(Options, "folders_provider", lambda: dict(stub), raising=False)
        _no_global_platform(monkeypatch)
        opts = _options(tmp_path, monkeypatch)
        assert _norm(opts.slideshow_custom_folder) == _norm(pictures), \
            opts.slideshow_custom_folder
        defaults = Options()
        defaults.set_defaults()
        folders = [s[2] for s in defaults.sources if s[1] == Options.SourceType.FOLDER]
        assert [_norm(f) for f in folders] == [_norm(walls)], defaults.sources
    else:
        monkeypatch.setattr(Options, "folders_provider", None, raising=False)
        with pytest.raises(RuntimeError, match="folders_provider"):
            _options(tmp_path, monkeypatch)


def test_of01_host_sets_provider(host_rig):
    """OF-01 [host] (RED-B): `host.run` on the HM-01 recorder platform → inside `run_loop`
    `Options.folders_provider()` returns the platform's `known_folders()`; after return the
    provider equals the value before the call."""
    sentinel = object()
    before = getattr(Options, "folders_provider", sentinel)
    seen = {}

    def loop(engine):
        provider = getattr(Options, "folders_provider", None)
        seen["folders"] = provider() if callable(provider) else provider
        seen["platform"] = engine.platform.known_folders()

    run, rec = host_rig
    assert run(loop=loop) == 0, rec
    assert seen["folders"] is not None and seen["folders"] == seen["platform"], seen
    assert getattr(Options, "folders_provider", sentinel) is before
