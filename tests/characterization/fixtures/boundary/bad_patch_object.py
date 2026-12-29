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

"""B-02 known-bad (not collected; parsed by test_adapter_boundary.py): patch-object, rule 3."""

from unittest import mock

from tests.characterization import _subject
from variety.Util import Util


def body(monkeypatch):
    monkeypatch.setattr(Util, "get_size", None)
    mock.patch.object(Util, "get_rating")
    monkeypatch.setattr(_subject.Util, "read_metadata", None)
