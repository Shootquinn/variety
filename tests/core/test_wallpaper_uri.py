r"""UR-01: core `get_desktop_wallpaper` parses a `file:` URI (TP-4.1b, `[4.1b1]`; D-14b-5).

Behavior under test: after the quote strip, a value starting with `file:` →
`urllib.request.url2pathname(value, require_scheme=True)`; the `file://` substring removal
goes. The subject is `CommandsMixin.get_desktop_wallpaper` on a minimal object holding a
FakePlatform whose `_read_wallpaper` returns the URI and options with no get_wallpaper script
(no hook under the FakePlatform config folder, so the backend read runs).

Expected values MEASURED at the S7 red stage on 3.14.6 (`url2pathname(..., require_scheme=True)`):
`file:///C:/wp/a%20b.jpg` → `C:\wp\a b.jpg`; `file://server/share/a.jpg` → `\\server\share\a.jpg`.
"""

import types

import pytest

from variety.core.commands import CommandsMixin
from variety.platform.fake import FakePlatform

CASES = {
    "percent_encoded": ("file:///C:/wp/a%20b.jpg", "C:\\wp\\a b.jpg"),
    "unc": ("file://server/share/a.jpg", "\\\\server\\share\\a.jpg"),
}


@pytest.mark.parametrize("case", list(CASES))
def test_ur01_file_uri_parsed(case, tmp_path):
    """UR-01 (RED-B: the substring removal returns `/C:/wp/a%20b.jpg`, `server/share/a.jpg`)."""
    uri, want = CASES[case]
    platform = FakePlatform(tmp_path)
    platform._wallpaper = uri
    subject = types.SimpleNamespace(platform=platform,
                                    options=types.SimpleNamespace(get_wallpaper_script=None))
    assert CommandsMixin.get_desktop_wallpaper(subject) == want
