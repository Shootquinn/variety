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

r"""License detector (LCK-01): every frozen distribution carries a free license.

Usage: license_check.py [--all] [--site DIR]

Per distribution the first non-empty of `License-Expression`, `License`, and the
`Classifier: License ::` lines is read and mapped to an SPDX expression:
- `License-Expression` and `License`: an SPDX expression over the accepted identifiers joined
  with OR and AND (parentheses allowed), or an alias of `LICENSE_ALIASES`;
- classifiers: each `License :: ...` classifier through `CLASSIFIERS`; several are joined
  with OR; the bare `License :: OSI Approved` is ignored.
Verdict `free` when every identifier is accepted; `non-free` for `Proprietary` or
`License :: Other/Proprietary License`; `unknown` for anything else.

Scope: without `--site`, the pins of `requirements-windows.txt` (the frozen set, 17) read from
the running interpreter; with `--site DIR`, every distribution under DIR. `--all` widens the
default scope to every distribution of the running interpreter and only reports (exit 0).
One line per distribution `<name> <version> | <field> | <expression> | <verdict>`; then
`FAIL: <name>: <verdict>` per failure and `distributions: <n>; failed: <m>`. Exit 1 when a
distribution in scope is `non-free`, `unknown` or missing, else 0. No process is started.
"""

import argparse
import importlib.metadata
import re
import sys
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
REQUIREMENTS = CLONE / "requirements-windows.txt"

ACCEPTED = frozenset({
    "MIT", "MIT-CMU", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "PSF-2.0", "MPL-2.0",
    "LGPL-3.0-only", "GPL-2.0-only", "GPL-3.0-only", "GPL-2.0-or-later", "GPL-3.0-or-later",
})
NON_FREE = frozenset({"Proprietary", "LicenseRef-Proprietary"})
OPERATORS = frozenset({"AND", "OR"})
LICENSE_ALIASES = {
    "MIT License": "MIT",          # beautifulsoup4 4.15.0 METADATA:8
    "GPLv3": "GPL-3.0-only",       # pyexiv2 2.16.1 METADATA:8
}
CLASSIFIERS = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
    "License :: OSI Approved :: GNU General Public License v2 (GPLv2)": "GPL-2.0-only",
    "License :: OSI Approved :: GNU General Public License v2 or later (GPLv2+)":
        "GPL-2.0-or-later",
    "License :: OSI Approved :: GNU General Public License v3 (GPLv3)": "GPL-3.0-only",
    "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)":
        "GPL-3.0-or-later",
    "License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "License :: Other/Proprietary License": "Proprietary",
}
BARE_CLASSIFIER = "License :: OSI Approved"
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+)$")


def _value(meta, key):
    v = meta.get(key)
    return " ".join(str(v).split()) if v else ""


def verdict(expression):
    """`free`, `non-free` or `unknown` for an SPDX expression string."""
    tokens = re.findall(r"[()]|[^\s()]+", expression)
    ids = [t for t in tokens if t not in ("(", ")") and t not in OPERATORS]
    if not ids:
        return "unknown"
    if any(t in NON_FREE for t in ids):
        return "non-free"
    if all(t in ACCEPTED for t in ids) and _well_formed(tokens):
        return "free"
    return "unknown"


def _well_formed(tokens):
    """Identifiers and operators alternate; parentheses balance."""
    depth, want_id = 0, True
    for t in tokens:
        if t == "(":
            if not want_id:
                return False
            depth += 1
        elif t == ")":
            if want_id or depth == 0:
                return False
            depth -= 1
        elif t in OPERATORS:
            if want_id:
                return False
            want_id = True
        else:
            if not want_id:
                return False
            want_id = False
    return depth == 0 and not want_id


def classify(meta):
    """(field, expression, verdict) for one distribution's metadata (`get`, `get_all`)."""
    expr = _value(meta, "License-Expression")
    if expr:
        return "License-Expression", expr, verdict(expr)
    text = _value(meta, "License")
    if text:
        expr = LICENSE_ALIASES.get(text, text)
        return "License", expr, verdict(expr)
    found = [c.strip() for c in (meta.get_all("Classifier") or [])
             if c.strip().startswith("License ::") and c.strip() != BARE_CLASSIFIER]
    if found:
        mapped = []
        for c in found:
            m = CLASSIFIERS.get(c, c)
            if m not in mapped:
                mapped.append(m)
        if any(m not in CLASSIFIERS.values() for m in mapped):
            return "Classifier", "; ".join(mapped), "unknown"
        expr = " OR ".join(mapped)
        return "Classifier", expr, verdict(expr)
    return "none", "-", "unknown"


def pinned_names(path=REQUIREMENTS):
    names = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        m = PIN.match(line)
        if m:
            names.append(m.group(1))
    return names


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true", help="every distribution; report only")
    ap.add_argument("--site", metavar="DIR", help="every distribution under DIR")
    args = ap.parse_args(argv)

    rows, fails = [], []
    if args.site:
        dists = list(importlib.metadata.distributions(path=[args.site]))
    elif args.all:
        dists = list(importlib.metadata.distributions())
    else:
        dists = []
        for name in pinned_names():
            try:
                dists.append(importlib.metadata.distribution(name))
            except importlib.metadata.PackageNotFoundError:
                fails.append((name, "missing"))
    for d in sorted(dists, key=lambda d: (d.metadata["Name"] or "").lower()):
        name = d.metadata["Name"] or "?"
        field, expr, verd = classify(d.metadata)
        rows.append("%s %s | %s | %s | %s" % (name, d.version, field, expr.replace("|", "/"),
                                            verd))
        if verd != "free":
            fails.append((name, verd))
    for r in rows:
        print(r)
    for name, verd in fails:
        print("FAIL: %s: %s" % (name, verd))
    print("distributions: %d; failed: %d" % (len(rows), len(fails)))
    if args.all:
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
