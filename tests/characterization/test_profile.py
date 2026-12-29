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

"""Profile paths (12 cases). All INV; DELTAS.md records each change.

Every test runs inside `_subject.profile_state()` with home `C:/Users/charuser`.
"""

import pytest

from tests.characterization import _subject
from variety import profile

HOME = "C:/Users/charuser"


@pytest.fixture(autouse=True)
def _profile():
    _subject.set_home(HOME)
    with _subject.profile_state():
        yield


# ------------------------------------------------------------------ PR-01..PR-04


def test_pr01_none_is_default():
    profile.set_profile_path(None)
    assert profile.get_profile_path(expanded=False) == "~/.config/variety/"


def test_pr02_bare_name_under_profiles():
    profile.set_profile_path("work")
    assert profile.get_profile_path(expanded=False) == "~/.config/variety-profiles/work/"


def test_pr03_path_with_slash_kept_trailing_slash_added():
    profile.set_profile_path("C:/p/q")
    first = profile.get_profile_path(expanded=False)
    profile.set_profile_path("D:/r/s/")
    assert (first, profile.get_profile_path(expanded=False)) == ("C:/p/q/", "D:/r/s/")


def test_pr04_backslash_path_is_path():
    """INV (DL-9; formerly `..._treated_as_name`): a
    native absolute path is a path; the trailing `/` rule is upstream's."""
    profile.set_profile_path("C:\\p\\q")
    assert profile.get_profile_path(expanded=False) == "C:\\p\\q/"


# ------------------------------------------------------------------ PR-05..PR-10


def test_pr05_expanded_vs_not():
    profile.set_profile_path("work")
    assert (profile.get_profile_path(), profile.get_profile_path(expanded=False)) == (
        HOME + "/.config/variety-profiles/work/",
        "~/.config/variety-profiles/work/",
    )


def test_pr06_short_name():
    profile.set_profile_path("work")
    assert profile.get_profile_short_name() == "work"


def test_pr07_is_default_true():
    profile.set_profile_path(None)
    assert profile.is_default_profile() is True


def test_pr07_is_default_false():
    profile.set_profile_path("work")
    assert profile.is_default_profile() is False


def test_pr08_profile_id_literal():
    profile.set_profile_path("work")
    # md5("C:\\Users\\charuser\\.config\\variety-profiles\\work")[:10]
    assert profile.get_profile_id() == PROFILE_ID_WORK


def test_pr09_desktop_file_default():
    profile.set_profile_path(None)
    assert profile.get_desktop_file_name() == "variety.desktop"


def test_pr09_desktop_file_custom():
    profile.set_profile_path("work")
    assert profile.get_desktop_file_name() == "variety-work-%s.desktop" % PROFILE_ID_WORK


def test_pr10_wm_class_custom():
    profile.set_profile_path("work")
    assert profile.get_profile_wm_class() == "Variety (Profile: C:/Users/charuser/.config/variety-profiles/work/)"


PROFILE_ID_WORK = "d9ce5a32bd"
