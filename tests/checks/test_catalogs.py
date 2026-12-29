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

r"""CAT-01: the shipped catalogs and the `{PROFILE_PATH}` texts.

Each `po\*.po` is compiled into `tmp_path` by `packaging/windows/msgfmt.py` and read with
`gettext.GNUTranslations`. The msgids come from the source by AST: the `TIPS` strings of
`variety/Texts.py` holding `{PROFILE_PATH}` (`variety/Texts.py:82`), `ENABLED_TIP` of
`variety/qt/preferences/clock.py:47-49`, `UNSUPPORTED` of
`variety/qt/preferences/customize.py:108`. Each node first runs its check on a control catalog
built to break it and asserts the check reports it.
"""

import ast
from pathlib import Path

from tests.checks._po import entry, load_msgfmt, po_text, read_mo

CLONE = Path(__file__).resolve().parents[2]
PO = CLONE / "po"
TOKEN = "{PROFILE_PATH}"


def _module_string(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name
                                                for t in node.targets):
            return node.value
    raise AssertionError("%s not found in %s" % (name, path))


def _tips_with_token():
    value = _module_string(CLONE / "variety" / "Texts.py", "TIPS")
    out = []
    for call in value.elts:
        arg = call.args[0] if isinstance(call, ast.Call) else call
        if isinstance(arg, ast.Constant) and TOKEN in arg.value:
            out.append(arg.value)
    return out


def _const(path, name):
    node = _module_string(path, name)
    assert isinstance(node, ast.Constant), (name, ast.dump(node)[:80])
    return node.value


def _catalogs(tmp_path, files):
    msgfmt = load_msgfmt()
    out = {}
    for po in files:
        mo = tmp_path / (po.stem + ".mo")
        msgfmt.compile_po(po, mo)
        out[po.stem] = read_mo(mo)
    return out


def _token_defects(catalogs, msgid):
    """(catalog, msgid count, msgstr count) where the msgstr's token count differs; and the
    number of catalogs translating the msgid."""
    bad, translated = [], 0
    for lang, t in sorted(catalogs.items()):
        msgstr = t._catalog.get(msgid)
        if not msgstr:
            continue
        translated += 1
        if msgstr.count(TOKEN) != msgid.count(TOKEN):
            bad.append((lang, msgid.count(TOKEN), msgstr.count(TOKEN)))
    return bad, translated


def _control(tmp_path, msgid, msgstr):
    po = tmp_path / "ctl" / "zz.po"
    po.parent.mkdir()
    po.write_text(po_text(entry(msgid.replace('"', '\\"'), msgstr.replace('"', '\\"'))),
                  encoding="utf-8")
    return _catalogs(tmp_path / "ctl", [po])


def _real(tmp_path):
    files = sorted(PO.glob("*.po"))
    assert len(files) == 18, [p.name for p in files]
    (tmp_path / "real").mkdir()
    return _catalogs(tmp_path / "real", files)


def test_cat01_profile_path_tips(tmp_path, capsys):
    """[profile_path_tips] each catalog translating a TIPS msgid holding `{PROFILE_PATH}` keeps
    the token as many times as the msgid; prints the count per msgid."""
    tips = _tips_with_token()
    assert tips, "no TIPS msgid holds {PROFILE_PATH}"
    bad, _n = _token_defects(_control(tmp_path, tips[0], "ohne Pfad"), tips[0])
    assert bad, "control: a msgstr without the token was not reported"
    real = _real(tmp_path)
    for msgid in tips:
        bad, n = _token_defects(real, msgid)
        with capsys.disabled():
            print("\nCAT-01 tips %r...: translated by %d of 18" % (msgid[:40], n))
        assert bad == [], bad


def test_cat01_profile_path_clock(tmp_path, capsys):
    """[profile_path_clock] the same for the clock `ENABLED_TIP`; prints the number of
    catalogs translating it (0 = English fallback)."""
    msgid = _const(CLONE / "variety" / "qt" / "preferences" / "clock.py", "ENABLED_TIP")
    assert TOKEN in msgid, msgid
    bad, _n = _token_defects(_control(tmp_path, msgid, "Uhr"), msgid)
    assert bad, "control: a msgstr without the token was not reported"
    bad, n = _token_defects(_real(tmp_path), msgid)
    with capsys.disabled():
        print("\nCAT-01 clock ENABLED_TIP: translated by %d of 18" % n)
    assert bad == [], bad


def test_cat01_u86(tmp_path):
    """[u86] `customize.UNSUPPORTED` has no msgstr in any catalog (English fallback)."""
    msgid = _const(CLONE / "variety" / "qt" / "preferences" / "customize.py", "UNSUPPORTED")
    control = _control(tmp_path, msgid, "Nicht unterstützt")
    assert [k for k, t in control.items() if t._catalog.get(msgid)], \
        "control: a translated id was not seen"
    real = _real(tmp_path)
    translated = sorted(k for k, t in real.items() if t._catalog.get(msgid))
    assert translated == [], translated
