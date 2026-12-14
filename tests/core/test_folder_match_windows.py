r"""FP-01, FV-01, SR-01: folder matching on Windows paths (TP-5.4a commit 4, D-14a-1..4).
`Util.folderpath` = `join(normcase(normpath(folder)), "")`; `engine.get_source` and
`determine_favorites_operation` normcase the file path; `"others"` maps to `""`."""

import os

import pytest

from tests.core._engine_support import _make_engine
from variety.Options import Options
from variety.Util import Util

FP01 = {
    "drive": ("C:/a/b", "c:\\a\\b\\"),
    "trailing": ("C:\\a\\b\\", "c:\\a\\b\\"),
    "root": ("C:\\", "c:\\"),
}


@pytest.mark.parametrize("case", sorted(FP01))
def test_fp01_folderpath(case):
    """FP-01 (D-14a-1): [drive] `C:/a/b` → `c:\\a\\b\\`; [trailing] `C:\\a\\b\\` → `c:\\a\\b\\`;
    [root] `C:\\` → `c:\\`."""
    folder, want = FP01[case]
    assert Util.folderpath(folder) == want


def _file(folder, name):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "wb") as f:
        f.write(b"x")
    return path


@pytest.mark.parametrize("case", ["get_source", "fav_op"])
def test_fv01_favorites_and_source_match(case, tmp_path, monkeypatch, scheduler, ui):
    """FV-01 (D-14a-2/3): engine on FakePlatform, favorites `<tmp>\\Fav`, source folder
    `<tmp>\\Src`: [get_source] files `<tmp lower>\\src\\x.jpg` and `<TMP UPPER>\\SRC\\X.JPG` →
    that source; [fav_op] a file
    named through `<tmp upper>\\SRC\\` with op `move` for `<tmp>\\Src` → `move`."""
    src = str(tmp_path / "Src")
    _file(src, "x.jpg")
    conf = "favorites_folder = %s\n" % (tmp_path / "Fav")
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui, conf=conf)
    if case == "get_source":
        source = [True, Options.SourceType.FOLDER, src]
        engine.options.sources = [source]
        assert engine.get_source(os.path.join(src.lower(), "x.jpg")) == source
        assert engine.get_source(os.path.join(src.upper(), "X.JPG")) == source  # S15 ctl9f
    else:
        engine.options.favorites_operations = [[src, "move"]]
        assert engine.determine_favorites_operation(os.path.join(src.upper(), "x.jpg")) == "move"


def test_sr01_others(tmp_path, monkeypatch, scheduler, ui):
    """SR-01 (D-14a-4): favorites op `others:move`, a file in an unlisted folder → `move`."""
    f = _file(str(tmp_path / "elsewhere"), "y.jpg")
    engine = _make_engine(tmp_path, monkeypatch, scheduler, ui,
                          conf="favorites_folder = %s\n" % (tmp_path / "Fav"))
    engine.options.favorites_operations = [["others", "move"]]
    assert engine.determine_favorites_operation(f) == "move"
