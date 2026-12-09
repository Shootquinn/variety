"""Live tests (TP-4.1c; harness rule 12): every item here runs inside
`preserved_desktop_state` through the autouse `desktop_state` fixture, which yields the
captured state. The plugin skips `live_windows` items without --run-live at setup (tryfirst),
before this fixture runs."""

import pytest


@pytest.fixture(autouse=True)
def desktop_state():
    from tests.live._desktop_state import preserved_desktop_state

    with preserved_desktop_state() as captured:
        yield captured
