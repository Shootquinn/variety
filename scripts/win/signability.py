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

r"""Signability of the installer (SIG-01): a test certificate signs it and the signature verifies.

Usage: signability.py --installer PATH --sign-dir DIR --host-before FILE [--sign-root DIR]

`--sign-dir` must lie under `SIGN_ROOT` (default `variety-sign` in the system temp folder;
`--sign-root` replaces it), else `refused: <reason>` and exit 2 before any step. The
PowerShell steps run through the seam
`step(name, **kw)`, one `pwsh -NoProfile -File scripts\win\sign_steps.ps1 -Step <name>` call
each, JSON on stdout:
  status(path) -> {"status"}; new_cert() -> {"thumbprint", "stores"}; sign(path, thumbprint)
  -> {"status"}; remove_cert(thumbprint) -> {"removed", "stores"}; cert_state(thumbprint) ->
  {"present", "codesign_count", "codesign", "stores"} (`codesign`: sorted thumbprints of the
  code-signing certificates in `Cert:\CurrentUser\My` and `\CA`).
Order and lines (`<check>: PASS|FAIL (<status or reason>)`):
1. `zero`: the installer's status must be `NotSigned`; a FAIL stops here (no certificate);
2. copy to `<sign-dir>\signed.exe`; `new_cert`; `sign`; `signed`: the signed copy's status must
   be neither `HashMismatch` nor `NotSupportedFileFormat` (the status is recorded);
3. copy to `<sign-dir>\flipped.exe`; XOR 0xFF at `flip_offset(signed copy)`; `flip`: the status
   must be `HashMismatch`;
4. `remove_cert` once a certificate exists (always); `cert_state`: `cert_removed` passes when
   the thumbprint is in no store under `Cert:\CurrentUser`, the `codesign` set equals the set
   read by the one `cert_state` call before `new_cert`, and the code-signing count equals the
   `code-signing count <n>` line of `--host-before`.
The stores that held the thumbprint after `new_cert` and after `remove_cert` are printed
(`stores: <step>: ...`). Exit 1 when a check is FAIL, else 0.
"""

import argparse
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIGN_ROOT = Path(tempfile.gettempdir()) / "variety-sign"
STEPS = HERE / "sign_steps.ps1"


def step(name, **kw):
    """One `sign_steps.ps1 -Step <name>` call; its JSON output as a dict."""
    argv = ["pwsh", "-NoProfile", "-File", str(STEPS), "-Step", name]
    for key, flag in (("path", "-Path"), ("thumbprint", "-Thumbprint")):
        if key in kw:
            argv += [flag, str(kw[key])]
    proc = subprocess.run(argv, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("sign_steps %s exit %d: %s" % (name, proc.returncode,
                                                          proc.stderr.strip()))
    return json.loads(proc.stdout.strip() or "{}")


def flip_offset(path):
    """First section's `PointerToRawData` + 0x10, from the PE header of `path`."""
    data = Path(path).read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    coff = pe + 4
    size_opt = struct.unpack_from("<H", data, coff + 16)[0]
    section = coff + 20 + size_opt
    return struct.unpack_from("<I", data, section + 20)[0] + 0x10


def host_codesign_count(host_before):
    m = re.search(r"^code-signing count (\d+)\s*$",
                  Path(host_before).read_text(encoding="utf-8", errors="replace"), re.M)
    if not m:
        raise ValueError("no 'code-signing count' line in %s" % host_before)
    return int(m.group(1))


def _line(check, ok, detail):
    print("%s: %s (%s)" % (check, "PASS" if ok else "FAIL", detail))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--installer", required=True)
    ap.add_argument("--sign-dir", required=True)
    ap.add_argument("--host-before", required=True)
    ap.add_argument("--sign-root")
    args = ap.parse_args(argv)
    root = Path(args.sign_root) if args.sign_root else Path(SIGN_ROOT)
    sign_dir = Path(args.sign_dir).resolve()
    if not sign_dir.is_relative_to(root.resolve()):
        print("refused: --sign-dir %s is not under %s" % (sign_dir, root))
        return 2
    sign_dir.mkdir(parents=True, exist_ok=True)
    before = host_codesign_count(args.host_before)
    installer = Path(args.installer)
    zero = step("status", path=str(installer))["status"]
    if not _line("zero", zero == "NotSigned", zero):
        return 1
    results = []
    codesign_before = sorted(step("cert_state").get("codesign", []))
    signed = sign_dir / "signed.exe"
    shutil.copyfile(installer, signed)
    thumb = None
    try:
        made = step("new_cert")
        thumb = made["thumbprint"]
        print("stores: new_cert: %s" % ", ".join(made.get("stores", [])))
        step("sign", path=str(signed), thumbprint=thumb)
        status = step("status", path=str(signed))["status"]
        results.append(_line("signed", status not in ("HashMismatch", "NotSupportedFileFormat"),
                             status))
        flipped = sign_dir / "flipped.exe"
        shutil.copyfile(signed, flipped)
        offset = flip_offset(signed)
        data = bytearray(flipped.read_bytes())
        data[offset] ^= 0xFF
        flipped.write_bytes(bytes(data))
        status = step("status", path=str(flipped))["status"]
        results.append(_line("flip", status == "HashMismatch", status))
    finally:
        if thumb:
            gone = step("remove_cert", thumbprint=thumb)
            print("stores: remove_cert: %s" % ", ".join(gone.get("stores", [])))
    state = step("cert_state", thumbprint=thumb)
    codesign_after = sorted(state.get("codesign", []))
    same = codesign_after == codesign_before
    ok = not state["present"] and same and state["codesign_count"] == before
    results.append(_line("cert_removed", ok, (
        "present %s; code-signing thumbprints My+CA %d, equal before %s; code-signing count %d, "
        "before %d") % (state["present"], len(codesign_after), same, state["codesign_count"],
                        before)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
