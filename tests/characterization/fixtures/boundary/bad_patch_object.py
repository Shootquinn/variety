"""B-02 known-bad (not collected; parsed by test_adapter_boundary.py): patch-object, rule 3."""

from unittest import mock

from tests.characterization import _subject
from variety.Util import Util


def body(monkeypatch):
    monkeypatch.setattr(Util, "get_size", None)
    mock.patch.object(Util, "get_rating")
    monkeypatch.setattr(_subject.Util, "read_metadata", None)
