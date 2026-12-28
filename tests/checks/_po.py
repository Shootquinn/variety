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

"""Fixture `.po` text and loaders for the packaging tests (MOC-01, BS-01, CAT-01)."""

import gettext
import importlib.util
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
MSGFMT = CLONE / "packaging" / "windows" / "msgfmt.py"

# The 18 catalogs of po/ open with a header entry marked `#, fuzzy` (po/de.po:9); the
# header must survive compilation or GNUTranslations has no charset for non-ASCII text.
HEADER = ('#, fuzzy\nmsgid ""\nmsgstr ""\n'
          '"Content-Type: text/plain; charset=UTF-8\\n"\n'
          '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n\n')


def entry(msgid, msgstr, fuzzy=False):
    return '%smsgid "%s"\nmsgstr "%s"\n\n' % ("#, fuzzy\n" if fuzzy else "", msgid, msgstr)


def po_text(*entries):
    return HEADER + "".join(entries)


def load_msgfmt():
    spec = importlib.util.spec_from_file_location("msgfmt_under_test", MSGFMT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_mo(path):
    with open(path, "rb") as f:
        return gettext.GNUTranslations(f)
