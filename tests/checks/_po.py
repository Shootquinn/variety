"""Fixture `.po` text and loaders for the TP-9.1b packaging tests (MOC-01, BS-01, CAT-01)."""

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
