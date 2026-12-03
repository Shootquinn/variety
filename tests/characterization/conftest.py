"""Characterization suite configuration (TP header; Design Notes, Characterization adapter).

Shared by 1.3, 1.4a and 1.4b; none of them edits it. Fixtures a sub-task
needs go in its own test module.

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
