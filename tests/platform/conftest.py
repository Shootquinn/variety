### BEGIN LICENSE
# Copyright (c) 2026, Variety for Windows contributors
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License version 3, as published
# by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranties of
# MERCHANTABILITY, SATISFACTORY QUALITY, or FITNESS FOR A PARTICULAR
# PURPOSE.  See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program.  If not, see <http://www.gnu.org/licenses/>.
### END LICENSE

"""Fixtures for tests/platform.

`platform_factory`: the backend class the contract runs against, called as
`factory(root)`: FakePlatform.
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
