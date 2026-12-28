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

r"""SIG-01: the signability script `scripts/win/signability.py` with the PowerShell steps of
`scripts/win/sign_steps.ps1` replaced. No certificate is made, no file is signed.

Interface:
- `signability.main(argv) -> int` for `--installer PATH --sign-dir DIR --host-before FILE
  [--sign-root DIR]`. Exit 2 with a line `refused: <reason>` before any step when
  `--sign-dir` is not under the sign root (`signability.SIGN_ROOT`,
  `tempfile.gettempdir()\variety-sign`, or `--sign-root`). Otherwise one line per check,
  `<check>: PASS|FAIL (<status or reason>)`, checks `zero`, `signed`, `flip`,
  `cert_removed`; exit 1 when any check is FAIL, else 0.
- Seam `step(name, **kw) -> dict`, one call of `sign_steps.ps1 -Step <name>` (JSON out):
  `status(path)` → `{"status": <SignatureStatus name>}` (`Get-AuthenticodeSignature`);
  `new_cert()` → `{"thumbprint": str}` (`New-SelfSignedCertificate -Type CodeSigningCert
  -CertStoreLocation Cert:\CurrentUser\My`); `sign(path, thumbprint)` → `{"status": str}`
  (`Set-AuthenticodeSignature`); `remove_cert(thumbprint)` → `{}`;
  `cert_state(thumbprint)` → `{"present": bool, "codesign_count": int}`.
- Order: `status(installer)`; `zero` PASS only for `NotSigned`, and a FAIL stops before any
  certificate; copy to `<sign-dir>\signed.exe`; `new_cert`; `sign`; `status(signed copy)`:
  `signed` FAIL for `HashMismatch` or `NotSupportedFileFormat`, else PASS with the status
  recorded (`UnknownError` expected for a self-signed certificate outside the trusted roots);
  copy the signed copy to `<sign-dir>\flipped.exe`
  and XOR with 0xFF the byte at `flip_offset(<signed copy>)`; `flip` PASS only for
  `HashMismatch`; `remove_cert` always once a certificate exists; `cert_state`:
  `cert_removed` PASS only when `present` is false and `codesign_count` equals the
  `code-signing count <n>` line of `--host-before` (host capture section
  `Cert:\CurrentUser\My`).
- `cert_state(thumbprint)` also returns `"codesign"`, the sorted
  thumbprints of the code-signing certificates in `Cert:\CurrentUser\My` and
  `Cert:\CurrentUser\CA`; `main` calls `cert_state` once with no thumbprint before `new_cert`;
  `cert_removed` PASS only when `present` is false, `codesign` after equals `codesign` before,
  and `codesign_count` equals the `--host-before` line.
- `signability.flip_offset(path) -> int`: `PointerToRawData` of the first section header +
  0x10, read from the PE header (`e_lfanew` at 0x3C; `SizeOfOptionalHeader` at COFF + 16;
  section table after the optional header; `PointerToRawData` at section + 20).
"""

import importlib.util
import re
import struct
import tempfile
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "win" / "signability.py"
STEPS = CLONE / "scripts" / "win" / "sign_steps.ps1"
RAW = 0x400


def _step_block(text, name):
    """The text of the `"<name>" {` case of `sign_steps.ps1` up to the next quoted case."""
    m = re.search(r'"%s"\s*\{(.*?)(?=^\s*"\w+"\s*\{|\Z)' % name, text, re.S | re.M)
    assert m, "no %s step in sign_steps.ps1" % name
    return m.group(1)


