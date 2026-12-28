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

r"""Stdlib-only `.po` to `.mo` compiler.

The base interpreter ships no `Tools\i18n\msgfmt.py`, so the build compiles the
catalogs with this file. Output is the GNU `.mo` format `gettext.GNUTranslations` reads.

Rules:
- The header entry (`msgid ""`) is kept when it is marked `#, fuzzy`: `GNUTranslations` takes
  the charset and plural rule from it (all 18 catalogs of `po\` open with a fuzzy header).
- Every other entry marked fuzzy is left out; an entry with an empty msgstr is left out.
- `msgctxt` keys are `<ctxt>\x04<msgid>`; `msgid_plural` keys are `<msgid>\0<plural>` with the
  forms joined by `\0`.
- `#~` obsolete entries and every other comment are ignored.
- The file is decoded with the charset named in its header (UTF-8 when none is named).

Usage: msgfmt.py <po> <mo>
"""

import ast
import array
import re
import struct
import sys
from pathlib import Path

_CHARSET = re.compile(rb"charset=([A-Za-z0-9._-]+)")


class PoError(ValueError):
    """A `.po` syntax error, with the file and line."""


def _decode(raw):
    m = _CHARSET.search(raw)
    charset = m.group(1).decode("ascii") if m else "utf-8"
    if charset.upper() == "CHARSET":  # the template placeholder of an untranslated header
        charset = "utf-8"
    return raw.decode(charset)


def _string(text, where):
    text = text.strip()
    if not (len(text) >= 2 and text[0] == '"' and text[-1] == '"'):
        raise PoError("%s: expected a quoted string, got %r" % (where, text[:40]))
    try:
        return ast.literal_eval(text)
    except (SyntaxError, ValueError) as e:
        raise PoError("%s: bad string %r (%s)" % (where, text[:40], e)) from None


def parse_po(text, name="<po>"):
    """[(msgctxt or None, msgid, msgid_plural or None, [msgstr, ...], fuzzy)] in file order."""
    entries = []
    cur = None
    section = None  # ("ctxt" | "id" | "plural" | ("str", n))
    fuzzy = False

    def flush():
        nonlocal cur
        if cur is not None and cur["id"] is not None:
            strs = [cur["str"][k] for k in sorted(cur["str"])]
            entries.append((cur["ctxt"], cur["id"], cur["plural"], strs, cur["fuzzy"]))
        cur = None

    def new():
        return {"ctxt": None, "id": None, "plural": None, "str": {}, "fuzzy": False}

    for lineno, line in enumerate(text.splitlines(), 1):
        where = "%s:%d" % (name, lineno)
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            if cur is not None and cur["str"]:
                flush()
                section = None
            if line.startswith("#,") and "fuzzy" in [f.strip() for f in line[2:].split(",")]:
                fuzzy = True
            continue
        if line.startswith("msgctxt"):
            flush()
            cur = new()
            cur["fuzzy"], fuzzy = fuzzy, False
            cur["ctxt"] = _string(line[len("msgctxt"):], where)
            section = "ctxt"
        elif line.startswith("msgid_plural"):
            if cur is None or cur["id"] is None:
                raise PoError("%s: msgid_plural without msgid" % where)
            cur["plural"] = _string(line[len("msgid_plural"):], where)
            section = "plural"
        elif line.startswith("msgid"):
            if cur is None or cur["id"] is not None:
                flush()
                cur = new()
                cur["fuzzy"], fuzzy = fuzzy, False
            cur["id"] = _string(line[len("msgid"):], where)
            section = "id"
        elif line.startswith("msgstr"):
            if cur is None or cur["id"] is None:
                raise PoError("%s: msgstr without msgid" % where)
            rest = line[len("msgstr"):]
            n = 0
            if rest.startswith("["):
                close = rest.index("]")
                n = int(rest[1:close])
                rest = rest[close + 1:]
            cur["str"][n] = _string(rest, where)
            section = ("str", n)
        elif line.startswith('"'):
            if cur is None or section is None:
                raise PoError("%s: continuation line outside an entry" % where)
            s = _string(line, where)
            if section == "ctxt":
                cur["ctxt"] += s
            elif section == "id":
                cur["id"] += s
            elif section == "plural":
                cur["plural"] += s
            else:
                cur["str"][section[1]] += s
        else:
            raise PoError("%s: unknown line %r" % (where, line[:40]))
    flush()
    return entries


def catalog(entries):
    """{key bytes: value bytes} under the rules of the module docstring."""
    out = {}
    for ctxt, msgid, plural, strs, fuzzy in entries:
        header = msgid == "" and ctxt is None
        if fuzzy and not header:
            continue
        if not any(strs):
            continue
        key = msgid if plural is None else msgid + "\0" + plural
        if ctxt is not None:
            key = ctxt + "\x04" + key
        value = strs[0] if plural is None else "\0".join(strs)
        out[key.encode("utf-8")] = value.encode("utf-8")
    return out


def mo_bytes(messages):
    """The GNU `.mo` image of `messages` (keys sorted, no hash table)."""
    keys = sorted(messages)
    ids = strs = b""
    offsets = []
    for k in keys:
        offsets.append((len(ids), len(k), len(strs), len(messages[k])))
        ids += k + b"\0"
        strs += messages[k] + b"\0"
    n = len(keys)
    keystart = 7 * 4 + 16 * n
    valuestart = keystart + len(ids)
    koffsets, voffsets = [], []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    header = struct.pack("Iiiiiii", 0x950412DE, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    return header + array.array("i", koffsets + voffsets).tobytes() + ids + strs


def compile_po(po_path, mo_path):
    """Compile `po_path` to `mo_path` (parent folders created). Returns the message count."""
    po_path, mo_path = Path(po_path), Path(mo_path)
    messages = catalog(parse_po(_decode(po_path.read_bytes()), po_path.name))
    mo_path.parent.mkdir(parents=True, exist_ok=True)
    mo_path.write_bytes(mo_bytes(messages))
    return len(messages)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 2:
        print("usage: msgfmt.py <po> <mo>", file=sys.stderr)
        return 2
    n = compile_po(argv[0], argv[1])
    print("%s: %d messages" % (argv[1], n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
