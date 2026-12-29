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

"""Characterization suite configuration.

Shared by every CHAR test module. Fixtures one module needs go in that
module.

- Every item under tests/characterization/ carries the `characterization`
  marker (CHAR selects on it), applied here, not per test.
- Every test binds its tmp_path into _subject (begin_test) and every patch
  made through _subject is undone after it.
"""

from pathlib import Path

import pytest

from tests.characterization import _subject

HERE = Path(__file__).resolve().parent


def pytest_collection_modifyitems(config, items):
    # Conftest hooks see the whole session; mark only this directory's items.
    for item in items:
        if HERE in Path(item.path).resolve().parents:
            item.add_marker(pytest.mark.characterization)


@pytest.fixture(autouse=True)
def _subject_patches_undone(tmp_path):
    _subject.begin_test(tmp_path)
    yield
    _subject.undo_patches()
