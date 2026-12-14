"""FI-01: `Util.file_in` case-insensitive with a separator boundary (TP-5.4a commit 2, M6).
`file_in` = `normcase(normpath(file))` equals or starts with `join(normcase(normpath(folder)), "")`."""

import pytest

from variety.Util import Util

FI01 = {
    "case": ("C:\\A\\b.jpg", "c:\\a", True),
    "sibling": ("C:\\f2\\x.jpg", "C:\\f", False),
    "equal": ("C:\\f", "C:\\f\\", True),
    "nested": ("C:\\f\\g\\x.jpg", "C:/f", True),
}


@pytest.mark.parametrize("case", sorted(FI01))
def test_fi01_file_in(case):
    """FI-01: [case] True; [sibling] `C:\\f2\\x.jpg` not in `C:\\f`; [equal] a folder is in
    itself; [nested] mixed separators."""
    file, folder, want = FI01[case]
    assert Util.file_in(file, folder) is want
