"""CP-01: Windows capabilities (TP-4.1b, `[4.1b2]`; TP-4.3 row (a); W2-SE F-5).

`WindowsPlatform().capabilities()` reports every field False: no lock screen (4.3 hide path,
Quinn 2026-12-09 [Q-7] declined), no slideshow, no fortune, no trash until 5.2.
"""


def test_cp01_windows_capabilities_all_false():
    """CP-01 (RED-B: the skeleton raises NotImplementedError)."""
    from variety.platform.base import Capabilities
    from variety.platform.windows import WindowsPlatform

    assert WindowsPlatform().capabilities() == Capabilities(
        lock_screen=False, slideshow=False, fortune=False, trash=False)
