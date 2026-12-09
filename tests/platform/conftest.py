"""Fixtures for tests/platform (TP-2.3).

`platform_factory`: the backend class the contract runs against, called as
`factory(root)`. FakePlatform now; Phase 2 adds WindowsPlatform with mocks.
Known-bad control: with `VARIETY_CONTRACT_BACKEND=eager` the factory is
`EagerFake` (tests/platform/fixtures/eager_fake.py) and PC-05[rc3] must fail.
Imports are inside the fixture so a missing package fails each case.
"""

import importlib
import os

import pytest

_BACKENDS = {
    "fake": ("variety.platform.fake", "FakePlatform"),
    "eager": ("tests.platform.fixtures.eager_fake", "EagerFake"),
}
_SELECTED = os.environ.get("VARIETY_CONTRACT_BACKEND", "fake")


@pytest.fixture(params=[_SELECTED], ids=lambda k: _BACKENDS[k][1])
def platform_factory(request):
    mod, name = _BACKENDS[request.param]
    return getattr(importlib.import_module(mod), name)
