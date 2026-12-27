r"""CWR-01: `Util.copy_with_replace` onto an existing file (S16 known-bad finding).

`engine.prepare_config_folder` (`variety/core/engine.py:282-290`) calls `copy_with_replace`
for `<profile>\variety_latest_default.conf` on every start. On Windows `os.rename` onto an
existing target raises `FileExistsError` (WinError 183), so the second start of any profile
ended in `headless: engine.start raised` (MEASURED S16, `kb1` known-bad log). The write must
replace the existing file and leave no `.partial` behind.
"""

from variety.Util import Util


def test_cwr01_replaces_existing(tmp_path):
    """CWR-01: a second call onto the same target succeeds, the content is the second
    source's, and no `.partial` file remains."""
    src = tmp_path / "src.txt"
    dst = tmp_path / "dst.txt"
    src.write_text("first NAME\n", encoding="utf8")
    Util.copy_with_replace(str(src), str(dst), {"NAME": "a"})
    src.write_text("second NAME\n", encoding="utf8")
    Util.copy_with_replace(str(src), str(dst), {"NAME": "b"})
    assert dst.read_text(encoding="utf8") == "second b\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dst.txt", "src.txt"]