def _load():
    spec = importlib.util.spec_from_file_location("signability_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pe(raw=RAW, size=0x800):
    """A minimal PE image: one section whose raw data starts at `raw`."""
    data = bytearray(size)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    coff = 0x84
    struct.pack_into("<HH", data, coff, 0x8664, 1)
    struct.pack_into("<H", data, coff + 16, 0xF0)
    section = coff + 20 + 0xF0
    data[section:section + 8] = b".text\0\0\0"
    struct.pack_into("<I", data, section + 20, raw)
    for i in range(raw, size):
        data[i] = i & 0x7F
    return bytes(data)


class FakeSteps:
    """Replaces `step`; the statuses follow the files and the settings below."""

    def __init__(self, sign_dir):
        self.sign_dir = sign_dir
        self.calls = []
        self.zero = "NotSigned"
        self.signed = "UnknownError"
        self.present_after = False
        self.count_after = 0
        self.codesign_before = []
        self.codesign_after = []
        self.cert = None

    def __call__(self, name, **kw):
        self.calls.append((name, kw))
        if name == "status":
            path = Path(kw["path"])
            if path.name == "flipped.exe":
                return {"status": self._flip_status(path)}
            if path.name == "signed.exe":
                return {"status": self.signed}
            return {"status": self.zero}
        if name == "new_cert":
            self.cert = "AB" * 20
            return {"thumbprint": self.cert}
        if name == "sign":
            with open(kw["path"], "ab") as f:
                f.write(b"SIGNATURE")
            return {"status": "UnknownError"}
        if name == "remove_cert":
            return {}
        if name == "cert_state":
            if kw.get("thumbprint") is None:
                return {"present": False, "codesign_count": 0, "codesign": self.codesign_before}
            return {"present": self.present_after, "codesign_count": self.count_after,
                    "codesign": self.codesign_after}
        raise AssertionError("unknown step %s" % name)

    def _flip_status(self, flipped):
        a = (self.sign_dir / "signed.exe").read_bytes()
        b = flipped.read_bytes()
        diff = [i for i in range(len(a)) if a[i] != b[i]] if len(a) == len(b) else [-1]
        if diff == [RAW + 0x10] and b[diff[0]] == a[diff[0]] ^ 0xFF:
            return "HashMismatch"
        return "NotSigned"

    def names(self):
        return [c[0] for c in self.calls]


@pytest.fixture
def rig(tmp_path, monkeypatch, capsys):
    """(module, fake steps, run) with run(sign_dir=None) -> (rc, stdout)."""
    sg = _load()
    root = tmp_path / "sign_root"
    sign_dir = root / "sign"
    sign_dir.mkdir(parents=True)
    installer = tmp_path / "dist" / "installer" / "VarietySetup-0.9.2.exe"
    installer.parent.mkdir(parents=True)
    installer.write_bytes(_pe())
    host = tmp_path / "host_before.txt"
    host.write_text("## Cert:\\CurrentUser\\My (store count; code-signing certificates: "
                    "thumbprint, subject)\nstore count 0\ncode-signing count 0\n## END\n",
                    encoding="utf-8")
    fake = FakeSteps(sign_dir)
    monkeypatch.setattr(sg, "SIGN_ROOT", root)
    monkeypatch.setattr(sg, "step", fake)

    def run(sdir=None, extra=()):
        rc = sg.main(["--installer", str(installer), "--sign-dir", str(sdir or sign_dir),
                      "--host-before", str(host)] + list(extra))
        return rc, capsys.readouterr().out

    return sg, fake, run


def _line(out, check):
    hits = [line for line in out.splitlines() if line.startswith(check + ":")]
    assert len(hits) == 1, (check, out)
    return hits[0]


def test_sig01_zero(rig):
    """[zero] the unsigned installer's status must be `NotSigned`; any other status → FAIL,
    exit 1, no certificate made."""
    _sg, fake, run = rig
    rc, out = run()
    assert rc == 0, out
    assert _line(out, "zero").startswith("zero: PASS"), out
    fake.calls.clear()
    fake.zero = "Valid"
    rc, out = run()
    assert rc == 1, out
    assert _line(out, "zero").startswith("zero: FAIL"), out
    assert "new_cert" not in fake.names(), fake.names()


def test_sig01_signed(rig):
    """[signed] the signed copy's status must be neither `HashMismatch` nor
    `NotSupportedFileFormat`; the status is recorded; the certificate is removed either way."""
    _sg, fake, run = rig
    rc, out = run()
    assert rc == 0, out
    assert _line(out, "signed") == "signed: PASS (UnknownError)", out
    for bad in ("HashMismatch", "NotSupportedFileFormat"):
        fake.calls.clear()
        fake.signed = bad
        rc, out = run()
        assert rc == 1, (bad, out)
        assert _line(out, "signed").startswith("signed: FAIL"), out
        assert bad in _line(out, "signed"), out
        names = fake.names()
        assert names.index("new_cert") < names.index("remove_cert"), names


def test_sig01_flip(rig):
    """[flip] one byte at first-section `PointerToRawData` + 0x10 XOR 0xFF → `HashMismatch`;
    the offset comes from the PE header; a wrong flip reads FAIL."""
    sg, fake, run = rig
    signed = fake.sign_dir / "probe.exe"
    signed.write_bytes(_pe(raw=0x600, size=0xA00))
    assert sg.flip_offset(signed) == 0x610
    rc, out = run()
    assert rc == 0, out
    assert _line(out, "flip") == "flip: PASS (HashMismatch)", out
    flips = [c for c in fake.calls if c[0] == "status" and Path(c[1]["path"]).name == "flipped.exe"]
    assert len(flips) == 1, fake.calls
    fake.calls.clear()
    sg.flip_offset = lambda path: RAW + 0x11
    rc, out = run()
    assert rc == 1, out
    assert _line(out, "flip").startswith("flip: FAIL"), out


def test_sig01_cert_removed(rig):
    r"""[cert_removed] thumbprint absent from every store under `Cert:\CurrentUser` and the
    code-signing count equal to `host_before.txt` → PASS; either one off → exit 1.
    `sign_steps.ps1` searches `Cert:\CurrentUser` with `-Recurse` in its `cert_state` and
    `remove_cert` steps (a certificate can land in a store other than `My`)."""
    text = STEPS.read_text(encoding="utf-8")
    for name in ("cert_state", "remove_cert"):
        block = _step_block(text, name)
        assert "Cert:\\CurrentUser" in block and "-Recurse" in block, (name, block[:300])
    _sg, fake, run = rig
    rc, out = run()
    assert rc == 0, out
    assert _line(out, "cert_removed").startswith("cert_removed: PASS"), out
    names = fake.names()
    last_state = len(names) - 1 - names[::-1].index("cert_state")
    assert names.count("remove_cert") == 1 and names.index("remove_cert") < last_state, names
    assert [c[1] for c in fake.calls if c[0] == "remove_cert"] == [{"thumbprint": fake.cert}]
    for present, count in ((True, 0), (False, 1)):
        fake.calls.clear()
        fake.present_after, fake.count_after = present, count
        rc, out = run()
        assert rc == 1, (present, count, out)
        assert _line(out, "cert_removed").startswith("cert_removed: FAIL"), out
    fake.calls.clear()
    fake.present_after, fake.count_after = False, 0
    fake.codesign_before = fake.codesign_after = ["C" * 40]
    rc, out = run()
    assert rc == 0, out
    assert _line(out, "cert_removed").startswith("cert_removed: PASS"), out


def test_sig01_cert_swap(rig):
    r"""[cert_swap] code-signing thumbprint sets of `My` and `CA` read
    once before `new_cert` `{A}` and after `{B}`, `My` count equal to `host_before.txt`,
    thumbprint absent → `cert_removed: FAIL`, exit 1. `sign_steps.ps1` `cert_state` lists the
    code-signing thumbprints of `Cert:\CurrentUser\My` and `Cert:\CurrentUser\CA` as `codesign`.
    Known-bad: at `3de38f1` the script compares the count only and passes the swap."""
    _sg, fake, run = rig
    fake.codesign_before, fake.codesign_after = ["A" * 40], ["B" * 40]
    rc, out = run()
    assert rc == 1, out
    assert _line(out, "cert_removed").startswith("cert_removed: FAIL"), out
    names = fake.names()
    assert names.index("cert_state") < names.index("new_cert"), names
    assert names.count("cert_state") == 2, names
    block = _step_block(STEPS.read_text(encoding="utf-8"), "cert_state")
    for needle in ("Cert:\\CurrentUser\\My", "Cert:\\CurrentUser\\CA", "-CodeSigningCert",
                   "codesign ="):
        assert needle in block, (needle, block[:400])


def test_sig01_sign_dir(rig, tmp_path):
    r"""[sign_dir] a `--sign-dir` outside `SIGN_ROOT` → exit 2, refused before any step; the
    module's own `SIGN_ROOT` (read before the rig replaces it) is `variety-sign` in the system
    temp folder."""
    assert _load().SIGN_ROOT == Path(tempfile.gettempdir()) / "variety-sign"
    _sg, fake, run = rig
    for outside in (tmp_path / "elsewhere", tmp_path / "other" / "R11"):
        outside.mkdir(parents=True, exist_ok=True)
        rc, out = run(outside)
        assert rc == 2, out
        assert out.startswith("refused:"), out
        assert fake.calls == [], fake.calls


def test_sig01_sign_root(rig, tmp_path):
    r"""[sign_root] the module default `SIGN_ROOT` is `variety-sign` in the system temp folder;
    `--sign-root R --sign-dir R\sign` runs the steps; with `--sign-root R` a `--sign-dir`
    outside `R` (the rig's own folder) → exit 2, refused before any step."""
    assert _load().SIGN_ROOT == Path(tempfile.gettempdir()) / "variety-sign"
    _sg, fake, run = rig
    root = tmp_path / "given_root"
    sign_dir = root / "sign"
    sign_dir.mkdir(parents=True)
    fake.sign_dir = sign_dir
    rc, out = run(sign_dir, ["--sign-root", str(root)])
    assert rc == 0, out
    assert "new_cert" in fake.names(), fake.names()
    fake.calls.clear()
    rc, out = run(tmp_path / "sign_root" / "sign", ["--sign-root", str(root)])
    assert rc == 2, out
    assert out.startswith("refused:"), out
    assert fake.calls == [], fake.calls
