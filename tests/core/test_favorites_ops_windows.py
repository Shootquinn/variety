"""FO-01: `favorites_operations` split at the last colon (TP-5.4a commit 1, M4; survey §9.2).
`Options.py:166` splits each `folder:op` pair on every colon, so a drive letter splits."""

import pytest

from tests.core._engine_support import _options

FO01 = {
    "drive": ("C:\\x:copy", [["C:\\x", "copy"]]),
    "posix": ("/x/y:move", [["/x/y", "move"]]),
    "two": ("C:\\a:copy;D:\\b:move", [["C:\\a", "copy"], ["D:\\b", "move"]]),
}


@pytest.mark.parametrize("case", sorted(FO01))
def test_fo01_favorites_operations_parse(case, tmp_path, monkeypatch):
    """FO-01: [drive] `C:\\x:copy` → `[["C:\\x", "copy"]]`; [posix] `/x/y:move` →
    `[["/x/y", "move"]]`; [two] `C:\\a:copy;D:\\b:move` → two pairs."""
    text, want = FO01[case]
    opts = _options(tmp_path, monkeypatch, "favorites_operations = %s\n" % text)
    assert opts.favorites_operations == want
