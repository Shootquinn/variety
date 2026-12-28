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

"""MOC-01: the stdlib-only catalog compiler `packaging/windows/msgfmt.py` (the base
interpreter holds no `Tools\\i18n\\msgfmt.py`).

Interface: `msgfmt.compile_po(po_path, mo_path)` writes
a GNU `.mo` file that `gettext.GNUTranslations` reads; the header entry is kept when it is
marked fuzzy; every other fuzzy entry is left out; `msgid_plural` entries carry each form.
"""

from tests.checks._po import entry, load_msgfmt, po_text, read_mo

PLURAL = ('msgid "%d image"\nmsgid_plural "%d images"\n'
          'msgstr[0] "%d Bild"\nmsgstr[1] "%d Bilder"\n\n')


def _compile(tmp_path, text):
    po = tmp_path / "xx.po"
    po.write_text(text, encoding="utf-8")
    mo = tmp_path / "xx.mo"
    load_msgfmt().compile_po(po, mo)
    return read_mo(mo)


def test_moc01_roundtrip(tmp_path):
    """[roundtrip] three entries, one holding `{PROFILE_PATH}`, one non-ASCII, under a fuzzy
    header → each msgstr returned."""
    t = _compile(tmp_path, po_text(
        entry("Open", "Öffnen"),
        entry("Saved to {PROFILE_PATH}favorites", "Gespeichert in {PROFILE_PATH}favorites"),
        entry("Quit", "Beenden")))
    assert t.gettext("Open") == "Öffnen"
    assert t.gettext("Saved to {PROFILE_PATH}favorites") == "Gespeichert in {PROFILE_PATH}favorites"
    assert t.gettext("Quit") == "Beenden"


def test_moc01_fuzzy(tmp_path):
    """[fuzzy] a `#, fuzzy` entry is left out (the msgid comes back)."""
    t = _compile(tmp_path, po_text(entry("Open", "Öffnen"), entry("Close", "Zu", fuzzy=True)))
    assert t.gettext("Close") == "Close"
    assert t.gettext("Open") == "Öffnen"


def test_moc01_plural(tmp_path):
    """[plural] a `msgid_plural` entry gives both forms through `ngettext`."""
    t = _compile(tmp_path, po_text(entry("Open", "Öffnen")) + PLURAL)
    assert t.ngettext("%d image", "%d images", 1) == "%d Bild"
    assert t.ngettext("%d image", "%d images", 3) == "%d Bilder"
